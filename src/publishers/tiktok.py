"""TikTok Content Posting API v2 publisher (defaults to 'inbox' draft mode)."""

from __future__ import annotations

import logging
import math
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

TIKTOK_INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
TIKTOK_DIRECT_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
TIKTOK_STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
CHUNK_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def _poll_tiktok_status(access_token: str, publish_id: str, timeout_s: int = 60) -> str:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
    }
    deadline = time.time() + timeout_s
    last_status = "PROCESSING_UPLOAD"
    while time.time() < deadline:
        resp = requests.post(
            TIKTOK_STATUS_URL,
            headers=headers,
            json={"publish_id": publish_id},
            timeout=20,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", {})
            last_status = str(data.get("status", last_status))
            if last_status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
                return last_status
            if last_status == "FAILED":
                raise RuntimeError(f"TikTok publish failed: {data}")
        time.sleep(4)
    return last_status


def publish_tiktok(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    video_path: Optional[Path],
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not creds.tiktok_access_token:
        return {"status": "skipped", "reason": "missing_credentials"}

    mode = creds.tiktok_mode if creds.tiktok_mode in ("inbox", "direct") else "inbox"
    if dry_run:
        return {
            "status": "dry_run",
            "mode": mode,
            "has_video": bool(video_path and Path(video_path).exists()),
        }

    if not video_path or not Path(video_path).exists():
        return {"status": "skipped", "reason": "video_not_available"}

    video_bytes = Path(video_path).read_bytes()
    video_size = len(video_bytes)
    chunk_size = min(video_size, CHUNK_SIZE_BYTES)
    total_chunks = max(1, math.ceil(video_size / chunk_size))

    headers = {
        "Authorization": f"Bearer {creds.tiktok_access_token}",
        "Content-Type": "application/json; charset=UTF-8",
    }

    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": video_size,
        "chunk_size": chunk_size,
        "total_chunk_count": total_chunks,
    }

    if mode == "direct":
        init_url = TIKTOK_DIRECT_INIT_URL
        body: Dict[str, Any] = {
            "post_info": {
                "title": copy.tiktok_caption[:2200],
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": source_info,
        }
    else:
        # Default 'inbox' draft mode — works immediately without TikTok direct-post audit
        init_url = TIKTOK_INBOX_INIT_URL
        body = {"source_info": source_info}

    init_resp = requests.post(init_url, headers=headers, json=body, timeout=30)
    init_json = init_resp.json() if init_resp.content else {}
    err_code = init_json.get("error", {}).get("code", "")
    if init_resp.status_code != 200 or (err_code and err_code != "ok"):
        raise RuntimeError(f"TikTok {mode} init failed (HTTP {init_resp.status_code}): {init_json}")

    data = init_json.get("data", {})
    publish_id = str(data.get("publish_id", ""))
    upload_url = str(data.get("upload_url", ""))
    if not publish_id or not upload_url:
        raise RuntimeError(f"TikTok init missing publish_id/upload_url: {init_json}")

    # Upload chunks via PUT
    for idx in range(total_chunks):
        start = idx * chunk_size
        end = min(start + chunk_size, video_size) - 1
        chunk = video_bytes[start : end + 1]
        put_resp = requests.put(
            upload_url,
            headers={
                "Content-Range": f"bytes {start}-{end}/{video_size}",
                "Content-Type": "video/mp4",
            },
            data=chunk,
            timeout=120,
        )
        if put_resp.status_code not in (200, 201, 206):
            raise RuntimeError(
                f"TikTok chunk {idx + 1}/{total_chunks} upload failed (HTTP {put_resp.status_code}): {put_resp.text[:300]}"
            )

    final_status = _poll_tiktok_status(creds.tiktok_access_token, publish_id)
    logger.info(
        "[%s] TikTok (%s mode) uploaded: publish_id=%s status=%s",
        creds.market.upper(),
        mode,
        publish_id,
        final_status,
    )
    return {
        "status": "published",
        "mode": mode,
        "publish_id": publish_id,
        "tiktok_status": final_status,
    }
