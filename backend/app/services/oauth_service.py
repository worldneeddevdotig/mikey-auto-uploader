"""Official OAuth2 authorization URL builders and token exchange handlers."""

from datetime import datetime, timedelta, timezone
from typing import Dict, Tuple
from urllib.parse import urlencode
import httpx
from app.config import get_settings
from app.models import SocialAccount
from app.security import encrypt_token


def build_oauth_url(platform: str, account_id: str) -> Tuple[bool, str, str]:
    """Return (configured, auth_url, setup_message) for the requested platform."""
    settings = get_settings()
    redirect_uri = f"{settings.backend_public_url.rstrip('/')}/api/accounts/oauth/{platform}/callback"
    state = account_id

    if platform == "youtube":
        if not settings.google_client_id or not settings.google_client_secret:
            return (
                False,
                "",
                "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend environment variables to enable YouTube OAuth.",
            )
        params = urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/youtube.readonly",
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
        return True, f"https://accounts.google.com/o/oauth2/v2/auth?{params}", ""

    if platform == "tiktok":
        if not settings.tiktok_client_key or not settings.tiktok_client_secret:
            return (
                False,
                "",
                "Set TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET in backend environment variables to enable TikTok OAuth.",
            )
        params = urlencode(
            {
                "client_key": settings.tiktok_client_key,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "user.info.basic,video.list,video.publish,video.upload",
                "state": state,
            }
        )
        return True, f"https://www.tiktok.com/v2/auth/authorize/?{params}", ""

    if platform in ("instagram", "facebook"):
        if not settings.meta_app_id or not settings.meta_app_secret:
            return (
                False,
                "",
                "Set META_APP_ID and META_APP_SECRET in backend environment variables to enable Meta OAuth.",
            )
        scopes = (
            "instagram_basic,instagram_content_publish,pages_show_list,pages_read_engagement"
            if platform == "instagram"
            else "pages_show_list,pages_read_engagement,pages_manage_posts,publish_video"
        )
        params = urlencode(
            {
                "client_id": settings.meta_app_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": scopes,
                "state": state,
            }
        )
        return True, f"https://www.facebook.com/{settings.meta_graph_version}/dialog/oauth?{params}", ""

    raise ValueError(f"Unsupported OAuth platform: {platform}")


async def exchange_oauth_code(platform: str, code: str, account: SocialAccount) -> Dict[str, str]:
    """Exchange OAuth authorization code for tokens and persist encrypted credentials."""
    settings = get_settings()
    redirect_uri = f"{settings.backend_public_url.rstrip('/')}/api/accounts/oauth/{platform}/callback"

    async with httpx.AsyncClient(timeout=25.0) as client:
        if platform == "youtube":
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Google OAuth exchange failed: {resp.text}")
            data = resp.json()
            account.access_token_encrypted = encrypt_token(data["access_token"])
            if data.get("refresh_token"):
                account.refresh_token_encrypted = encrypt_token(data["refresh_token"])
            account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 3600)))
            account.connection_status = "connected"
            account.last_error = None
            return {"status": "connected"}

        if platform == "tiktok":
            resp = await client.post(
                "https://open.tiktokapis.com/v2/oauth/token/",
                data={
                    "client_key": settings.tiktok_client_key,
                    "client_secret": settings.tiktok_client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"TikTok OAuth exchange failed: {resp.text}")
            data = resp.json()
            account.access_token_encrypted = encrypt_token(data["access_token"])
            if data.get("refresh_token"):
                account.refresh_token_encrypted = encrypt_token(data["refresh_token"])
            account.external_account_id = data.get("open_id") or account.external_account_id
            account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 86400)))
            account.connection_status = "connected"
            account.last_error = None
            return {"status": "connected"}

        if platform in ("instagram", "facebook"):
            resp = await client.get(
                f"https://graph.facebook.com/{settings.meta_graph_version}/oauth/access_token",
                params={
                    "client_id": settings.meta_app_id,
                    "client_secret": settings.meta_app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Meta OAuth exchange failed: {resp.text}")
            data = resp.json()
            short_token = data["access_token"]

            # Exchange for 60-day long-lived token
            ll_resp = await client.get(
                f"https://graph.facebook.com/{settings.meta_graph_version}/oauth/access_token",
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": settings.meta_app_id,
                    "client_secret": settings.meta_app_secret,
                    "fb_exchange_token": short_token,
                },
            )
            final_data = ll_resp.json() if ll_resp.status_code == 200 else data
            account.access_token_encrypted = encrypt_token(final_data["access_token"])
            expires_in = int(final_data.get("expires_in", 5184000))
            account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            account.connection_status = "connected"
            account.last_error = None
            return {"status": "connected"}

    raise ValueError(f"Unsupported OAuth platform: {platform}")
