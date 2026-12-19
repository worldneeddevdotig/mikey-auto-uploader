"""Official YouTube Data API v3 integration for Shorts-only detection."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import httpx
from app.config import get_settings
from app.models import SocialAccount
from app.security import decrypt_token, encrypt_token


ISO_DURATION_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def parse_iso8601_duration(duration_str: str) -> float:
    """Convert YouTube ISO-8601 duration (e.g., PT58S, PT1M5S) into seconds."""
    if not duration_str:
        return 0.0
    match = ISO_DURATION_RE.match(duration_str.strip())
    if not match:
        return 0.0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return float(hours * 3600 + minutes * 60 + seconds)


def is_youtube_short(video_item: Dict[str, Any]) -> bool:
    """Strictly determine whether a YouTube video is a Short.

    Rules:
    - Duration must be > 0 and <= 60 seconds.
    - Long-form videos (> 60s) are ALWAYS rejected.
    """
    content_details = video_item.get("contentDetails", {})
    duration_sec = parse_iso8601_duration(content_details.get("duration", ""))
    if duration_sec <= 0 or duration_sec > 60:
        return False

    snippet = video_item.get("snippet", {})
    # Exclude live streams / upcoming broadcasts
    if snippet.get("liveBroadcastContent") in ("live", "upcoming"):
        return False

    return True


async def refresh_google_token(account: SocialAccount) -> Optional[str]:
    """Refresh Google OAuth2 access token using the stored refresh token."""
    settings = get_settings()
    refresh_token = decrypt_token(account.refresh_token_encrypted)
    if not refresh_token or not settings.google_client_id or not settings.google_client_secret:
        return None

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            account.connection_status = "expired"
            account.last_error = f"Google token refresh failed: {resp.text}"
            return None
        payload = resp.json()
        new_token = payload["access_token"]
        expires_in = int(payload.get("expires_in", 3600))
        account.access_token_encrypted = encrypt_token(new_token)
        account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        account.connection_status = "connected"
        account.last_error = None
        return new_token


async def fetch_recent_youtube_shorts(
    channel_id: str,
    account: Optional[SocialAccount] = None,
    max_results: int = 15,
) -> List[Dict[str, Any]]:
    """Fetch recent videos from a YouTube channel and return Shorts only."""
    settings = get_settings()
    headers: Dict[str, str] = {}
    params: Dict[str, Any] = {"part": "contentDetails", "id": channel_id}

    access_token = decrypt_token(account.access_token_encrypted) if account else None
    if access_token:
        if account and account.token_expires_at and account.token_expires_at <= datetime.now(timezone.utc) + timedelta(minutes=2):
            refreshed = await refresh_google_token(account)
            if refreshed:
                access_token = refreshed
        headers["Authorization"] = f"Bearer {access_token}"
    elif settings.youtube_api_key:
        params["key"] = settings.youtube_api_key
    else:
        raise RuntimeError("YouTube API credentials not configured (connect OAuth or set YOUTUBE_API_KEY)")

    async with httpx.AsyncClient(timeout=20.0) as client:
        ch_resp = await client.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params=params,
            headers=headers,
        )
        if ch_resp.status_code != 200:
            raise RuntimeError(f"YouTube channels API error ({ch_resp.status_code}): {ch_resp.text}")
        items = ch_resp.json().get("items", [])
        if not items:
            return []

        uploads_playlist_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        pl_params: Dict[str, Any] = {
            "part": "snippet,contentDetails",
            "playlistId": uploads_playlist_id,
            "maxResults": max_results,
        }
        if "key" in params:
            pl_params["key"] = params["key"]

        pl_resp = await client.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params=pl_params,
            headers=headers,
        )
        if pl_resp.status_code != 200:
            raise RuntimeError(f"YouTube playlistItems API error ({pl_resp.status_code}): {pl_resp.text}")

        video_ids = [
            it["contentDetails"]["videoId"]
            for it in pl_resp.json().get("items", [])
            if it.get("contentDetails", {}).get("videoId")
        ]
        if not video_ids:
            return []

        vid_params: Dict[str, Any] = {
            "part": "snippet,contentDetails,status",
            "id": ",".join(video_ids),
        }
        if "key" in params:
            vid_params["key"] = params["key"]

        vid_resp = await client.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params=vid_params,
            headers=headers,
        )
        if vid_resp.status_code != 200:
            raise RuntimeError(f"YouTube videos API error ({vid_resp.status_code}): {vid_resp.text}")

        shorts: List[Dict[str, Any]] = []
        for item in vid_resp.json().get("items", []):
            if not is_youtube_short(item):
                continue
            snippet = item.get("snippet", {})
            thumbs = snippet.get("thumbnails", {})
            thumb_url = (
                thumbs.get("maxres", {}).get("url")
                or thumbs.get("high", {}).get("url")
                or thumbs.get("medium", {}).get("url")
                or thumbs.get("default", {}).get("url")
            )
            vid_id = item["id"]
            shorts.append(
                {
                    "external_video_id": vid_id,
                    "title": snippet.get("title", "Untitled Short"),
                    "description": snippet.get("description", ""),
                    "thumbnail_url": thumb_url,
                    "source_url": f"https://www.youtube.com/shorts/{vid_id}",
                    "duration_seconds": parse_iso8601_duration(item["contentDetails"].get("duration", "")),
                    "published_at": snippet.get("publishedAt"),
                    "is_short": True,
                }
            )
        return shorts
