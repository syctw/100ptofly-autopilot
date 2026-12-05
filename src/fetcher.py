"""Travelpayouts Data API v3 flight deal fetcher with >=22% discount detection and 48h dedup."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import requests

from .config import (
    BASELINE_FARES,
    DEDUP_HOURS,
    DEFAULT_DESTINATIONS_BY_MARKET,
    DEFAULT_MIN_DISCOUNT_PCT,
    DESTINATIONS,
    DOMESTIC_AIRPORTS,
    MARKETS,
    MarketConfig,
    get_airline_name,
    get_city_name,
    get_country_name,
)
from .db import AutopilotDB

logger = logging.getLogger(__name__)

TP_PRICES_FOR_DATES_URL = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
TP_LATEST_PRICES_URL = "https://api.travelpayouts.com/aviasales/v3/get_latest_prices"


@dataclass
class FlightDeal:
    market: str
    origin: str
    destination: str
    origin_airport: str
    destination_airport: str
    depart_date: str  # YYYY-MM-DD
    return_date: str  # YYYY-MM-DD
    price: int
    baseline_price: int
    discount_pct: float
    currency: str
    airline: str
    flight_number: str
    transfers: int
    duration_to_min: int
    duration_back_min: int
    trip_days: int
    nights: int
    pto_days: int
    aviasales_path: str
    # Populated downstream
    episode_num: int = 1
    episode_label: str = "#001"
    deal_id: str = ""
    links: Dict[str, str] = field(default_factory=dict)

    @property
    def origin_city(self) -> str:
        return get_city_name(self.origin, self.market)

    @property
    def dest_city(self) -> str:
        return get_city_name(self.destination, self.market)

    @property
    def dest_country(self) -> str:
        return get_country_name(self.destination, self.market)

    @property
    def airline_name(self) -> str:
        return get_airline_name(self.airline, self.market)

    @property
    def is_direct(self) -> bool:
        return self.transfers == 0

    @property
    def savings_amount(self) -> int:
        return max(0, self.baseline_price - self.price)


def count_pto_weekdays(depart_str: str, return_str: str) -> Tuple[int, int, int]:
    """Return (trip_days, nights, weekday_pto_days) for an inclusive date range."""
    d1 = date.fromisoformat(depart_str[:10])
    d2 = date.fromisoformat(return_str[:10])
    nights = max(1, (d2 - d1).days)
    trip_days = nights + 1
    weekdays = 0
    cur = d1
    while cur <= d2:
        if cur.weekday() < 5:  # Mon=0 .. Fri=4
            weekdays += 1
        cur += timedelta(days=1)
    # Typical travelers flying Friday evening / Monday morning often need 1 fewer day if <=2,
    # keep exact weekday count clamped to >=1 for clear PTO communication.
    pto_days = max(1, min(weekdays, trip_days))
    return trip_days, nights, pto_days


def is_domestic_destination(market_code: str, destination: str, destination_airport: str = "") -> bool:
    """Return True if the destination belongs to the same country as `market_code`."""
    domestic_set = DOMESTIC_AIRPORTS.get(market_code, set())
    dest = (destination or "").upper()
    dest_ap = (destination_airport or "").upper()
    if dest in domestic_set or (dest_ap and dest_ap in domestic_set):
        return True
    info = DESTINATIONS.get(dest)
    if info:
        if market_code == "tw" and info.country_tw == "台灣":
            return True
        if market_code == "kr" and info.country_kr == "대한민국":
            return True
    return False


def _parse_iso_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).strip()
    if len(s) >= 10:
        try:
            date.fromisoformat(s[:10])
            return s[:10]
        except ValueError:
            return None
    return None


def _request_tp(url: str, token: str, params: Dict[str, object]) -> List[dict]:
    clean_token = token.strip().strip('"').strip("'")
    headers = {
        "X-Access-Token": clean_token,
        "Accept-Encoding": "gzip, deflate",
        "User-Agent": "100ptofly-autopilot/1.0",
    }
    req_params = {**params, "token": clean_token}
    try:
        resp = requests.get(url, headers=headers, params=req_params, timeout=20)
        if resp.status_code != 200:
            logger.warning("Travelpayouts HTTP %s on %s: %s", resp.status_code, url, resp.text[:250])
            return []
        payload = resp.json()
        if not payload.get("success", True):
            logger.warning("Travelpayouts API error: %s", payload.get("error"))
            return []
        data = payload.get("data", [])
        return data if isinstance(data, list) else []
    except Exception as exc:
        logger.warning("Travelpayouts request failed (%s): %s", url, exc)
        return []


def _collect_raw_tickets(market_cfg: MarketConfig, token: str) -> List[dict]:
    """Fetch candidate round-trip tickets from Travelpayouts Data API v3."""
    raw: List[dict] = []
    today = date.today()
    target_months = [
        (today + timedelta(days=30 * offset)).strftime("%Y-%m")
        for offset in (1, 2, 3)
    ]

    for origin in market_cfg.origins:
        # 1) Broad sweep of cheapest round-trip tickets across all destinations
        # Note: omit `market` param so Travelpayouts auto-selects cache from `origin` (avoids kr/tw rejection)
        items = _request_tp(
            TP_PRICES_FOR_DATES_URL,
            token,
            {
                "origin": origin,
                "currency": market_cfg.currency.lower(),
                "one_way": "false",
                "sorting": "price",
                "unique": "false",
                "limit": 100,
            },
        )
        raw.extend(items)

        # 2) Month-scoped sweeps for upcoming 1-3 months
        for ym in target_months:
            month_items = _request_tp(
                TP_PRICES_FOR_DATES_URL,
                token,
                {
                    "origin": origin,
                    "departure_at": ym,
                    "currency": market_cfg.currency.lower(),
                    "one_way": "false",
                    "sorting": "price",
                    "unique": "true",
                    "limit": 40,
                },
            )
            raw.extend(month_items)

        # 3) Latest prices endpoint (great coverage for recent drops)
        latest_items = _request_tp(
            TP_LATEST_PRICES_URL,
            token,
            {
                "origin": origin,
                "currency": market_cfg.currency.lower(),
                "period_type": "year",
                "one_way": "false",
                "sorting": "price",
                "limit": 80,
                "show_to_affiliates": "true",
            },
        )
        raw.extend(latest_items)

    logger.info("[%s] Collected %d raw ticket records from Travelpayouts v3", market_cfg.code.upper(), len(raw))
    return raw


def _compute_baseline_price(
    market_code: str,
    origin: str,
    destination: str,
    batch_prices: List[int],
    db: Optional[AutopilotDB],
) -> Optional[int]:
    """Compute a trustworthy normal round-trip fare baseline."""
    curated = BASELINE_FARES.get(market_code, {}).get(destination.upper())
    hist = db.get_historical_median_price(market_code, origin, destination) if db else None

    batch_p75: Optional[int] = None
    if len(batch_prices) >= 4:
        sorted_p = sorted(batch_prices)
        batch_p75 = sorted_p[min(len(sorted_p) - 1, int(len(sorted_p) * 0.75))]

    candidates = [v for v in (curated, hist, batch_p75) if v and v > 0]
    if not candidates:
        return None
    if curated and hist:
        return int(round(0.6 * curated + 0.4 * hist))
    if curated and batch_p75:
        return int(round(max(curated, 0.5 * curated + 0.5 * batch_p75)))
    return max(candidates)


def fetch_best_deals(
    market_code: str,
    token: str,
    db: AutopilotDB,
    *,
    min_discount_pct: float = DEFAULT_MIN_DISCOUNT_PCT,
    max_deals: int = 1,
    dedup_hours: int = DEDUP_HOURS,
    ignore_dedup: bool = False,
) -> List[FlightDeal]:
    """Fetch, score, deduplicate, and return top deals meeting >= min_discount_pct."""
    if not token:
        raise ValueError("TRAVELPAYOUTS_TOKEN is required (or pass --demo for offline test data).")

    market_cfg = MARKETS[market_code]
    raw_tickets = _collect_raw_tickets(market_cfg, token)
    if not raw_tickets:
        return []

    today = date.today()
    min_depart = today + timedelta(days=5)
    max_depart = today + timedelta(days=180)
    preferred_dests = set(DEFAULT_DESTINATIONS_BY_MARKET.get(market_code, ()))

    # Group batch prices per (origin, destination) for dynamic baseline + DB history
    route_prices: Dict[Tuple[str, str], List[int]] = {}
    observations: List[Tuple[str, str, int]] = []
    parsed_records: List[dict] = []

    for item in raw_tickets:
        origin = str(item.get("origin") or "").upper()
        dest = str(item.get("destination") or "").upper()
        dest_ap = str(item.get("destination_airport") or dest).upper()
        if not origin or not dest or origin == dest:
            continue
        # Strictly international flights only (exclude domestic routes like PUS/SEL -> CJU or TPE -> KHH)
        if is_domestic_destination(market_code, dest, dest_ap):
            continue
        # Require known localized destination city so cards/titles never display raw airport codes
        if dest not in DESTINATIONS:
            continue

        price_val = item.get("price") or item.get("value")
        try:
            price = int(round(float(price_val)))
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue

        depart_str = _parse_iso_date(item.get("departure_at") or item.get("depart_date"))
        return_str = _parse_iso_date(item.get("return_at") or item.get("return_date"))
        if not depart_str or not return_str:
            continue

        d_dep = date.fromisoformat(depart_str)
        d_ret = date.fromisoformat(return_str)
        if not (min_depart <= d_dep <= max_depart):
            continue
        nights = (d_ret - d_dep).days
        # Office-worker PTO sweet spot: 2 to 6 nights (3 to 7 days)
        if not (2 <= nights <= 6):
            continue

        transfers = int(item.get("transfers", item.get("number_of_changes", 0)) or 0)
        if transfers > 1:
            continue

        route_prices.setdefault((origin, dest), []).append(price)
        observations.append((origin, dest, price))
        parsed_records.append(
            {
                "origin": origin,
                "destination": dest,
                "origin_airport": str(item.get("origin_airport") or origin).upper(),
                "destination_airport": str(item.get("destination_airport") or dest).upper(),
                "depart_date": depart_str,
                "return_date": return_str,
                "price": price,
                "airline": str(item.get("airline") or "").upper(),
                "flight_number": str(item.get("flight_number") or ""),
                "transfers": transfers,
                "duration_to": int(item.get("duration_to") or 0),
                "duration_back": int(item.get("duration_back") or 0),
                "link": str(item.get("link") or ""),
            }
        )

    # Record price observations (capped sample to keep DB lean)
    db.record_price_observations(market_code, observations[:200])

    candidates: List[Tuple[float, FlightDeal]] = []
    seen_in_run: set[str] = set()

    for rec in parsed_records:
        origin = rec["origin"]
        dest = rec["destination"]
        depart_date = rec["depart_date"]
        return_date = rec["return_date"]
        price = rec["price"]

        baseline = _compute_baseline_price(
            market_code, origin, dest, route_prices.get((origin, dest), []), db
        )
        if not baseline or baseline <= price:
            continue

        discount_pct = round((baseline - price) / baseline * 100.0, 1)
        if discount_pct < min_discount_pct or discount_pct > 82.0:
            # >82% usually indicates bad currency/one-way glitch
            continue

        run_key = f"{origin}-{dest}:{depart_date}:{return_date}"
        if run_key in seen_in_run:
            continue
        seen_in_run.add(run_key)

        if not ignore_dedup and db.is_duplicate(
            market_code, origin, dest, depart_date, return_date, hours=dedup_hours
        ):
            continue

        trip_days, nights, pto_days = count_pto_weekdays(depart_date, return_date)
        deal = FlightDeal(
            market=market_code,
            origin=origin,
            destination=dest,
            origin_airport=rec["origin_airport"],
            destination_airport=rec["destination_airport"],
            depart_date=depart_date,
            return_date=return_date,
            price=price,
            baseline_price=baseline,
            discount_pct=discount_pct,
            currency=market_cfg.currency,
            airline=rec["airline"],
            flight_number=rec["flight_number"],
            transfers=rec["transfers"],
            duration_to_min=rec["duration_to"],
            duration_back_min=rec["duration_back"],
            trip_days=trip_days,
            nights=nights,
            pto_days=pto_days,
            aviasales_path=rec["link"],
        )

        # Ranking score: discount + direct bonus + PTO efficiency + popular destination bonus
        score = (
            discount_pct
            + (8.0 if deal.is_direct else 0.0)
            + (4.0 if dest in preferred_dests else 0.0)
            + max(0.0, (trip_days - pto_days) * 2.5)
        )
        candidates.append((score, deal))

    candidates.sort(key=lambda pair: pair[0], reverse=True)

    # Pick top distinct destinations
    picked: List[FlightDeal] = []
    picked_dests: set[str] = set()
    for _, deal in candidates:
        if deal.destination in picked_dests:
            continue
        picked.append(deal)
        picked_dests.add(deal.destination)
        if len(picked) >= max_deals:
            break

    logger.info(
        "[%s] Found %d qualifying deals (>=%.1f%% off); selected %d",
        market_code.upper(),
        len(candidates),
        min_discount_pct,
        len(picked),
    )
    return picked


def make_demo_deal(market_code: str) -> FlightDeal:
    """Create a realistic demo deal for offline verification and visual previews."""
    # Next upcoming Friday -> Tuesday (5 days, 4 nights, only 2-3 PTO days!)
    today = date.today()
    days_to_fri = (4 - today.weekday()) % 7
    depart = today + timedelta(days=days_to_fri + 28)
    ret = depart + timedelta(days=4)
    dep_s = depart.isoformat()
    ret_s = ret.isoformat()
    trip_days, nights, pto_days = count_pto_weekdays(dep_s, ret_s)

    if market_code == "kr":
        return FlightDeal(
            market="kr",
            origin="ICN",
            destination="NRT",
            origin_airport="ICN",
            destination_airport="NRT",
            depart_date=dep_s,
            return_date=ret_s,
            price=219000,
            baseline_price=360000,
            discount_pct=39.2,
            currency="KRW",
            airline="7C",
            flight_number="1102",
            transfers=0,
            duration_to_min=150,
            duration_back_min=165,
            trip_days=trip_days,
            nights=nights,
            pto_days=pto_days,
            aviasales_path=f"/search/ICN{depart.strftime('%d%m')}NRT{ret.strftime('%d%m')}1",
        )

    return FlightDeal(
        market="tw",
        origin="TPE",
        destination="KIX",
        origin_airport="TPE",
        destination_airport="KIX",
        depart_date=dep_s,
        return_date=ret_s,
        price=7680,
        baseline_price=11800,
        discount_pct=34.9,
        currency="TWD",
        airline="IT",
        flight_number="210",
        transfers=0,
        duration_to_min=160,
        duration_back_min=175,
        trip_days=trip_days,
        nights=nights,
        pto_days=pto_days,
        aviasales_path=f"/search/TPE{depart.strftime('%d%m')}KIX{ret.strftime('%d%m')}1",
    )
