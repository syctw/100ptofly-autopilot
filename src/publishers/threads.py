"""Threads official API v1.0 publisher.

- Supports USER_ID='me' (default) or numeric user ID.
- Main post: Boarding-pass image + text WITHOUT any URLs (avoids link throttling).
- 1st Reply: Same-date Bio + Aviasales + Agoda + Trip.com + Klook links.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

THREADS_API_BASE = "https://graph.threads.net/v1.0"


def _poll_container(container_id: str, access_token: str, timeout_s: int = 45) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(
            f"{THREADS_API_BASE}/{container_id}",
            params={"fields": "status,error_message", "access_token": access_token},
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            status = str(data.get("status", "")).upper()
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Threads container {container_id} failed: {data}")
        time.sleep(3)


def _create_and_publish(
    user_id: str,
    access_token: str,
    payload: Dict[str, Any],
    *,
    poll_media: bool = True,
) -> str:
    data = {**payload, "access_token": access_token}
    create_resp = requests.post(f"{THREADS_API_BASE}/{user_id}/threads", data=data, timeout=30)
    create_json = create_resp.json() if create_resp.content else {}
    if create_resp.status_code != 200 or "id" not in create_json:
        raise RuntimeError(
            f"Threads create container failed (HTTP {create_resp.status_code}): {create_json}"
        )
    container_id = str(create_json["id"])

    if poll_media:
        _poll_container(container_id, access_token)
    else:
        time.sleep(2)

    pub_resp = requests.post(
        f"{THREADS_API_BASE}/{user_id}/threads_publish",
        data={"creation_id": container_id, "access_token": access_token},
        timeout=30,
    )
    pub_json = pub_resp.json() if pub_resp.content else {}
    if pub_resp.status_code != 200 or "id" not in pub_json:
        raise RuntimeError(
            f"Threads publish failed (HTTP {pub_resp.status_code}): {pub_json}"
        )
    return str(pub_json["id"])


def publish_threads(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    image_url: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not creds.threads_access_token:
        return {"status": "skipped", "reason": "missing_credentials"}

    user_id = creds.threads_user_id or "me"
    if dry_run:
        return {
            "status": "dry_run",
            "user_id": user_id,
            "main_has_url": ("http://" in copy.threads_main or "https://" in copy.threads_main),
            "reply_preview": copy.threads_reply[:140],
        }

    if not image_url:
        raise ValueError("Threads image publishing requires a public HTTPS image_url (from R2).")

    # Step 1: Main image post (strictly NO link in main text)
    main_post_id = _create_and_publish(
        user_id,
        creds.threads_access_token,
        {
            "media_type": "IMAGE",
            "image_url": image_url,
            "text": copy.threads_main,
        },
        poll_media=True,
    )
    logger.info("[%s] Threads main post published: id=%s", creds.market.upper(), main_post_id)

    # Step 2: First reply with affiliate + bio links (enforce Threads 500-char hard limit)
    time.sleep(3)
    reply_text = copy.threads_reply
    if len(reply_text) > 495:
        lines = reply_text.splitlines()
        kept: list[str] = []
        for line in lines:
            candidate = "\n".join(kept + [line])
            if len(candidate) <= 495:
                kept.append(line)
        reply_text = "\n".join(kept)[:495]

    reply_id = None
    reply_error = None
    try:
        reply_id = _create_and_publish(
            user_id,
            creds.threads_access_token,
            {
                "media_type": "TEXT",
                "text": reply_text,
                "reply_to_id": main_post_id,
            },
            poll_media=False,
        )
        logger.info("[%s] Threads 1st reply (links) published: id=%s", creds.market.upper(), reply_id)
    except Exception as exc:
        reply_error = str(exc)
        logger.warning(
            "[%s] Threads main post succeeded (%s), but 1st reply failed: %s",
            creds.market.upper(),
            main_post_id,
            exc,
        )

    return {
        "status": "published",
        "post_id": main_post_id,
        "reply_id": reply_id,
        "reply_error": reply_error,
    }
