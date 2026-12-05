"""Pure-Python Cloudflare R2 uploader using AWS Signature Version 4 (zero boto3 dependency)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict
from urllib.parse import quote

import requests

from .config import SharedCredentials

logger = logging.getLogger(__name__)


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def build_sigv4_headers(
    *,
    method: str,
    account_id: str,
    bucket: str,
    object_key: str,
    payload: bytes,
    content_type: str,
    access_key_id: str,
    secret_access_key: str,
    region: str = "auto",
    service: str = "s3",
    now: datetime | None = None,
) -> tuple[str, Dict[str, str]]:
    """Build URL and AWS SigV4 signed headers for a Cloudflare R2 S3-compatible PUT."""
    dt = now or datetime.now(timezone.utc)
    amz_date = dt.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = dt.strftime("%Y%m%d")

    host = f"{account_id}.r2.cloudflarestorage.com"
    clean_key = object_key.lstrip("/")
    canonical_uri = f"/{quote(bucket, safe='')}/{quote(clean_key, safe='/')}"
    payload_hash = hashlib.sha256(payload).hexdigest()

    canonical_headers = (
        f"content-type:{content_type}\n"
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = "content-type;host;x-amz-content-sha256;x-amz-date"

    canonical_request = "\n".join(
        [
            method.upper(),
            canonical_uri,
            "",  # empty canonical query string
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )

    algorithm = "AWS4-HMAC-SHA256"
    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            algorithm,
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )

    k_date = _hmac_sha256(f"AWS4{secret_access_key}".encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        f"{algorithm} "
        f"Credential={access_key_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )

    url = f"https://{host}{canonical_uri}"
    headers = {
        "Host": host,
        "Content-Type": content_type,
        "X-Amz-Content-Sha256": payload_hash,
        "X-Amz-Date": amz_date,
        "Authorization": authorization,
        "Cache-Control": "public, max-age=31536000",
    }
    return url, headers


class R2Uploader:
    """Uploads generated cards/videos to Cloudflare R2 and returns public HTTPS URLs."""

    def __init__(self, creds: SharedCredentials) -> None:
        self.creds = creds

    @property
    def is_configured(self) -> bool:
        return all(
            [
                self.creds.r2_account_id,
                self.creds.r2_access_key_id,
                self.creds.r2_secret_access_key,
                self.creds.r2_bucket_name,
                self.creds.r2_public_base_url,
            ]
        )

    def upload_file(self, local_path: Path, object_key: str) -> str:
        if not self.is_configured:
            raise RuntimeError(
                "Cloudflare R2 credentials incomplete. Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, "
                "R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME, and R2_PUBLIC_BASE_URL."
            )

        payload = Path(local_path).read_bytes()
        content_type, _ = mimetypes.guess_type(str(local_path))
        if not content_type:
            suffix = Path(local_path).suffix.lower()
            content_type = {
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
                ".mp4": "video/mp4",
            }.get(suffix, "application/octet-stream")

        url, headers = build_sigv4_headers(
            method="PUT",
            account_id=self.creds.r2_account_id,
            bucket=self.creds.r2_bucket_name,
            object_key=object_key,
            payload=payload,
            content_type=content_type,
            access_key_id=self.creds.r2_access_key_id,
            secret_access_key=self.creds.r2_secret_access_key,
        )

        resp = requests.put(url, headers=headers, data=payload, timeout=60)
        if resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"R2 upload failed (HTTP {resp.status_code}): {resp.text[:400]}")

        clean_key = object_key.lstrip("/")
        public_url = f"{self.creds.r2_public_base_url}/{quote(clean_key, safe='/')}"
        logger.info("Uploaded to Cloudflare R2 -> %s", public_url)
        return public_url
