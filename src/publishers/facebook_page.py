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

    if dry_run:
        return {
            "status": "dry_run",
            "page_id": page_id,
            "main_has_url": ("http://" in copy.threads_main or "https://" in copy.threads_main),
        }

    if not image_url:
        raise ValueError("Facebook Page photo publishing requires a public HTTPS image_url (from R2).")

    page_token = _resolve_page_access_token(page_id, raw_token)

    # Step 1: Publish photo post WITHOUT external link (protects FB organic reach)
    photo_resp = requests.post(
        f"{FB_GRAPH_BASE}/{page_id}/photos",
        data={
            "url": image_url,
            "message": copy.threads_main,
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
    logger.info("[%s] Facebook Brand Page post published: post_id=%s", creds.market.upper(), post_id)

    # Step 2: Post 1st comment with YouTube Shorts URL + tracked affiliate links
    comment_id = None
    comment_error = None
    try:
        cmt_resp = requests.post(
            f"{FB_GRAPH_BASE}/{post_id}/comments",
            data={
                "message": copy.threads_reply,
                "access_token": page_token,
            },
            timeout=25,
        )
        cmt_json = cmt_resp.json() if cmt_resp.content else {}
        if cmt_resp.status_code == 200 and "id" in cmt_json:
            comment_id = str(cmt_json["id"])
            logger.info("[%s] Facebook Page 1st comment published: id=%s", creds.market.upper(), comment_id)
        else:
            comment_error = str(cmt_json)
            logger.warning("[%s] Facebook Page 1st comment failed: %s", creds.market.upper(), cmt_json)
    except Exception as exc:
        comment_error = str(exc)
        logger.warning("[%s] Facebook Page 1st comment exception: %s", creds.market.upper(), exc)

    return {
        "status": "published",
        "page_id": page_id,
        "post_id": post_id,
        "comment_id": comment_id,
        "comment_error": comment_error,
    }
