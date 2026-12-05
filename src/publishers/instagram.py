"""Instagram Graph API publisher with automatic IG* vs EAA* token host detection.

- Token starting with 'IG'  -> https://graph.instagram.com/v22.0 (Instagram Login)
- Token starting with 'EAA' -> https://graph.facebook.com/v22.0  (Facebook Login / Page-linked)
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Tuple

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

GRAPH_VERSION = "v22.0"


def resolve_instagram_host(access_token: str) -> Tuple[str, str]:
    """Return (api_base_url, token_mode) by inspecting the token prefix."""
    token = access_token.strip()
    if token.startswith("IG"):
        return f"https://graph.instagram.com/{GRAPH_VERSION}", "IG_LOGIN"
    return f"https://graph.facebook.com/{GRAPH_VERSION}", "EAA_FB_LOGIN"


def _resolve_ig_user_id(base_url: str, access_token: str, configured_id: str) -> str:
    if configured_id and configured_id.lower() != "me":
        return configured_id

    resp = requests.get(
        f"{base_url}/me",
        params={"fields": "user_id,id,username", "access_token": access_token},
        timeout=20,
    )
    data = resp.json() if resp.content else {}
    if resp.status_code != 200:
        raise RuntimeError(f"Instagram /me lookup failed (HTTP {resp.status_code}): {data}")

    # Instagram Login returns both app-scoped `id` and IG `user_id`; prefer `user_id` if present
    resolved = str(data.get("user_id") or data.get("id") or "")
    if not resolved:
        raise RuntimeError(f"Could not determine IG user ID from /me response: {data}")
    return resolved


def _poll_ig_container(base_url: str, creation_id: str, access_token: str, timeout_s: int = 90) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(
            f"{base_url}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            code = str(data.get("status_code", "")).upper()
            if code in ("FINISHED", "PUBLISHED"):
                return
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram container {creation_id} failed: {data}")
        time.sleep(3)


def publish_instagram(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    image_url: str,
    video_url: str = "",
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not creds.ig_access_token:
        return {"status": "skipped", "reason": "missing_credentials"}

    base_url, token_mode = resolve_instagram_host(creds.ig_access_token)
    media_type = creds.ig_media_type if creds.ig_media_type in ("IMAGE", "REELS") else "IMAGE"
    if media_type == "REELS" and not video_url:
        media_type = "IMAGE"

    if dry_run:
        return {
            "status": "dry_run",
            "api_base": base_url,
            "token_mode": token_mode,
            "media_type": media_type,
        }

    user_id = _resolve_ig_user_id(base_url, creds.ig_access_token, creds.ig_user_id)

    payload: Dict[str, Any] = {
        "caption": copy.instagram_caption,
        "access_token": creds.ig_access_token,
    }
    if media_type == "REELS":
        payload["media_type"] = "REELS"
        payload["video_url"] = video_url
        payload["share_to_feed"] = "true"
        poll_timeout = 180
    else:
        if not image_url:
            raise ValueError("Instagram IMAGE publishing requires a public HTTPS image_url (from R2).")
        payload["image_url"] = image_url
        poll_timeout = 60

    create_resp = requests.post(f"{base_url}/{user_id}/media", data=payload, timeout=30)
    create_json = create_resp.json() if create_resp.content else {}
    if create_resp.status_code != 200 or "id" not in create_json:
        raise RuntimeError(
            f"Instagram create container failed ({token_mode}, HTTP {create_resp.status_code}): {create_json}"
        )
    creation_id = str(create_json["id"])

    _poll_ig_container(base_url, creation_id, creds.ig_access_token, timeout_s=poll_timeout)

    pub_resp = requests.post(
        f"{base_url}/{user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": creds.ig_access_token},
        timeout=30,
    )
    pub_json = pub_resp.json() if pub_resp.content else {}
    if pub_resp.status_code != 200 or "id" not in pub_json:
        raise RuntimeError(
            f"Instagram media_publish failed ({token_mode}, HTTP {pub_resp.status_code}): {pub_json}"
        )

    post_id = str(pub_json["id"])
    logger.info(
        "[%s] Instagram %s published (%s): id=%s",
        creds.market.upper(),
        media_type,
        token_mode,
        post_id,
    )
    return {
        "status": "published",
        "post_id": post_id,
        "token_mode": token_mode,
        "media_type": media_type,
    }
