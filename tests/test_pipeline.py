"""Automated verification suite for 100ptofly-autopilot."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src.affiliates import build_affiliate_links, sync_deals_json
from src.card_generator import (
    generate_boarding_pass_cards,
    render_subtitle_banner,
    render_trend_feed_card,
    render_trend_scene_slide,
    render_video_cta_overlay,
    render_video_hook_overlay,
)
from src.trend_engine import build_trend_copy_bundle, fetch_best_trend
from src.video_generator import _pick_bgm_track
from src.config import SharedCredentials, load_market_credentials
from src.copywriter import build_copy_bundle
from src.db import AutopilotDB
from src.fetcher import is_domestic_destination, make_demo_deal
from src.main import main as cli_main
from src.publishers.instagram import resolve_instagram_host
from src.publishers.threads import publish_threads
from src.publishers.x_twitter import build_oauth1_header, publish_x
from src.r2_uploader import build_sigv4_headers


class AutopilotTestSuite(unittest.TestCase):
    def test_strict_tw_kr_credential_isolation(self) -> None:
        env = {
            "TW_THREADS_ACCESS_TOKEN": "tw_th_secret",
            "TW_IG_ACCESS_TOKEN": "IGAA_tw_only",
            "KR_THREADS_ACCESS_TOKEN": "kr_th_secret",
            "KR_IG_ACCESS_TOKEN": "EAA_kr_only",
        }
        with patch.dict(os.environ, env, clear=True):
            tw = load_market_credentials("tw")
            kr = load_market_credentials("kr")

        self.assertEqual(tw.threads_access_token, "tw_th_secret")
        self.assertEqual(tw.threads_user_id, "me")
        self.assertEqual(tw.ig_access_token, "IGAA_tw_only")
        self.assertEqual(tw.tiktok_mode, "inbox")
        self.assertFalse(tw.x_include_link)

        self.assertEqual(kr.threads_access_token, "kr_th_secret")
        self.assertEqual(kr.ig_access_token, "EAA_kr_only")
        self.assertNotEqual(tw.threads_access_token, kr.threads_access_token)

    def test_sqlite_episode_numbering_and_48h_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = AutopilotDB(Path(tmp) / "test.db")
            self.assertEqual(db.peek_next_episode("kr"), (1, "#001"))
            self.assertEqual(db.consume_next_episode("kr"), (1, "#001"))
            self.assertEqual(db.consume_next_episode("kr"), (2, "#002"))
            # TW counter is completely independent from KR
            self.assertEqual(db.peek_next_episode("tw"), (1, "#001"))
            # Wrap check #100 -> #001
            self.assertEqual(db.format_episode(100), "#100")
            self.assertEqual(db.format_episode(101), "#001")

            self.assertFalse(db.is_duplicate("kr", "ICN", "NRT", "2026-07-01", "2026-07-05"))
            db.record_published_deal(
                market="kr",
                episode_label="#001",
                origin="ICN",
                destination="NRT",
                depart_date="2026-07-01",
                return_date="2026-07-05",
                price=219000,
                baseline_price=360000,
                discount_pct=39.2,
                airline="7C",
                results={"threads": {"status": "published"}},
            )
            self.assertTrue(db.is_duplicate("kr", "ICN", "NRT", "2026-07-01", "2026-07-05"))
            # Same route within 48h is also deduped
            self.assertTrue(db.is_duplicate("kr", "ICN", "NRT", "2026-08-01", "2026-08-05"))
            # Different route is allowed
            self.assertFalse(db.is_duplicate("kr", "ICN", "KIX", "2026-07-01", "2026-07-05"))

    def test_affiliate_deep_links_and_deals_json_sync(self) -> None:
        shared = SharedCredentials(
            travelpayouts_token="tok",
            travelpayouts_marker="555123",
            agoda_cid="1900001",
            trip_alliance_id="3880001",
            trip_sid="2200001",
            klook_aid="44001",
            r2_account_id="acc",
            r2_access_key_id="ak",
            r2_secret_access_key="sk",
            r2_bucket_name="bkt",
            r2_public_base_url="https://pub-demo.r2.dev",
            bio_site_url="https://syctw.github.io/100ptofly-autopilot/",
        )
        deal = make_demo_deal("kr")
        links = build_affiliate_links(deal, shared)
        self.assertIn("marker=555123", links["flight"])
        self.assertIn("kr.trip.com/flights/showfarefirst", links["trip_flight"])
        self.assertIn(f"ddate={deal.depart_date}", links["trip_flight"])
        self.assertIn(f"rdate={deal.return_date}", links["trip_flight"])
        self.assertIn("Allianceid=3880001", links["trip_flight"])
        self.assertIn(f"checkIn={deal.depart_date}", links["agoda"])
        self.assertIn(f"los={deal.nights}", links["agoda"])
        self.assertIn("cid=1900001", links["agoda"])
        self.assertIn(f"checkin={deal.depart_date}", links["trip"])
        self.assertIn(f"checkout={deal.return_date}", links["trip"])
        self.assertIn("Allianceid=3880001", links["trip"])
        self.assertIn("aid=44001", links["klook"])
        self.assertIn("syctw.github.io/100ptofly-autopilot/?lang=kr#", links["bio"])

        with tempfile.TemporaryDirectory() as tmp:
            deals_path = Path(tmp) / "deals.json"
            sync_deals_json(deal, card_image_url="https://pub-demo.r2.dev/card.jpg", deals_json_path=deals_path)
            saved = json.loads(deals_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["deals"]), 1)
            self.assertEqual(saved["deals"][0]["market"], "kr")

    def test_boarding_pass_cards_4x5_and_9x16(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for market in ("tw", "kr"):
                deal = make_demo_deal(market)
                cards = generate_boarding_pass_cards(deal, output_dir=Path(tmp))
                self.assertTrue(cards.card_4x5_path.exists())
                self.assertTrue(cards.card_9x16_path.exists())
                with Image.open(cards.card_4x5_path) as im45:
                    self.assertEqual(im45.size, (1080, 1350))
                with Image.open(cards.card_9x16_path) as im916:
                    self.assertEqual(im916.size, (1080, 1920))

                hook_img = render_video_hook_overlay(deal, Path(tmp) / f"{market}_hook.jpg", transparent_bg=False)
                cta_img = render_video_cta_overlay(deal, Path(tmp) / f"{market}_cta.png", transparent_bg=True)
                sub_img = render_subtitle_banner("ICN→NRT ₩219,000 (-39%)", market, Path(tmp) / f"{market}_sub.png")
                self.assertTrue(hook_img.exists() and cta_img.exists() and sub_img.exists())

            bgm = _pick_bgm_track("kr-001")
            self.assertIsNotNone(bgm)
            self.assertTrue(bgm.exists())

    def test_r2_sigv4_signing(self) -> None:
        fixed_dt = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)
        url, headers = build_sigv4_headers(
            method="PUT",
            account_id="acct123",
            bucket="my-bucket",
            object_key="cards/kr/test.jpg",
            payload=b"hello-world",
            content_type="image/jpeg",
            access_key_id="AKIA_TEST",
            secret_access_key="SECRET_TEST",
            now=fixed_dt,
        )
        self.assertEqual(url, "https://acct123.r2.cloudflarestorage.com/my-bucket/cards/kr/test.jpg")
        self.assertEqual(headers["X-Amz-Date"], "20261205T120000Z")
        self.assertTrue(headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIA_TEST/20261205/auto/s3/aws4_request"))

    def test_instagram_token_host_detection(self) -> None:
        host_ig, mode_ig = resolve_instagram_host("IGAA_sample_token_123")
        self.assertEqual(host_ig, "https://graph.instagram.com/v22.0")
        self.assertEqual(mode_ig, "IG_LOGIN")

        host_fb, mode_fb = resolve_instagram_host("EAAB_sample_token_456")
        self.assertEqual(host_fb, "https://graph.facebook.com/v22.0")
        self.assertEqual(mode_fb, "EAA_FB_LOGIN")

    def test_threads_no_link_main_and_x_budget_mode(self) -> None:
        shared = SharedCredentials("t", "m", "", "", "", "", "", "", "", "", "", "https://syctw.github.io/100ptofly-autopilot/")
        for market in ("tw", "kr"):
            deal = make_demo_deal(market)
            build_affiliate_links(deal, shared)
            copy = build_copy_bundle(deal)
            self.assertNotIn("http://", copy.threads_main)
            self.assertNotIn("https://", copy.threads_main)
            self.assertIn("https://", copy.threads_reply)
            self.assertLessEqual(len(copy.threads_reply), 500)
            self.assertNotIn("http://", copy.x_text)
            self.assertNotIn("https://", copy.x_text)
            # Zero github.io leakage anywhere in public copy (strict TW/KR isolation + direct monetization)
            for field_text in (
                copy.threads_main,
                copy.threads_reply,
                copy.instagram_caption,
                copy.youtube_description,
                copy.youtube_comment,
                copy.tiktok_caption,
                copy.x_text,
                copy.x_text_with_link,
            ):
                self.assertNotIn("github.io", field_text)
            self.assertIn("https://", copy.youtube_comment)

        with patch.dict(
            os.environ,
            {
                "KR_THREADS_ACCESS_TOKEN": "tok",
                "KR_X_API_KEY": "k",
                "KR_X_API_SECRET": "s",
                "KR_X_ACCESS_TOKEN": "at",
                "KR_X_ACCESS_TOKEN_SECRET": "ats",
            },
            clear=True,
        ):
            kr_creds = load_market_credentials("kr")
            th_res = publish_threads(kr_creds, copy, image_url="https://example.com/a.jpg", dry_run=True)
            self.assertEqual(th_res["user_id"], "me")
            self.assertFalse(th_res["main_has_url"])

            x_res = publish_x(kr_creds, copy, dry_run=True)
            self.assertEqual(x_res["mode"], "budget_no_link_0.015")
            self.assertFalse(x_res["has_url"])

        oauth_hdr = build_oauth1_header(
            method="POST",
            url="https://api.x.com/2/tweets",
            consumer_key="ck",
            consumer_secret="cs",
            access_token="at",
            access_token_secret="ats",
        )
        self.assertTrue(oauth_hdr.startswith("OAuth "))
        self.assertIn("oauth_signature=", oauth_hdr)

    def test_international_only_excludes_domestic_routes(self) -> None:
        for dom_kr in ("CJU", "PUS", "GMP", "TAE", "ICN", "SEL"):
            self.assertTrue(is_domestic_destination("kr", dom_kr))
        for intl_kr in ("NRT", "KIX", "FUK", "TPE", "BKK", "DAD", "SIN"):
            self.assertFalse(is_domestic_destination("kr", intl_kr))

        for dom_tw in ("KHH", "TSA", "RMQ", "MZG", "KNH", "TPE"):
            self.assertTrue(is_domestic_destination("tw", dom_tw))
        for intl_tw in ("NRT", "KIX", "ICN", "CJU", "BKK", "DAD"):
            self.assertFalse(is_domestic_destination("tw", intl_tw))

    def test_trend_engine_dedup_cards_and_copy(self) -> None:
        shared = SharedCredentials("t", "m", "", "", "", "", "", "", "", "", "", "https://syctw.github.io/100ptofly-autopilot/")
        with tempfile.TemporaryDirectory() as tmp:
            db = AutopilotDB(Path(tmp) / "trend.db")
            for market in ("tw", "kr"):
                topic = fetch_best_trend(market, shared, db, demo=True)
                self.assertIsNotNone(topic)
                copy = build_trend_copy_bundle(topic, shared, youtube_url="https://youtube.com/shorts/demo123")
                self.assertNotIn("http://", copy.threads_main)
                self.assertNotIn("https://", copy.threads_main)
                self.assertIn("https://youtube.com/shorts/demo123", copy.threads_reply)
                self.assertLessEqual(len(copy.threads_reply), 500)
                self.assertNotIn("https://", copy.x_text)
                for field_text in (
                    copy.threads_main,
                    copy.threads_reply,
                    copy.instagram_caption,
                    copy.youtube_description,
                    copy.tiktok_caption,
                    copy.x_text,
                    copy.x_text_with_link,
                ):
                    self.assertNotIn("github.io", field_text)

                feed_card = render_trend_feed_card(
                    market_code=market,
                    badge=topic.badge,
                    hook_headline=topic.hook_headline,
                    points=topic.points,
                    takeaway=topic.takeaway,
                    out_path=Path(tmp) / f"{market}_trend_4x5.jpg",
                )
                self.assertTrue(feed_card.exists())
                with Image.open(feed_card) as im:
                    self.assertEqual(im.size, (1080, 1350))

                scene = render_trend_scene_slide(
                    market_code=market,
                    scene_type="point1",
                    badge=topic.badge,
                    hook_headline=topic.hook_headline,
                    points=topic.points,
                    takeaway=topic.takeaway,
                    out_path=Path(tmp) / f"{market}_trend_pt1.jpg",
                )
                self.assertTrue(scene.exists())
                with Image.open(scene) as im:
                    self.assertEqual(im.size, (1080, 1920))

                self.assertFalse(db.is_trend_duplicate(market, topic.trend_key))
                db.record_published_trend(
                    market=market,
                    trend_key=topic.trend_key,
                    title=topic.hook_headline,
                    source_url=topic.source_url,
                    results={"youtube": {"status": "published"}},
                )
                self.assertTrue(db.is_trend_duplicate(market, topic.trend_key))

    def test_cli_demo_dry_run_both_markets(self) -> None:
        rc = cli_main(["--market", "all", "--demo", "--dry-run", "--skip-video"])
        self.assertEqual(rc, 0)
        rc_trend = cli_main(["--mode", "trend", "--market", "all", "--demo", "--dry-run", "--skip-video"])
        self.assertEqual(rc_trend, 0)


if __name__ == "__main__":
    unittest.main()
