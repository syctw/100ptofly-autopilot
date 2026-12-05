"""Facebook Brand Page official Graph API v22.0 publisher.

Posts ONLY to the dedicated Brand Facebook Page (`{PREFIX}_FB_PAGE_ID`) — NEVER to any personal profile:
- Step 1: Publish boarding-pass / Travel Alert photo post WITHOUT external URL (avoids reach throttling).
- Step 2: Automatically post 1st comment containing the YouTube Shorts URL + tracked affiliate links.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

FB_GRAPH_BASE = "https://graph.facebook.com/v22.0"


def _resolve_page_access_token(page_id: str, token: str) -> str:
    """If a Facebook User/System token is provided, exchange it for the target Page Access Token."""
    try:
        resp = requests.get(
            f"{FB_GRAPH_BASE}/{page_id}",
            params={"fields": "access_token", "access_token": token},
            timeout=20,
        )
        if resp.status_code == 200:
            page_tok = str(resp.json().get("access_token") or "").strip()
            if page_tok:
                return page_tok
    except Exception:
        pass
    return token


def _build_fb_message(creds: MarketPlatformCredentials, copy: PlatformCopyBundle) -> str:
    """Combine main copy with clickable YouTube + affiliate + cross-platform links directly in FB post body."""
    # Remove Threads-specific "1st comment" pointer lines so FB post reads cleanly and natively
    clean_lines = [
        ln for ln in copy.threads_main.splitlines()
        if "第一則留言" not in ln and "첫 번째 댓글" not in ln
    ]
    body = "\n".join(clean_lines).strip()
    if creds.market == "tw":
        cross_links = (
            f"\n\n{copy.threads_reply}\n\n"
            f"📸 Instagram：https://www.instagram.com/100ptofly.tw/\n"
            f"🧵 Threads：https://www.threads.net/@100ptofly.tw"
        )
    else:
        cross_links = (
            f"\n\n{copy.threads_reply}\n\n"
            f"📸 인스타그램: https://www.instagram.com/100ptofly.kr/\n"
            f"🧵 스레드: https://www.threads.net/@100ptofly.kr"
        )
    return f"{body}{cross_links}"


def publish_facebook_page(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    image_url: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    page_id = creds.fb_page_id
    # Require explicit FB_PAGE_ACCESS_TOKEN (with pages_manage_posts) so an IG-only EAA token never causes 403 noise
    raw_token = creds.fb_page_access_token
    if not (page_id and raw_token):
        return {"status": "skipped", "reason": "missing_credentials"}

    fb_message = _build_fb_message(creds, copy)

    if dry_run:
        return {
            "status": "dry_run",
            "page_id": page_id,
            "has_links": ("https://" in fb_message),
            "message_length": len(fb_message),
        }

    if not image_url:
        raise ValueError("Facebook Page photo publishing requires a public HTTPS image_url (from R2).")

    page_token = _resolve_page_access_token(page_id, raw_token)

    # Publish photo post with direct clickable YouTube + affiliate + IG/Threads links in post body
    photo_resp = requests.post(
        f"{FB_GRAPH_BASE}/{page_id}/photos",
        data={
            "url": image_url,
            "message": fb_message,
            "published": "true",
            "access_token": page_token,
        },
        timeout=30,
    )
    photo_json = photo_resp.json() if photo_resp.content else {}
    if photo_resp.status_code != 200 or ("id" not in photo_json and "post_id" not in photo_json):
        raise RuntimeError(
            f"Facebook Page photo publish failed (HTTP {photo_resp.status_code}): {photo_json}"
        )

    post_id = str(photo_json.get("post_id") or photo_json.get("id"))
    logger.info("[%s] Facebook Brand Page post published with monetization links: post_id=%s", creds.market.upper(), post_id)

    return {
        "status": "published",
        "page_id": page_id,
        "post_id": post_id,
    }
