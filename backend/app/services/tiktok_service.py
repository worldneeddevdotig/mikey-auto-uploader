"""Official TikTok API v2 integration for monitoring and Content Posting."""

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx
from app.config import get_settings
from app.models import SocialAccount
from app.security import decrypt_token, encrypt_token


TIKTOK_API_BASE = "https://open.tiktokapis.com/v2"


async def refresh_tiktok_token(account: SocialAccount) -> Optional[str]:
    """Refresh TikTok OAuth2 access token."""
    settings = get_settings()
    refresh_token = decrypt_token(account.refresh_token_encrypted)
    if not refresh_token or not settings.tiktok_client_key or not settings.tiktok_client_secret:
        return None

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{TIKTOK_API_BASE}/oauth/token/",
            data={
                "client_key": settings.tiktok_client_key,
                "client_secret": settings.tiktok_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if resp.status_code != 200:
            account.connection_status = "expired"
            account.last_error = f"TikTok token refresh failed: {resp.text}"
            return None

        data = resp.json()
        new_token = data.get("access_token")
        if not new_token:
            account.connection_status = "expired"
            account.last_error = f"TikTok token refresh returned no access_token: {data}"
            return None

        expires_in = int(data.get("expires_in", 86400))
        account.access_token_encrypted = encrypt_token(new_token)
        if data.get("refresh_token"):
            account.refresh_token_encrypted = encrypt_token(data["refresh_token"])
        account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        account.connection_status = "connected"
        account.last_error = None
        return new_token


async def _get_valid_token(account: SocialAccount) -> str:
    token = decrypt_token(account.access_token_encrypted)
    if not token:
        raise RuntimeError(f"TikTok account '{account.account_name}' is not connected")
    if account.token_expires_at and account.token_expires_at <= datetime.now(timezone.utc) + timedelta(minutes=2):
        refreshed = await refresh_tiktok_token(account)
        if refreshed:
            return refreshed
    return token


async def fetch_recent_tiktok_videos(account: SocialAccount, max_count: int = 15) -> List[Dict[str, Any]]:
    """Fetch newly published videos from an authorized TikTok account."""
    token = await _get_valid_token(account)
    fields = "id,title,video_description,duration,cover_image_url,share_url,create_time,height,width"

    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            f"{TIKTOK_API_BASE}/video/list/",
            params={"fields": fields},
            json={"max_count": max_count},
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TikTok video.list API error ({resp.status_code}): {resp.text}")

        payload = resp.json()
        err = payload.get("error", {})
        if err.get("code") and err.get("code") != "ok":
            raise RuntimeError(f"TikTok API error: {err.get('message', payload)}")

        videos = []
        for item in payload.get("data", {}).get("videos", []):
            create_ts = item.get("create_time")
            published_at = (
                datetime.fromtimestamp(int(create_ts), tz=timezone.utc).isoformat()
                if create_ts
                else None
            )
            videos.append(
                {
                    "external_video_id": str(item["id"]),
                    "title": item.get("title") or item.get("video_description") or f"TikTok Video {item['id']}",
                    "description": item.get("video_description") or "",
                    "thumbnail_url": item.get("cover_image_url"),
                    "source_url": item.get("share_url"),
                    "duration_seconds": float(item.get("duration") or 0),
                    "width": item.get("width"),
                    "height": item.get("height"),
                    "published_at": published_at,
                    "is_short": True,
                }
            )
        return videos


async def publish_video_to_tiktok(
    account: SocialAccount,
    video_path: Path,
    caption: str,
) -> Dict[str, Any]:
    """Publish a high-quality video via TikTok Content Posting API (FILE_UPLOAD) and verify completion."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file missing: {video_path}")

    token = await _get_valid_token(account)
    file_size = video_path.stat().st_size
    chunk_size = file_size  # Single-chunk upload for files <= 64MB; chunked if larger
    if file_size > 64 * 1024 * 1024:
        chunk_size = 16 * 1024 * 1024
    total_chunks = (file_size + chunk_size - 1) // chunk_size

    async with httpx.AsyncClient(timeout=60.0) as client:
        init_resp = await client.post(
            f"{TIKTOK_API_BASE}/post/publish/video/init/",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={
                "post_info": {
                    "title": caption[:2200],
                    "privacy_level": "PUBLIC_TO_EVERYONE",
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": file_size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": total_chunks,
                },
            },
        )
        if init_resp.status_code != 200:
            raise RuntimeError(f"TikTok publish init failed ({init_resp.status_code}): {init_resp.text}")

        init_data = init_resp.json()
        err = init_data.get("error", {})
        if err.get("code") and err.get("code") != "ok":
            raise RuntimeError(f"TikTok publish init error: {err}")

        publish_id = init_data["data"]["publish_id"]
        upload_url = init_data["data"]["upload_url"]

        # Upload binary chunks
        with video_path.open("rb") as f:
            offset = 0
            while offset < file_size:
                chunk = f.read(chunk_size)
                end_byte = offset + len(chunk) - 1
                up_resp = await client.put(
                    upload_url,
                    content=chunk,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end_byte}/{file_size}",
                    },
                )
                if up_resp.status_code not in (200, 201, 206):
                    raise RuntimeError(f"TikTok chunk upload failed ({up_resp.status_code}): {up_resp.text}")
                offset += len(chunk)

        # Poll publish status until TikTok confirms PUBLISH_COMPLETE
        for _ in range(24):
            await asyncio.sleep(5)
            status_resp = await client.post(
                f"{TIKTOK_API_BASE}/post/publish/status/fetch/",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json={"publish_id": publish_id},
            )
            if status_resp.status_code != 200:
                continue
            status_data = status_resp.json().get("data", {})
            state = status_data.get("status")
            if state == "PUBLISH_COMPLETE":
                return {
                    "platform_post_id": str(status_data.get("publicaly_available_post_id", [publish_id])[0] if isinstance(status_data.get("publicaly_available_post_id"), list) and status_data.get("publicaly_available_post_id") else publish_id),
                    "status": "published",
                }
            if state in ("FAILED", "CANCELLED"):
                raise RuntimeError(f"TikTok publish failed: {status_data.get('fail_reason', state)}")

        raise RuntimeError("TikTok publish timed out waiting for PUBLISH_COMPLETE confirmation")
