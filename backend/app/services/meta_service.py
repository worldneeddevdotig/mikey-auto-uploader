"""Official Meta Graph API v21.0 integration for Instagram Reels & Facebook Pages."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict
import httpx
from app.config import get_settings
from app.models import SocialAccount
from app.security import decrypt_token


def _graph_base() -> str:
    settings = get_settings()
    return f"https://graph.facebook.com/{settings.meta_graph_version}"


def _require_token_and_id(account: SocialAccount) -> tuple[str, str]:
    token = decrypt_token(account.access_token_encrypted)
    if not token:
        raise RuntimeError(f"Meta account '{account.account_name}' is not connected")
    if account.token_expires_at and account.token_expires_at <= datetime.now(timezone.utc):
        account.connection_status = "expired"
        raise RuntimeError(f"Meta token expired for '{account.account_name}'. Please reconnect in Accounts.")
    if not account.external_account_id:
        raise RuntimeError(f"Missing external_account_id (IG User ID / Page ID) for '{account.account_name}'")
    return token, account.external_account_id


async def publish_reel_to_instagram(
    account: SocialAccount,
    public_video_url: str,
    caption: str,
) -> Dict[str, Any]:
    """Publish a Reel to Instagram using the official Graph API container workflow."""
    token, ig_user_id = _require_token_and_id(account)
    base = _graph_base()

    async with httpx.AsyncClient(timeout=60.0) as client:
        create_resp = await client.post(
            f"{base}/{ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": public_video_url,
                "caption": caption[:2200],
                "share_to_feed": "true",
                "access_token": token,
            },
        )
        if create_resp.status_code != 200:
            raise RuntimeError(f"Instagram container creation failed: {create_resp.text}")

        creation_id = create_resp.json().get("id")
        if not creation_id:
            raise RuntimeError(f"Instagram returned no container ID: {create_resp.text}")

        # Poll container status until FINISHED
        for _ in range(30):
            await asyncio.sleep(5)
            status_resp = await client.get(
                f"{base}/{creation_id}",
                params={"fields": "status_code,status", "access_token": token},
            )
            if status_resp.status_code != 200:
                continue
            st = status_resp.json()
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram media processing failed: {st}")
        else:
            raise RuntimeError("Instagram container processing timed out before FINISHED")

        pub_resp = await client.post(
            f"{base}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": token},
        )
        if pub_resp.status_code != 200:
            raise RuntimeError(f"Instagram media_publish failed: {pub_resp.text}")

        media_id = pub_resp.json().get("id")
        return {
            "platform_post_id": str(media_id),
            "platform_post_url": f"https://www.instagram.com/reel/{media_id}/",
            "status": "published",
        }


async def publish_video_to_facebook_page(
    account: SocialAccount,
    video_path: Path,
    caption: str,
) -> Dict[str, Any]:
    """Publish a Reel/Video to a Facebook Page via official Graph API."""
    if not video_path.exists():
        raise FileNotFoundError(f"Video file missing: {video_path}")

    token, page_id = _require_token_and_id(account)
    base = _graph_base()

    async with httpx.AsyncClient(timeout=120.0) as client:
        with video_path.open("rb") as f:
            resp = await client.post(
                f"https://graph-video.facebook.com/{get_settings().meta_graph_version}/{page_id}/videos",
                data={
                    "description": caption,
                    "access_token": token,
                },
                files={"source": (video_path.name, f, "video/mp4")},
            )
        if resp.status_code != 200:
            raise RuntimeError(f"Facebook Page video upload failed ({resp.status_code}): {resp.text}")

        payload = resp.json()
        video_id = payload.get("id")
        if not video_id:
            raise RuntimeError(f"Facebook Page upload returned no video ID: {payload}")

        return {
            "platform_post_id": str(video_id),
            "platform_post_url": f"https://www.facebook.com/{page_id}/videos/{video_id}",
            "status": "published",
        }
