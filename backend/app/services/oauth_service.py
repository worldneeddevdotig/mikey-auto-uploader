"""Official OAuth2 authorization URL builders and token exchange handlers."""

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import OAuthAppConfig, SocialAccount
from app.security import decrypt_token, encrypt_token


def get_oauth_creds(db: Optional[Session], platform: str) -> Tuple[str, str, str]:
    """Return (client_id, client_secret, api_key) from DB OAuthAppConfig or env fallback."""
    settings = get_settings()
    key_platform = "meta" if platform in ("instagram", "facebook", "meta") else platform

    if db is not None:
        cfg = db.get(OAuthAppConfig, key_platform)
        if cfg and cfg.client_id:
            secret = decrypt_token(cfg.client_secret_encrypted) or ""
            api_key = decrypt_token(cfg.api_key_encrypted) or ""
            if secret:
                return cfg.client_id, secret, api_key

    if key_platform == "youtube":
        return settings.google_client_id, settings.google_client_secret, settings.youtube_api_key
    if key_platform == "tiktok":
        return settings.tiktok_client_key, settings.tiktok_client_secret, ""
    if key_platform == "meta":
        return settings.meta_app_id, settings.meta_app_secret, ""
    return "", "", ""


def build_oauth_url(platform: str, account_id: str, db: Optional[Session] = None) -> Tuple[bool, str, str]:
    """Return (configured, auth_url, setup_message) for the requested platform."""
    settings = get_settings()
    redirect_uri = f"{settings.backend_public_url.rstrip('/')}/api/accounts/oauth/{platform}/callback"
    state = account_id
    client_id, client_secret, _ = get_oauth_creds(db, platform)

    if platform == "youtube":
        if not client_id or not client_secret:
            return (
                False,
                "",
                "Add your Google Client ID & Secret in 'Platform OAuth App Keys' above (or in Render environment variables) to enable YouTube OAuth.",
            )
        params = urlencode(
            {
                "client_id": client_id,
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
        if not client_id or not client_secret:
            return (
                False,
                "",
                "Add your TikTok Client Key & Secret in 'Platform OAuth App Keys' above (or in Render environment variables) to enable TikTok OAuth.",
            )
        params = urlencode(
            {
                "client_key": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "user.info.basic,video.list,video.publish,video.upload",
                "state": state,
            }
        )
        return True, f"https://www.tiktok.com/v2/auth/authorize/?{params}", ""

    if platform in ("instagram", "facebook"):
        if not client_id or not client_secret:
            return (
                False,
                "",
                "Add your Meta App ID & Secret in 'Platform OAuth App Keys' above (or in Render environment variables) to enable Meta OAuth.",
            )
        scopes = (
            "instagram_basic,instagram_content_publish,pages_show_list,pages_read_engagement"
            if platform == "instagram"
            else "pages_show_list,pages_read_engagement,pages_manage_posts,publish_video"
        )
        params = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": scopes,
                "state": state,
            }
        )
        return True, f"https://www.facebook.com/{settings.meta_graph_version}/dialog/oauth?{params}", ""

    raise ValueError(f"Unsupported OAuth platform: {platform}")


async def exchange_oauth_code(
    platform: str,
    code: str,
    account: SocialAccount,
    db: Optional[Session] = None,
) -> Dict[str, str]:
    """Exchange OAuth authorization code for tokens and persist encrypted credentials."""
    settings = get_settings()
    redirect_uri = f"{settings.backend_public_url.rstrip('/')}/api/accounts/oauth/{platform}/callback"
    client_id, client_secret, _ = get_oauth_creds(db, platform)

    async with httpx.AsyncClient(timeout=25.0) as client:
        if platform == "youtube":
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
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
                    "client_key": client_id,
                    "client_secret": client_secret,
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
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Meta OAuth exchange failed: {resp.text}")
            data = resp.json()
            short_token = data["access_token"]

            ll_resp = await client.get(
                f"https://graph.facebook.com/{settings.meta_graph_version}/oauth/access_token",
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": client_id,
                    "client_secret": client_secret,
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
