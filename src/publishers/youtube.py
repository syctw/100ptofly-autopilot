"""YouTube Shorts official Data API v3 public uploader (OAuth2 refresh token)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_COMMENT_URL = "https://www.googleapis.com/youtube/v3/commentThreads"


def _post_first_comment(access_token: str, video_id: str, comment_text: str) -> Optional[str]:
    """Post an affiliate link 1st comment on the uploaded YouTube Short (requires youtube.force-ssl scope)."""
    if not comment_text.strip():
        return None
    resp = requests.post(
        YT_COMMENT_URL,
        params={"part": "snippet"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {
                    "snippet": {
                        "textOriginal": comment_text,
                    }
                },
            }
        },
        timeout=25,
    )
    if resp.status_code in (200, 201):
        cid = str(resp.json().get("id", ""))
        logger.info("Posted YouTube Shorts 1st affiliate comment: comment_id=%s", cid)
        return cid
    logger.warning(
        "YouTube 1st comment skipped (HTTP %s — grant 'youtube.force-ssl' scope to enable): %s",
        resp.status_code,
        resp.text[:220],
    )
    return None


def _exchange_refresh_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    data = resp.json() if resp.content else {}
    if resp.status_code != 200 or "access_token" not in data:
        raise RuntimeError(f"YouTube OAuth refresh failed (HTTP {resp.status_code}): {data}")
    return str(data["access_token"])


def publish_youtube_shorts(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    video_path: Optional[Path],
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not (creds.youtube_client_id and creds.youtube_client_secret and creds.youtube_refresh_token):
        return {"status": "skipped", "reason": "missing_credentials"}

    if dry_run:
        return {
            "status": "dry_run",
            "title": copy.youtube_title,
            "privacy": "public",
            "has_video": bool(video_path and Path(video_path).exists()),
        }

    if not video_path or not Path(video_path).exists():
        return {"status": "skipped", "reason": "video_not_available"}

    access_token = _exchange_refresh_token(
        creds.youtube_client_id, creds.youtube_client_secret, creds.youtube_refresh_token
    )

    video_bytes = Path(video_path).read_bytes()
    metadata = {
        "snippet": {
            "title": copy.youtube_title,
            "description": copy.youtube_description,
            "tags": copy.youtube_tags,
            "categoryId": "19",  # Travel & Events
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    init_resp = requests.post(
        YT_UPLOAD_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(len(video_bytes)),
            "X-Upload-Content-Type": "video/mp4",
        },
        data=json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
        timeout=30,
    )
    if init_resp.status_code not in (200, 201) or "Location" not in init_resp.headers:
        raise RuntimeError(
            f"YouTube resumable init failed (HTTP {init_resp.status_code}): {init_resp.text[:400]}"
        )

    upload_url = init_resp.headers["Location"]
    put_resp = requests.put(
        upload_url,
        headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(len(video_bytes)),
        },
        data=video_bytes,
        timeout=180,
    )
    put_json = put_resp.json() if put_resp.content else {}
    if put_resp.status_code not in (200, 201) or "id" not in put_json:
        raise RuntimeError(
            f"YouTube video upload failed (HTTP {put_resp.status_code}): {put_json}"
        )

    video_id = str(put_json["id"])
    shorts_url = f"https://youtube.com/shorts/{video_id}"
    logger.info("[%s] YouTube Shorts published (public): %s", creds.market.upper(), shorts_url)

    comment_id = _post_first_comment(access_token, video_id, getattr(copy, "youtube_comment", ""))
    return {
        "status": "published",
        "video_id": video_id,
        "url": shorts_url,
        "privacy": "public",
        "comment_id": comment_id,
    }
