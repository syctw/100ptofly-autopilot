"""Same-date affiliate deep links (Aviasales, Agoda, Trip.com, Klook) and bio_site/deals.json sync."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlencode

from .config import (
    DEALS_JSON_PATH,
    DESTINATIONS,
    MARKETS,
    SharedCredentials,
    format_price,
)
from .fetcher import FlightDeal


def build_affiliate_links(deal: FlightDeal, creds: SharedCredentials) -> Dict[str, str]:
    """Build same-date flight + hotel + experience deep links for a FlightDeal."""
    market_cfg = MARKETS[deal.market]
    dest_info = DESTINATIONS.get(deal.destination.upper())
    city_en = dest_info.en if dest_info else deal.destination.upper()

    # 1. Flight (Aviasales via Travelpayouts marker)
    if deal.aviasales_path and deal.aviasales_path.startswith("http"):
        base_flight = deal.aviasales_path
    elif deal.aviasales_path:
        path = deal.aviasales_path if deal.aviasales_path.startswith("/") else f"/{deal.aviasales_path}"
        base_flight = f"https://www.aviasales.com{path}"
    else:
        dep_dm = deal.depart_date[8:10] + deal.depart_date[5:7]
        ret_dm = deal.return_date[8:10] + deal.return_date[5:7]
        base_flight = f"https://www.aviasales.com/search/{deal.origin}{dep_dm}{deal.destination}{ret_dm}1"

    flight_sep = "&" if "?" in base_flight else "?"
    flight_params = urlencode(
        {
            "marker": creds.travelpayouts_marker or "100ptofly",
            "currency": market_cfg.currency.lower(),
            "locale": market_cfg.locale.lower(),
        }
    )
    flight_url = f"{base_flight}{flight_sep}{flight_params}"

    # 2. Agoda same-date hotel deep link
    agoda_params: Dict[str, str] = {
        "pcs": "1",
        "checkIn": deal.depart_date,
        "los": str(deal.nights),
        "rooms": "1",
        "adults": "2",
        "currency": market_cfg.currency,
        "hl": market_cfg.agoda_hl,
    }
    if creds.agoda_cid:
        agoda_params["cid"] = creds.agoda_cid
    if dest_info and dest_info.agoda_city_id:
        agoda_params["city"] = dest_info.agoda_city_id
    else:
        agoda_params["textToSearch"] = city_en
    agoda_url = f"https://www.agoda.com/partners/partnersearch.aspx?{urlencode(agoda_params)}"

    # 3. Trip.com localized same-date round-trip flight & hotel deep links (kr.trip.com / tw.trip.com)
    trip_host = "kr.trip.com" if deal.market == "kr" else "tw.trip.com"
    trip_flight_params: Dict[str, str] = {
        "dcity": deal.origin.lower(),
        "acity": deal.destination.lower(),
        "ddate": deal.depart_date,
        "rdate": deal.return_date,
        "flighttype": "rt",
        "triptype": "rt",
        "class": "y",
        "quantity": "1",
        "locale": market_cfg.trip_locale,
        "curr": market_cfg.currency,
    }
    if creds.trip_alliance_id:
        trip_flight_params["Allianceid"] = creds.trip_alliance_id
    if creds.trip_sid:
        trip_flight_params["SID"] = creds.trip_sid
    trip_flight_url = f"https://{trip_host}/flights/showfarefirst?{urlencode(trip_flight_params)}"

    trip_params: Dict[str, str] = {
        "checkin": deal.depart_date,
        "checkout": deal.return_date,
        "curr": market_cfg.currency,
        "locale": market_cfg.trip_locale,
    }
    if dest_info and dest_info.trip_city_id:
        trip_params["city"] = dest_info.trip_city_id
    else:
        trip_params["cityName"] = city_en
    if creds.trip_alliance_id:
        trip_params["Allianceid"] = creds.trip_alliance_id
    if creds.trip_sid:
        trip_params["SID"] = creds.trip_sid
    trip_url = f"https://{trip_host}/hotels/list?{urlencode(trip_params)}"

    # 4. Klook (use direct KLOOK_AID deep link if configured, otherwise active Travelpayouts tracked link!)
    if creds.klook_aid:
        klook_params: Dict[str, str] = {
            "query": city_en,
            "start_date": deal.depart_date,
            "end_date": deal.return_date,
            "aid": creds.klook_aid,
        }
        klook_url = f"https://www.klook.com/{market_cfg.klook_lang}/search/result/?{urlencode(klook_params)}"
    else:
        klook_url = creds.klook_tp_url

    # 5. Airalo eSIM (active Travelpayouts tracked link — 12% commission, 30-day cookie)
    airalo_url = creds.airalo_tp_url

    # 6. Bio site deep anchor URL (internal archive only; never placed in public posts)
    deal_id = (
        f"{deal.market}-{deal.episode_label.lstrip('#')}-"
        f"{deal.origin.lower()}-{deal.destination.lower()}-{deal.depart_date.replace('-', '')}"
    )
    deal.deal_id = deal_id
    bio_base = creds.bio_site_url.rstrip("/") + "/"
    bio_url = f"{bio_base}?lang={deal.market}#{deal_id}"

    links = {
        "bio": bio_url,
        "flight": flight_url,
        "trip_flight": trip_flight_url,
        "agoda": agoda_url,
        "trip": trip_url,
        "klook": klook_url,
        "airalo": airalo_url,
        # Tracking flags so copywriter only surfaces revenue-tracked links!
        "has_agoda_tracking": "1" if creds.agoda_cid else "",
        "has_trip_tracking": "1" if creds.trip_alliance_id else "",
    }
    deal.links = links
    return links


def sync_deals_json(
    deal: FlightDeal,
    *,
    card_image_url: str = "",
    youtube_url: str = "",
    deals_json_path: Path = DEALS_JSON_PATH,
    max_entries: int = 40,
) -> Dict[str, object]:
    """Upsert a deal into bio_site/deals.json for the bilingual GitHub Pages site."""
    deals_json_path.parent.mkdir(parents=True, exist_ok=True)
    market_cfg = MARKETS[deal.market]

    existing: Dict[str, object] = {"updated_at": "", "deals": []}
    if deals_json_path.exists():
        try:
            loaded = json.loads(deals_json_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("deals"), list):
                existing = loaded
        except Exception:
            pass

    now_iso = datetime.now(timezone.utc).isoformat()
    entry = {
        "id": deal.deal_id,
        "market": deal.market,
        "brand": market_cfg.brand_name,
        "handle": market_cfg.handle,
        "episode": deal.episode_label,
        "origin": deal.origin,
        "origin_city": deal.origin_city,
        "destination": deal.destination,
        "dest_city": deal.dest_city,
        "dest_country": deal.dest_country,
        "depart_date": deal.depart_date,
        "return_date": deal.return_date,
        "trip_days": deal.trip_days,
        "nights": deal.nights,
        "pto_days": deal.pto_days,
        "price": deal.price,
        "price_formatted": format_price(deal.price, deal.market),
        "baseline_price": deal.baseline_price,
        "baseline_formatted": format_price(deal.baseline_price, deal.market),
        "discount_pct": deal.discount_pct,
        "currency": deal.currency,
        "airline": deal.airline,
        "airline_name": deal.airline_name,
        "is_direct": deal.is_direct,
        "card_image_url": card_image_url,
        "youtube_url": youtube_url or market_cfg.youtube_channel_url,
        "links": deal.links,
        "published_at": now_iso,
    }

    deals_list: List[dict] = [
        d for d in existing.get("deals", []) if isinstance(d, dict) and d.get("id") != deal.deal_id
    ]
    deals_list.insert(0, entry)
    deals_list = deals_list[:max_entries]

    payload = {
        "updated_at": now_iso,
        "markets": {
            "tw": {
                "brand": MARKETS["tw"].brand_name,
                "handle": MARKETS["tw"].handle,
                "currency": MARKETS["tw"].currency,
                "origins": list(MARKETS["tw"].origins),
            },
            "kr": {
                "brand": MARKETS["kr"].brand_name,
                "handle": MARKETS["kr"].handle,
                "currency": MARKETS["kr"].currency,
                "origins": list(MARKETS["kr"].origins),
            },
        },
        "deals": deals_list,
    }
    deals_json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return entry
