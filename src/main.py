"""Main CLI orchestrator for the TW + KR dual-market x 5-platform flight deal autopilot."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv() -> bool:
        return False

from .affiliates import build_affiliate_links, sync_deals_json
from .card_generator import generate_boarding_pass_cards
from .config import (
    DEFAULT_MIN_DISCOUNT_PCT,
    MARKETS,
    OUTPUT_DIR,
    format_price,
    load_market_credentials,
    load_shared_credentials,
)
from .copywriter import build_copy_bundle
from .db import AutopilotDB
from .fetcher import FlightDeal, fetch_best_deals, make_demo_deal
from .publishers.facebook_page import publish_facebook_page
from .publishers.instagram import publish_instagram
from .publishers.threads import publish_threads
from .publishers.tiktok import publish_tiktok
from .publishers.x_twitter import publish_x
from .publishers.youtube import publish_youtube_shorts
from .r2_uploader import R2Uploader
from .trend_engine import build_trend_copy_bundle, fetch_best_trend
from .video_generator import generate_short_video, generate_trend_assets_and_video

ALL_PLATFORMS = ("threads", "instagram", "facebook", "youtube", "tiktok", "x")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("100ptofly")


def _has_any_configured_platform(creds, platforms: List[str]) -> bool:
    """Return True if at least one targeted platform has credentials configured for this market."""
    checks = {
        "threads": bool(creds.threads_access_token),
        "instagram": bool(creds.ig_access_token),
        "facebook": bool(creds.fb_page_id and creds.fb_page_access_token),
        "youtube": bool(creds.youtube_client_id and creds.youtube_client_secret and creds.youtube_refresh_token),
        "tiktok": bool(creds.tiktok_access_token),
        "x": bool(creds.x_api_key and creds.x_api_secret and creds.x_access_token and creds.x_access_token_secret),
    }
    return any(checks.get(p, False) for p in platforms)


def run_market(
    market_code: str,
    *,
    db: AutopilotDB,
    dry_run: bool,
    demo: bool,
    platforms: List[str],
    min_discount: float,
    max_deals: int,
    skip_video: bool,
) -> List[Dict[str, Any]]:
    shared = load_shared_credentials()
    market_creds = load_market_credentials(market_code)
    market_cfg = MARKETS[market_code]
    r2 = R2Uploader(shared)

    if not dry_run and not _has_any_configured_platform(market_creds, platforms):
        logger.info("[%s] No target platform credentials configured — skipping market cleanly.", market_code.upper())
        return []

    logger.info(
        "=== Starting market [%s] %s (%s) | dry_run=%s demo=%s platforms=%s ===",
        market_code.upper(),
        market_cfg.brand_name,
        market_cfg.handle,
        dry_run,
        demo,
        ",".join(platforms),
    )

    if demo:
        deals: List[FlightDeal] = [make_demo_deal(market_code)]
    else:
        deals = fetch_best_deals(
            market_code,
            shared.travelpayouts_token,
            db,
            min_discount_pct=min_discount,
            max_deals=max_deals,
            ignore_dedup=dry_run,
        )

    if not deals:
        logger.info("[%s] No new deals >=%.1f%% off found in this run.", market_code.upper(), min_discount)
        return []

    summaries: List[Dict[str, Any]] = []

    for deal in deals:
        # Preview episode number first; only consume permanently if not dry_run
        ep_num, ep_label = db.peek_next_episode(market_code)
        deal.episode_num = ep_num
        deal.episode_label = ep_label

        build_affiliate_links(deal, shared)
        copy = build_copy_bundle(deal)

        logger.info(
            "[%s] Selected %s: %s(%s)->%s(%s) %s (%s vs %s, -%.1f%%, %s~%s)",
            market_code.upper(),
            deal.episode_label,
            deal.origin_city,
            deal.origin,
            deal.dest_city,
            deal.destination,
            format_price(deal.price, market_code),
            deal.airline_name,
            format_price(deal.baseline_price, market_code),
            deal.discount_pct,
            deal.depart_date,
            deal.return_date,
        )

        # 1. Generate 4:5 & 9:16 boarding-pass cards
        cards = generate_boarding_pass_cards(deal, OUTPUT_DIR)

        # 2. Generate 9:16 edge-tts + ffmpeg short video when video platforms are targeted
        need_video = (
            not skip_video
            and (
                "youtube" in platforms
                or "tiktok" in platforms
                or ("instagram" in platforms and market_creds.ig_media_type == "REELS")
            )
        )
        video_path: Optional[Path] = None
        if need_video:
            video_path = generate_short_video(
                deal, cards.card_9x16_path, copy.tts_script, OUTPUT_DIR, creds=shared
            )

        # 3. Upload assets to Cloudflare R2 (for IG / Threads public HTTPS URLs + Bio Site)
        card_4x5_url = ""
        video_url = ""
        if not dry_run and r2.is_configured:
            key_prefix = f"cards/{market_code}/{deal.deal_id}"
            card_4x5_url = r2.upload_file(cards.card_4x5_path, f"{key_prefix}_4x5.jpg")
            if video_path and market_creds.ig_media_type == "REELS" and "instagram" in platforms:
                video_url = r2.upload_file(video_path, f"{key_prefix}_9x16.mp4")
        elif not dry_run and ("threads" in platforms or "instagram" in platforms or "facebook" in platforms):
            logger.warning(
                "[%s] R2 is not configured — Threads/Instagram image uploads require public HTTPS URLs.",
                market_code.upper(),
            )

        # 4. Publish YouTube Shorts FIRST so exact Shorts URL can funnel Threads / Bio Site traffic!
        results: Dict[str, Any] = {}
        published_youtube_url = ""

        if "youtube" in platforms:
            try:
                yt_res = publish_youtube_shorts(
                    market_creds, copy, video_path=video_path, dry_run=dry_run
                )
                results["youtube"] = yt_res
                if yt_res.get("status") == "published" and yt_res.get("url"):
                    published_youtube_url = str(yt_res["url"])
                    copy = build_copy_bundle(deal, youtube_url=published_youtube_url)
            except Exception as exc:
                logger.exception("[%s] YouTube Shorts publish failed", market_code.upper())
                results["youtube"] = {"status": "error", "error": str(exc)}

        # 5. Optional Bio Site sync (disabled by default so TW & KR remain 100% isolated & zero github.io exposure)
        if not dry_run and os.getenv("ENABLE_BIO_SITE_SYNC", "false").lower() == "true":
            sync_deals_json(
                deal,
                card_image_url=card_4x5_url,
                youtube_url=published_youtube_url,
            )
            logger.info("[%s] Synced deal %s to bio_site/deals.json", market_code.upper(), deal.deal_id)

        # 6. Publish to remaining platforms (Threads 1st reply & IG funnel straight to YouTube!)
        if "threads" in platforms:
            try:
                results["threads"] = publish_threads(
                    market_creds, copy, image_url=card_4x5_url, dry_run=dry_run
                )
            except Exception as exc:
                logger.exception("[%s] Threads publish failed", market_code.upper())
                results["threads"] = {"status": "error", "error": str(exc)}

        if "instagram" in platforms:
            try:
                results["instagram"] = publish_instagram(
                    market_creds,
                    copy,
                    image_url=card_4x5_url,
                    video_url=video_url,
                    dry_run=dry_run,
                )
            except Exception as exc:
                logger.exception("[%s] Instagram publish failed", market_code.upper())
                results["instagram"] = {"status": "error", "error": str(exc)}

        if "facebook" in platforms:
            try:
                results["facebook"] = publish_facebook_page(
                    market_creds,
                    copy,
                    image_url=card_4x5_url,
                    dry_run=dry_run,
                )
            except Exception as exc:
                logger.exception("[%s] Facebook Page publish failed", market_code.upper())
                results["facebook"] = {"status": "error", "error": str(exc)}

        if "tiktok" in platforms:
            try:
                results["tiktok"] = publish_tiktok(
                    market_creds, copy, video_path=video_path, dry_run=dry_run
                )
            except Exception as exc:
                logger.exception("[%s] TikTok publish failed", market_code.upper())
                results["tiktok"] = {"status": "error", "error": str(exc)}

        if "x" in platforms:
            try:
                results["x"] = publish_x(market_creds, copy, dry_run=dry_run)
            except Exception as exc:
                logger.exception("[%s] X publish failed", market_code.upper())
                results["x"] = {"status": "error", "error": str(exc)}

        # Commit episode number & 48h dedup record ONLY if at least 1 platform actually published
        any_published = any(r.get("status") == "published" for r in results.values())
        if not dry_run and any_published:
            db.consume_next_episode(market_code)
            db.record_published_deal(
                market=market_code,
                episode_label=deal.episode_label,
                origin=deal.origin,
                destination=deal.destination,
                depart_date=deal.depart_date,
                return_date=deal.return_date,
                price=deal.price,
                baseline_price=deal.baseline_price,
                discount_pct=deal.discount_pct,
                airline=deal.airline,
                results=results,
            )
            logger.info(
                "[%s] Committed %s to SQLite (48h dedup active).",
                market_code.upper(),
                deal.episode_label,
            )
        elif not dry_run:
            logger.warning(
                "[%s] No platform succeeded for %s; episode counter NOT consumed.",
                market_code.upper(),
                deal.episode_label,
            )

        summaries.append(
            {
                "market": market_code,
                "episode": deal.episode_label,
                "deal_id": deal.deal_id,
                "route": f"{deal.origin}->{deal.destination}",
                "price": format_price(deal.price, market_code),
                "discount_pct": deal.discount_pct,
                "card_4x5": str(cards.card_4x5_path),
                "card_9x16": str(cards.card_9x16_path),
                "video": str(video_path) if video_path else None,
                "card_4x5_url": card_4x5_url,
                "results": results,
            }
        )

    return summaries


def run_trend_market(
    market_code: str,
    *,
    db: AutopilotDB,
    dry_run: bool,
    demo: bool,
    platforms: List[str],
    skip_video: bool,
) -> List[Dict[str, Any]]:
    """Run the viral travel news / regulation Shorts pipeline for one market."""
    shared = load_shared_credentials()
    market_creds = load_market_credentials(market_code)
    market_cfg = MARKETS[market_code]
    r2 = R2Uploader(shared)

    if not dry_run and not _has_any_configured_platform(market_creds, platforms):
        logger.info("[%s] No target platform credentials configured — skipping market cleanly.", market_code.upper())
        return []

    logger.info(
        "=== Starting TREND mode [%s] %s (%s) | dry_run=%s demo=%s ===",
        market_code.upper(),
        market_cfg.brand_name,
        market_cfg.handle,
        dry_run,
        demo,
    )

    topic = fetch_best_trend(market_code, shared, db, demo=demo, ignore_dedup=dry_run)
    if not topic:
        logger.info("[%s] No fresh travel trend topic available.", market_code.upper())
        return []

    copy = build_trend_copy_bundle(topic, shared)
    need_video = not skip_video and (
        "youtube" in platforms
        or "tiktok" in platforms
        or ("instagram" in platforms and market_creds.ig_media_type == "REELS")
    )
    feed_card_path, video_path = generate_trend_assets_and_video(
        topic, OUTPUT_DIR, creds=shared, skip_video=not need_video
    )

    card_4x5_url = ""
    video_url = ""
    if not dry_run and r2.is_configured:
        key_prefix = f"trends/{market_code}/{topic.trend_key}"
        card_4x5_url = r2.upload_file(feed_card_path, f"{key_prefix}_4x5.jpg")
        if video_path and market_creds.ig_media_type == "REELS" and "instagram" in platforms:
            video_url = r2.upload_file(video_path, f"{key_prefix}_9x16.mp4")

    # Publish YouTube Shorts FIRST so exact Shorts URL funnels into Threads 1st reply!
    results: Dict[str, Any] = {}
    published_youtube_url = ""

    if "youtube" in platforms:
        try:
            yt_res = publish_youtube_shorts(market_creds, copy, video_path=video_path, dry_run=dry_run)
            results["youtube"] = yt_res
            if yt_res.get("status") == "published" and yt_res.get("url"):
                published_youtube_url = str(yt_res["url"])
                copy = build_trend_copy_bundle(topic, shared, youtube_url=published_youtube_url)
        except Exception as exc:
            logger.exception("[%s] Trend YouTube Shorts publish failed", market_code.upper())
            results["youtube"] = {"status": "error", "error": str(exc)}

    if "threads" in platforms:
        try:
            results["threads"] = publish_threads(market_creds, copy, image_url=card_4x5_url, dry_run=dry_run)
        except Exception as exc:
            logger.exception("[%s] Trend Threads publish failed", market_code.upper())
            results["threads"] = {"status": "error", "error": str(exc)}

    if "instagram" in platforms:
        try:
            results["instagram"] = publish_instagram(
                market_creds, copy, image_url=card_4x5_url, video_url=video_url, dry_run=dry_run
            )
        except Exception as exc:
            logger.exception("[%s] Trend Instagram publish failed", market_code.upper())
            results["instagram"] = {"status": "error", "error": str(exc)}

    if "facebook" in platforms:
        try:
            results["facebook"] = publish_facebook_page(
                market_creds, copy, image_url=card_4x5_url, dry_run=dry_run
            )
        except Exception as exc:
            logger.exception("[%s] Trend Facebook Page publish failed", market_code.upper())
            results["facebook"] = {"status": "error", "error": str(exc)}

    if "tiktok" in platforms:
        try:
            results["tiktok"] = publish_tiktok(market_creds, copy, video_path=video_path, dry_run=dry_run)
        except Exception as exc:
            logger.exception("[%s] Trend TikTok publish failed", market_code.upper())
            results["tiktok"] = {"status": "error", "error": str(exc)}

    if "x" in platforms:
        try:
            results["x"] = publish_x(market_creds, copy, dry_run=dry_run)
        except Exception as exc:
            logger.exception("[%s] Trend X publish failed", market_code.upper())
            results["x"] = {"status": "error", "error": str(exc)}

    any_published = any(r.get("status") == "published" for r in results.values())
    if not dry_run and any_published:
        db.record_published_trend(
            market=market_code,
            trend_key=topic.trend_key,
            title=topic.hook_headline,
            source_url=topic.source_url,
            results=results,
        )
        logger.info("[%s] Committed trend '%s' to SQLite (14d dedup active).", market_code.upper(), topic.trend_key)

    return [
        {
            "mode": "trend",
            "market": market_code,
            "trend_key": topic.trend_key,
            "headline": topic.hook_headline,
            "card_4x5": str(feed_card_path),
            "video": str(video_path) if video_path else None,
            "youtube_url": published_youtube_url,
            "results": results,
        }
    ]


def _resolve_auto_mode() -> str:
    """In 3x/day cron schedule: 04:00 UTC (noon TPE/ICN) -> 'trend', morning & evening -> 'deals'."""
    utc_hour = datetime.now(timezone.utc).hour
    return "trend" if 3 <= utc_hour <= 7 else "deals"


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="100ptofly TW + KR Dual-Market Flight & Trend Autopilot"
    )
    parser.add_argument(
        "--mode",
        choices=("deals", "trend", "auto"),
        default="deals",
        help="Content mode: 'deals' (flight deals), 'trend' (viral travel rules/news), or 'auto' (2 deals + 1 trend/day).",
    )
    parser.add_argument(
        "--market",
        choices=("tw", "kr", "all"),
        default="all",
        help="Target market to run (default: all).",
    )
    parser.add_argument(
        "--platforms",
        default="all",
        help="Comma-separated platforms (threads,instagram,youtube,tiktok,x) or 'all'.",
    )
    parser.add_argument(
        "--min-discount",
        type=float,
        default=DEFAULT_MIN_DISCOUNT_PCT,
        help=f"Minimum discount %% vs baseline fare (default: {DEFAULT_MIN_DISCOUNT_PCT}).",
    )
    parser.add_argument(
        "--max-deals",
        type=int,
        default=1,
        help="Maximum deals to publish per market per run (default: 1).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate assets & preview API payloads without publishing or consuming episode numbers.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use synthetic demo flight deals (no Travelpayouts API call).",
    )
    parser.add_argument(
        "--skip-video",
        action="store_true",
        help="Skip ffmpeg/edge-tts short video rendering.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    load_dotenv()
    args = parse_args(argv)

    if args.platforms.strip().lower() == "all":
        platforms = list(ALL_PLATFORMS)
    else:
        platforms = [p.strip().lower() for p in args.platforms.split(",") if p.strip()]
        invalid = [p for p in platforms if p not in ALL_PLATFORMS]
        if invalid:
            logger.error("Invalid platforms: %s (choose from %s)", invalid, ALL_PLATFORMS)
            return 2

    effective_mode = _resolve_auto_mode() if args.mode == "auto" else args.mode
    target_markets = ["tw", "kr"] if args.market == "all" else [args.market]
    db = AutopilotDB()
    all_summaries: List[Dict[str, Any]] = []
    any_hard_error = False

    for m in target_markets:
        try:
            if effective_mode == "trend":
                summaries = run_trend_market(
                    m,
                    db=db,
                    dry_run=args.dry_run,
                    demo=args.demo,
                    platforms=platforms,
                    skip_video=args.skip_video,
                )
            else:
                summaries = run_market(
                    m,
                    db=db,
                    dry_run=args.dry_run,
                    demo=args.demo,
                    platforms=platforms,
                    min_discount=args.min_discount,
                    max_deals=args.max_deals,
                    skip_video=args.skip_video,
                )
            all_summaries.extend(summaries)
            for s in summaries:
                for res in s.get("results", {}).values():
                    if res.get("status") == "error":
                        any_hard_error = True
        except Exception:
            logger.exception("Unhandled error in market %s", m)
            any_hard_error = True

    print(json.dumps(all_summaries, ensure_ascii=False, indent=2))
    return 1 if any_hard_error else 0


if __name__ == "__main__":
    sys.exit(main())
