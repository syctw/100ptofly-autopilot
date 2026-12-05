"""X (Twitter) official API v2 publisher with pure-Python OAuth 1.0a signer.

Defaults to budget no-link text-only mode ($0.015/post pay-as-you-go efficient,
zero media upload cost, no algorithmic external-link reach penalty).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import time
from typing import Any, Dict
from urllib.parse import quote

import requests

from ..config import MarketPlatformCredentials
from ..copywriter import PlatformCopyBundle

logger = logging.getLogger(__name__)

X_TWEETS_URL = "https://api.x.com/2/tweets"


def _pct_encode(val: str) -> str:
    return quote(str(val), safe="~-._")


def build_oauth1_header(
    *,
    method: str,
    url: str,
    consumer_key: str,
    consumer_secret: str,
    access_token: str,
    access_token_secret: str,
) -> str:
    """Build an RFC 5849 OAuth 1.0a HMAC-SHA1 Authorization header."""
    oauth_params = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": access_token,
        "oauth_version": "1.0",
    }

    param_str = "&".join(
        f"{_pct_encode(k)}={_pct_encode(oauth_params[k])}"
        for k in sorted(oauth_params.keys())
    )
    base_str = "&".join(
        [method.upper(), _pct_encode(url), _pct_encode(param_str)]
    )
    signing_key = f"{_pct_encode(consumer_secret)}&{_pct_encode(access_token_secret)}"
    digest = hmac.new(
        signing_key.encode("utf-8"), base_str.encode("utf-8"), hashlib.sha1
    ).digest()
    oauth_params["oauth_signature"] = base64.b64encode(digest).decode("ascii")

    header_parts = [
        f'{_pct_encode(k)}="{_pct_encode(v)}"' for k, v in sorted(oauth_params.items())
    ]
    return "OAuth " + ", ".join(header_parts)


def publish_x(
    creds: MarketPlatformCredentials,
    copy: PlatformCopyBundle,
    *,
    dry_run: bool = False,
) -> Dict[str, Any]:
    if not all(
        [
            creds.x_api_key,
            creds.x_api_secret,
            creds.x_access_token,
            creds.x_access_token_secret,
        ]
    ):
        return {"status": "skipped", "reason": "missing_credentials"}

    text = copy.x_text_with_link if creds.x_include_link else copy.x_text
    mode = "with_link" if creds.x_include_link else "budget_no_link_0.015"

    if dry_run:
        return {
            "status": "dry_run",
            "mode": mode,
            "has_url": ("http://" in text or "https://" in text),
            "text_length": len(text),
        }

    auth_header = build_oauth1_header(
        method="POST",
        url=X_TWEETS_URL,
        consumer_key=creds.x_api_key,
        consumer_secret=creds.x_api_secret,
        access_token=creds.x_access_token,
        access_token_secret=creds.x_access_token_secret,
    )
    resp = requests.post(
        X_TWEETS_URL,
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
        },
        json={"text": text},
        timeout=25,
    )
    data = resp.json() if resp.content else {}
    if resp.status_code not in (200, 201) or "data" not in data:
        raise RuntimeError(f"X API v2 post failed (HTTP {resp.status_code}): {data}")

    tweet_id = str(data["data"]["id"])
    logger.info("[%s] X post published (%s): id=%s", creds.market.upper(), mode, tweet_id)
    return {
        "status": "published",
        "mode": mode,
        "tweet_id": tweet_id,
        "url": f"https://x.com/i/web/status/{tweet_id}",
    }
