"""Automatic Meta (Threads / IG) 60-day token refresher & YouTube OAuth health checker.

Runs twice monthly via `.github/workflows/refresh_tokens.yml`:
- Refreshes Threads long-lived tokens (`th_refresh_token`)
- Refreshes Instagram Login (`IG*`) long-lived tokens (`ig_refresh_token`)
- Health-checks Facebook-linked (`EAA*`) IG tokens & YouTube OAuth refresh tokens
- Automatically writes newly refreshed tokens back into GitHub Repository Secrets
  when `GH_SECRETS_PAT` (Fine-grained PAT with Actions Secrets: Read & Write) is configured.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import sys
from typing import Any, Dict, Optional

import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("100ptofly.token_refresher")


def _encrypt_github_secret(public_key_b64: str, secret_value: str) -> str:
    from nacl import encoding, public

    pk = public.PublicKey(public_key_b64.encode("utf-8"), encoding.Base64Encoder())
    sealed = public.SealedBox(pk)
    encrypted = sealed.encrypt(secret_value.encode("utf-8"))
    return base64.b64encode(encrypted).decode("utf-8")


def update_github_secret(repo: str, pat: str, secret_name: str, secret_value: str) -> bool:
    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    key_resp = requests.get(
        f"https://api.github.com/repos/{repo}/actions/secrets/public-key",
        headers=headers,
        timeout=20,
    )
    if key_resp.status_code != 200:
        logger.error("Failed to fetch GitHub public key for %s (HTTP %s)", repo, key_resp.status_code)
        return False
    key_data = key_resp.json()
    encrypted_value = _encrypt_github_secret(key_data["key"], secret_value)

    put_resp = requests.put(
        f"https://api.github.com/repos/{repo}/actions/secrets/{secret_name}",
        headers=headers,
        json={
            "encrypted_value": encrypted_value,
            "key_id": key_data["key_id"],
        },
        timeout=20,
    )
    if put_resp.status_code in (201, 204):
        logger.info("Successfully updated GitHub Secret: %s", secret_name)
        return True
    logger.error("Failed to update GitHub Secret %s (HTTP %s)", secret_name, put_resp.status_code)
    return False


def _refresh_threads_token(secret_name: str, token: str, repo: str, pat: str) -> Dict[str, Any]:
    if not token:
        return {"status": "skipped", "reason": "not_configured"}
    resp = requests.get(
        "https://graph.threads.net/refresh_access_token",
        params={"grant_type": "th_refresh_token", "access_token": token},
        timeout=20,
    )
    data = resp.json() if resp.content else {}
    if resp.status_code != 200 or "access_token" not in data:
        # Tokens younger than 24h cannot be refreshed yet; log cleanly without exposing token
        err_msg = str(data.get("error", {}).get("message", resp.text[:200]))
        logger.warning("%s refresh returned HTTP %s: %s", secret_name, resp.status_code, err_msg)
        return {"status": "warning", "http": resp.status_code, "message": err_msg}

    new_token = str(data["access_token"])
    expires_days = round(int(data.get("expires_in", 0)) / 86400, 1)
    saved = False
    if pat and repo:
        saved = update_github_secret(repo, pat, secret_name, new_token)
    else:
        logger.warning("%s refreshed (+%.1f days), but GH_SECRETS_PAT not set to auto-save.", secret_name, expires_days)
    return {"status": "refreshed", "expires_in_days": expires_days, "secret_updated": saved}


def _refresh_or_check_ig_token(secret_name: str, token: str, repo: str, pat: str) -> Dict[str, Any]:
    if not token:
        return {"status": "skipped", "reason": "not_configured"}
    if token.startswith("IG"):
        resp = requests.get(
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=20,
        )
        data = resp.json() if resp.content else {}
        if resp.status_code != 200 or "access_token" not in data:
            err_msg = str(data.get("error", {}).get("message", resp.text[:200]))
            logger.warning("%s (IG) refresh HTTP %s: %s", secret_name, resp.status_code, err_msg)
            return {"status": "warning", "http": resp.status_code, "message": err_msg}
        new_token = str(data["access_token"])
        expires_days = round(int(data.get("expires_in", 0)) / 86400, 1)
        saved = update_github_secret(repo, pat, secret_name, new_token) if (pat and repo) else False
        return {"status": "refreshed", "mode": "IG_LOGIN", "expires_in_days": expires_days, "secret_updated": saved}

    # EAA* Facebook-linked token: verify token validity
    resp = requests.get(
        "https://graph.facebook.com/v22.0/me",
        params={"fields": "id,name", "access_token": token},
        timeout=20,
    )
    if resp.status_code == 200:
        logger.info("%s (EAA_FB_LOGIN) verified healthy.", secret_name)
        return {"status": "healthy", "mode": "EAA_FB_LOGIN"}
    err_msg = resp.text[:200]
    logger.error("%s (EAA_FB_LOGIN) health check failed (HTTP %s): %s", secret_name, resp.status_code, err_msg)
    return {"status": "error", "mode": "EAA_FB_LOGIN", "http": resp.status_code}


def _check_youtube_refresh(prefix: str) -> Dict[str, Any]:
    cid = os.getenv(f"{prefix}_YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv(f"{prefix}_YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.getenv(f"{prefix}_YOUTUBE_REFRESH_TOKEN", "").strip()
    if not (cid and csec and rtok):
        return {"status": "skipped", "reason": "not_configured"}

    resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": cid,
            "client_secret": csec,
            "refresh_token": rtok,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    if resp.status_code == 200 and "access_token" in resp.json():
        logger.info("%s_YOUTUBE_REFRESH_TOKEN verified healthy.", prefix)
        return {"status": "healthy"}
    logger.error("%s_YOUTUBE_REFRESH_TOKEN exchange failed (HTTP %s)!", prefix, resp.status_code)
    return {"status": "error", "http": resp.status_code}


def _check_fb_page_token(prefix: str) -> Dict[str, Any]:
    page_id = os.getenv(f"{prefix}_FB_PAGE_ID", "").strip()
    token = os.getenv(f"{prefix}_FB_PAGE_ACCESS_TOKEN", "").strip()
    if not (page_id and token):
        return {"status": "skipped", "reason": "not_configured"}
    resp = requests.get(
        f"https://graph.facebook.com/v22.0/{page_id}",
        params={"fields": "id,name", "access_token": token},
        timeout=20,
    )
    if resp.status_code == 200 and resp.json().get("id"):
        logger.info("%s_FB_PAGE_ACCESS_TOKEN verified healthy.", prefix)
        return {"status": "healthy"}
    logger.error("%s_FB_PAGE_ACCESS_TOKEN health check failed (HTTP %s).", prefix, resp.status_code)
    return {"status": "error", "http": resp.status_code}


def main() -> int:
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    pat = os.getenv("GH_SECRETS_PAT", "").strip()
    report: Dict[str, Any] = {}
    hard_error = False

    for prefix in ("KR", "TW"):
        th_name = f"{prefix}_THREADS_ACCESS_TOKEN"
        ig_name = f"{prefix}_IG_ACCESS_TOKEN"
        fb_name = f"{prefix}_FB_PAGE_ACCESS_TOKEN"
        yt_name = f"{prefix}_YOUTUBE_REFRESH_TOKEN"

        report[th_name] = _refresh_threads_token(th_name, os.getenv(th_name, "").strip(), repo, pat)
        report[ig_name] = _refresh_or_check_ig_token(ig_name, os.getenv(ig_name, "").strip(), repo, pat)
        report[fb_name] = _check_fb_page_token(prefix)
        report[yt_name] = _check_youtube_refresh(prefix)

    for v in report.values():
        if v.get("status") == "error":
            hard_error = True

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if hard_error else 0


if __name__ == "__main__":
    sys.exit(main())
