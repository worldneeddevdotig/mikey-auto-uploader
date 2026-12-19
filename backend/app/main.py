"""FastAPI application for Mikey Auto Uploader."""

import base64
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import shutil

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.models import (
    AutomationSettings,
    Caption,
    ErrorLog,
    OAuthAppConfig,
    PublishingDestination,
    SocialAccount,
    SourceChannel,
    UploadHistory,
    User,
    Video,
    WebAuthnCredential,
    WorkerState,
)
from app.schemas import (
    AttachMediaRequest,
    AutomationSettingsOut,
    AutomationSettingsUpdate,
    CaptionOut,
    CaptionUpdate,
    DashboardStatsOut,
    DestinationOut,
    DestinationToggle,
    ErrorLogOut,
    LoginRequest,
    LoginResponse,
    SocialAccountConnectManual,
    SocialAccountOut,
    SourceChannelOut,
    SourceChannelUpdate,
    UploadHistoryOut,
    UserOut,
    VideoOut,
    WorkerStateOut,
)
from app.security import create_session_token, encrypt_token, verify_password, verify_session_token
from app.seed import ensure_schema_and_seed
from app.services.oauth_service import build_oauth_url, exchange_oauth_code, get_oauth_creds
from app.services.pipeline import publish_video_to_destinations, run_automation_cycle
from app.services.tiktok_service import refresh_tiktok_token
from app.services.video_processor import probe_video
from app.services.youtube_monitor import refresh_google_token


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db = SessionLocal()
    try:
        ensure_schema_and_seed(db)
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_LOGIN_ATTEMPTS: Dict[str, List[float]] = defaultdict(list)
_WEBAUTHN_CHALLENGES: Dict[str, Dict[str, Any]] = {}
_ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def require_auth(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1].strip()
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    user = db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def _to_account_out(acc: SocialAccount) -> SocialAccountOut:
    now = datetime.now(timezone.utc)
    expiring_soon = False
    if acc.token_expires_at:
        exp = acc.token_expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        expiring_soon = exp <= now + timedelta(days=7)
    return SocialAccountOut(
        id=acc.id,
        platform=acc.platform,
        account_name=acc.account_name,
        account_handle=acc.account_handle,
        account_role=acc.account_role,
        external_account_id=acc.external_account_id,
        avatar_url=acc.avatar_url,
        token_expires_at=acc.token_expires_at,
        token_expiring_soon=expiring_soon,
        connection_status=acc.connection_status,
        last_error=acc.last_error,
        updated_at=acc.updated_at,
    )


def _to_upload_out(uh: UploadHistory) -> UploadHistoryOut:
    return UploadHistoryOut(
        id=uh.id,
        video_id=uh.video_id,
        destination_account_id=uh.destination_account_id,
        destination_name=uh.destination_account.account_name if uh.destination_account else None,
        platform=uh.platform,
        status=uh.status,
        platform_post_id=uh.platform_post_id,
        platform_post_url=uh.platform_post_url,
        attempt_count=uh.attempt_count,
        max_attempts=uh.max_attempts,
        next_retry_at=uh.next_retry_at,
        quality_verified=uh.quality_verified,
        output_resolution=uh.output_resolution,
        error_message=uh.error_message,
        started_at=uh.started_at,
        completed_at=uh.completed_at,
        created_at=uh.created_at,
    )


def _to_video_out(v: Video) -> VideoOut:
    return VideoOut(
        id=v.id,
        source_channel_id=v.source_channel_id,
        source_channel_name=v.source_channel.name if v.source_channel else None,
        platform=v.platform,
        external_video_id=v.external_video_id,
        title=v.title,
        description=v.description or "",
        thumbnail_url=v.thumbnail_url,
        source_url=v.source_url,
        authorized_media_url=v.authorized_media_url,
        has_local_media=bool(v.local_media_path and Path(v.local_media_path).exists()),
        duration_seconds=float(v.duration_seconds) if v.duration_seconds is not None else None,
        is_short=v.is_short,
        width=v.width,
        height=v.height,
        fps=float(v.fps) if v.fps is not None else None,
        bitrate_kbps=v.bitrate_kbps,
        video_codec=v.video_codec,
        audio_codec=v.audio_codec,
        detected_at=v.detected_at,
        published_at_source=v.published_at_source,
        approval_status=v.approval_status,
        overall_status=v.overall_status,
        captions=[CaptionOut.model_validate(c) for c in v.captions],
        uploads=[_to_upload_out(u) for u in v.uploads],
    )


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "mikey-auto-uploader"}


@app.post("/api/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    recent = [ts for ts in _LOGIN_ATTEMPTS[client_ip] if now - ts < 300]
    _LOGIN_ATTEMPTS[client_ip] = recent
    if len(recent) >= 10:
        raise HTTPException(status_code=429, detail="Too many login attempts. Please wait 5 minutes.")

    user = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        _LOGIN_ATTEMPTS[client_ip].append(now)
        raise HTTPException(status_code=401, detail="Invalid email or password")

    _LOGIN_ATTEMPTS[client_ip].clear()
    token = create_session_token(user.id, user.email)
    return LoginResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def get_me(user: User = Depends(require_auth)):
    return UserOut.model_validate(user)


@app.post("/api/auth/logout")
def logout():
    return {"ok": True}


@app.post("/api/auth/webauthn/register/options")
def webauthn_register_options(request: Request, user: User = Depends(require_auth)):
    challenge = _b64url_encode(os.urandom(32))
    _WEBAUTHN_CHALLENGES[challenge] = {"user_id": user.id, "exp": time.time() + 300}
    rp_id = (request.url.hostname or "localhost").split(":")[0]
    return {
        "challenge": challenge,
        "rp": {"name": "Mikey Auto Uploader", "id": rp_id},
        "user": {
            "id": _b64url_encode(user.id.encode("utf-8")),
            "name": user.email,
            "displayName": user.full_name or user.email,
        },
        "pubKeyCredParams": [
            {"type": "public-key", "alg": -7},
            {"type": "public-key", "alg": -257},
        ],
        "authenticatorSelection": {
            "authenticatorAttachment": "platform",
            "userVerification": "required",
        },
        "timeout": 60000,
    }


@app.post("/api/auth/webauthn/register/verify")
def webauthn_register_verify(
    body: Dict[str, Any],
    user: User = Depends(require_auth),
    db: Session = Depends(get_db),
):
    client_data_b64 = body.get("clientDataJSON", "")
    cred_id = body.get("id") or body.get("rawId")
    att_obj = body.get("attestationObject", "")
    if not client_data_b64 or not cred_id or not att_obj:
        raise HTTPException(status_code=400, detail="Missing WebAuthn registration payload")

    client_data = json.loads(_b64url_decode(client_data_b64))
    challenge = client_data.get("challenge", "")
    entry = _WEBAUTHN_CHALLENGES.pop(challenge, None)
    if not entry or entry["exp"] < time.time() or entry["user_id"] != user.id:
        raise HTTPException(status_code=400, detail="Invalid or expired registration challenge")
    if client_data.get("type") != "webauthn.create":
        raise HTTPException(status_code=400, detail="Invalid WebAuthn ceremony type")

    existing = db.query(WebAuthnCredential).filter_by(credential_id=cred_id).first()
    if not existing:
        db.add(
            WebAuthnCredential(
                user_id=user.id,
                credential_id=cred_id,
                public_key=att_obj,
                device_name=body.get("deviceName", "Fingerprint / Passkey"),
            )
        )
        db.commit()
    return {"ok": True, "credential_id": cred_id}


@app.post("/api/auth/webauthn/login/options")
def webauthn_login_options(
    request: Request,
    body: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
):
    email = (body or {}).get("email", "").strip().lower()
    q = db.query(WebAuthnCredential)
    if email:
        u = db.query(User).filter(User.email == email).first()
        creds = q.filter_by(user_id=u.id).all() if u else []
    else:
        creds = q.all()

    if not creds:
        raise HTTPException(status_code=404, detail="No fingerprint or passkey registered yet. Sign in with password first and register your device.")

    challenge = _b64url_encode(os.urandom(32))
    _WEBAUTHN_CHALLENGES[challenge] = {"user_id": None, "exp": time.time() + 300}
    rp_id = (request.url.hostname or "localhost").split(":")[0]
    return {
        "challenge": challenge,
        "rpId": rp_id,
        "allowCredentials": [{"type": "public-key", "id": c.credential_id} for c in creds],
        "userVerification": "required",
        "timeout": 60000,
    }


@app.post("/api/auth/webauthn/login/verify", response_model=LoginResponse)
def webauthn_login_verify(body: Dict[str, Any], db: Session = Depends(get_db)):
    cred_id = body.get("id") or body.get("rawId")
    client_data_b64 = body.get("clientDataJSON", "")
    auth_data_b64 = body.get("authenticatorData", "")
    signature_b64 = body.get("signature", "")
    if not cred_id or not client_data_b64 or not auth_data_b64 or not signature_b64:
        raise HTTPException(status_code=400, detail="Incomplete WebAuthn assertion")

    client_data = json.loads(_b64url_decode(client_data_b64))
    challenge = client_data.get("challenge", "")
    entry = _WEBAUTHN_CHALLENGES.pop(challenge, None)
    if not entry or entry["exp"] < time.time():
        raise HTTPException(status_code=401, detail="Invalid or expired biometric challenge")
    if client_data.get("type") != "webauthn.get":
        raise HTTPException(status_code=401, detail="Invalid WebAuthn assertion type")

    auth_data = _b64url_decode(auth_data_b64)
    if len(auth_data) < 37 or (auth_data[32] & 0x01) == 0:
        raise HTTPException(status_code=401, detail="User presence verification failed")

    cred = db.query(WebAuthnCredential).filter_by(credential_id=cred_id).first()
    if not cred:
        raise HTTPException(status_code=401, detail="Unrecognized passkey credential")

    user = db.get(User, cred.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    token = create_session_token(user.id, user.email)
    return LoginResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/dashboard/stats", response_model=DashboardStatsOut, dependencies=[Depends(require_auth)])
def get_dashboard_stats(db: Session = Depends(get_db)):
    total_detected = db.query(Video).count()
    published_count = db.query(UploadHistory).filter_by(status="published").count()
    failed_count = db.query(UploadHistory).filter_by(status="failed").count()
    pending_count = (
        db.query(Video)
        .filter(Video.overall_status.in_(["pending", "awaiting_media", "awaiting_approval", "processing", "publishing"]))
        .count()
    )
    accounts = db.query(SocialAccount).all()
    connected_accounts = sum(1 for a in accounts if a.connection_status == "connected")

    worker = db.get(WorkerState, 1) or WorkerState(id=1, status="idle", last_summary={})
    if worker.last_summary is None:
        worker.last_summary = {}
    auto_settings = db.get(AutomationSettings, 1) or AutomationSettings(id=1)

    recent_uploads = (
        db.query(UploadHistory)
        .order_by(UploadHistory.created_at.desc())
        .limit(10)
        .all()
    )

    # Build 7-day daily stats for dashboard charts
    now = datetime.now(timezone.utc)
    daily_stats: List[Dict[str, Any]] = []
    all_uploads = db.query(UploadHistory).all()
    all_videos = db.query(Video).all()
    for offset in range(6, -1, -1):
        day = (now - timedelta(days=offset)).date()
        detected_day = sum(1 for v in all_videos if v.detected_at and v.detected_at.date() == day)
        published_day = sum(1 for u in all_uploads if u.status == "published" and u.created_at and u.created_at.date() == day)
        failed_day = sum(1 for u in all_uploads if u.status == "failed" and u.created_at and u.created_at.date() == day)
        daily_stats.append(
            {
                "date": day.strftime("%b %d"),
                "detected": detected_day,
                "published": published_day,
                "failed": failed_day,
            }
        )

    return DashboardStatsOut(
        total_detected=total_detected,
        published_count=published_count,
        failed_count=failed_count,
        pending_count=pending_count,
        connected_accounts=connected_accounts,
        total_accounts=len(accounts),
        worker=WorkerStateOut.model_validate(worker),
        auto_publish_enabled=auto_settings.auto_publish_enabled,
        manual_approval_enabled=auto_settings.manual_approval_enabled,
        recent_activity=[_to_upload_out(u) for u in recent_uploads],
        daily_stats=daily_stats,
    )


@app.get("/api/videos", response_model=List[VideoOut], dependencies=[Depends(require_auth)])
def list_videos(
    status: Optional[str] = Query(None),
    source_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Video).order_by(Video.detected_at.desc())
    if status and status != "all":
        q = q.filter(Video.overall_status == status)
    if source_id and source_id != "all":
        q = q.filter(Video.source_channel_id == source_id)
    return [_to_video_out(v) for v in q.limit(100).all()]


@app.post("/api/videos/{video_id}/approve", response_model=VideoOut, dependencies=[Depends(require_auth)])
async def approve_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    video.approval_status = "approved"
    if video.overall_status == "awaiting_approval":
        video.overall_status = "pending"
    db.commit()
    if video.local_media_path or video.authorized_media_url:
        await publish_video_to_destinations(db, video, force_manual=False)
    db.refresh(video)
    return _to_video_out(video)


@app.post("/api/videos/{video_id}/reject", response_model=VideoOut, dependencies=[Depends(require_auth)])
def reject_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    video.approval_status = "rejected"
    video.overall_status = "ignored"
    db.commit()
    db.refresh(video)
    return _to_video_out(video)


@app.post("/api/videos/{video_id}/publish", response_model=VideoOut, dependencies=[Depends(require_auth)])
async def manual_publish_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    video.approval_status = "approved"
    await publish_video_to_destinations(db, video, force_manual=True)
    db.refresh(video)
    return _to_video_out(video)


@app.post("/api/videos/{video_id}/retry", response_model=VideoOut, dependencies=[Depends(require_auth)])
async def retry_video_uploads(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    await publish_video_to_destinations(db, video, force_manual=True)
    db.refresh(video)
    return _to_video_out(video)


@app.post("/api/videos/{video_id}/media", response_model=VideoOut, dependencies=[Depends(require_auth)])
def attach_authorized_media_url(video_id: str, body: AttachMediaRequest, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    video.authorized_media_url = body.authorized_media_url.strip()
    auto_settings = db.get(AutomationSettings, 1)
    if video.overall_status == "awaiting_media":
        video.overall_status = (
            "awaiting_approval"
            if (auto_settings and auto_settings.manual_approval_enabled and video.approval_status == "pending")
            else "pending"
        )
    db.commit()
    db.refresh(video)
    return _to_video_out(video)


@app.post("/api/videos/{video_id}/upload-media", response_model=VideoOut, dependencies=[Depends(require_auth)])
async def upload_authorized_media_file(
    video_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    ext = Path(file.filename or "video.mp4").suffix.lower() or ".mp4"
    if ext not in _ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported video extension: {ext}")

    dest_dir = get_settings().media_path / "sources"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{Path(video.id).name}{ext}"

    with dest_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        probe = probe_video(dest_path)
        video.width = probe.width
        video.height = probe.height
        video.fps = probe.fps
        video.bitrate_kbps = probe.bitrate_kbps
        video.video_codec = probe.video_codec
        video.audio_codec = probe.audio_codec
        video.file_size_bytes = probe.file_size_bytes
    except Exception:
        pass

    video.local_media_path = str(dest_path)
    auto_settings = db.get(AutomationSettings, 1)
    if video.overall_status == "awaiting_media":
        video.overall_status = (
            "awaiting_approval"
            if (auto_settings and auto_settings.manual_approval_enabled and video.approval_status == "pending")
            else "pending"
        )
    db.commit()
    db.refresh(video)
    return _to_video_out(video)


@app.get("/api/media/{video_id}/{filename}")
def serve_processed_media(video_id: str, filename: str):
    safe_vid = Path(video_id).name
    safe_file = Path(filename).name
    base_dir = (get_settings().media_path / "processed" / safe_vid).resolve()
    file_path = (base_dir / safe_file).resolve()
    if not str(file_path).startswith(str(base_dir)) or not file_path.exists():
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(path=str(file_path), media_type="video/mp4")


@app.put("/api/videos/{video_id}/captions", response_model=CaptionOut, dependencies=[Depends(require_auth)])
def update_video_caption(video_id: str, body: CaptionUpdate, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    cap = db.query(Caption).filter_by(video_id=video_id, platform=body.platform).first()
    if not cap:
        cap = Caption(
            video_id=video_id,
            platform=body.platform,
            caption_text=body.caption_text,
            hashtags=body.hashtags,
            is_custom=True,
        )
        db.add(cap)
    else:
        cap.caption_text = body.caption_text
        cap.hashtags = body.hashtags
        cap.is_custom = True
    db.commit()
    db.refresh(cap)
    return CaptionOut.model_validate(cap)


@app.get("/api/oauth-configs", dependencies=[Depends(require_auth)])
def list_oauth_configs(db: Session = Depends(get_db)):
    """Return configured status for each OAuth platform without exposing secrets."""
    result = []
    for plat in ("youtube", "tiktok", "meta"):
        cid, csec, akey = get_oauth_creds(db, plat)
        result.append(
            {
                "platform": plat,
                "client_id": cid,
                "has_client_secret": bool(csec),
                "has_api_key": bool(akey),
                "configured": bool(cid and csec),
            }
        )
    return result


@app.put("/api/oauth-configs/{platform}", dependencies=[Depends(require_auth)])
def save_oauth_config(platform: str, body: Dict[str, Any], db: Session = Depends(get_db)):
    """Encrypt and save platform OAuth App credentials in Supabase."""
    if platform not in ("youtube", "tiktok", "meta"):
        raise HTTPException(status_code=400, detail="Unsupported platform")
    cfg = db.get(OAuthAppConfig, platform)
    if not cfg:
        cfg = OAuthAppConfig(platform=platform)
        db.add(cfg)
    if "client_id" in body and body["client_id"] is not None:
        cfg.client_id = str(body["client_id"]).strip()
    if body.get("client_secret"):
        cfg.client_secret_encrypted = encrypt_token(str(body["client_secret"]).strip())
    if body.get("api_key"):
        cfg.api_key_encrypted = encrypt_token(str(body["api_key"]).strip())
    db.commit()
    cid, csec, akey = get_oauth_creds(db, platform)
    return {
        "platform": platform,
        "client_id": cid,
        "has_client_secret": bool(csec),
        "has_api_key": bool(akey),
        "configured": bool(cid and csec),
    }


@app.get("/api/accounts", response_model=List[SocialAccountOut], dependencies=[Depends(require_auth)])
def list_accounts(db: Session = Depends(get_db)):
    accounts = db.query(SocialAccount).order_by(SocialAccount.platform, SocialAccount.account_name).all()
    return [_to_account_out(a) for a in accounts]


@app.get("/api/accounts/{account_id}/oauth-url", dependencies=[Depends(require_auth)])
def get_account_oauth_url(account_id: str, db: Session = Depends(get_db)):
    account = db.get(SocialAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    configured, url, msg = build_oauth_url(account.platform, account.id, db=db)
    return {"configured": configured, "auth_url": url, "message": msg, "platform": account.platform}


@app.get("/api/accounts/oauth/{platform}/callback")
async def oauth_callback(platform: str, code: str, state: str, db: Session = Depends(get_db)):
    account = db.get(SocialAccount, state)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found for OAuth state")
    try:
        await exchange_oauth_code(platform, code, account, db=db)
        db.commit()
    except Exception as exc:
        account.connection_status = "error"
        account.last_error = str(exc)
        db.commit()
        return RedirectResponse(url=f"{get_settings().frontend_url}/accounts?error={str(exc)}")
    return RedirectResponse(url=f"{get_settings().frontend_url}/accounts?connected={account.id}")


@app.post("/api/accounts/{account_id}/connect-manual", response_model=SocialAccountOut, dependencies=[Depends(require_auth)])
def connect_account_manual(account_id: str, body: SocialAccountConnectManual, db: Session = Depends(get_db)):
    """Save authorized API credentials/IDs when configuring via developer tokens."""
    account = db.get(SocialAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.external_account_id = body.external_account_id.strip()
    if body.account_handle:
        account.account_handle = body.account_handle.strip()
    if body.access_token:
        account.access_token_encrypted = encrypt_token(body.access_token.strip())
    if body.refresh_token:
        account.refresh_token_encrypted = encrypt_token(body.refresh_token.strip())
    account.connection_status = "connected" if (body.access_token or account.access_token_encrypted) else "pending_setup"
    account.last_error = None
    db.commit()
    db.refresh(account)
    return _to_account_out(account)


@app.post("/api/accounts/{account_id}/disconnect", response_model=SocialAccountOut, dependencies=[Depends(require_auth)])
def disconnect_account(account_id: str, db: Session = Depends(get_db)):
    account = db.get(SocialAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.access_token_encrypted = None
    account.refresh_token_encrypted = None
    account.token_expires_at = None
    account.connection_status = "disconnected"
    account.last_error = None
    db.commit()
    db.refresh(account)
    return _to_account_out(account)


@app.post("/api/accounts/{account_id}/refresh", response_model=SocialAccountOut, dependencies=[Depends(require_auth)])
async def refresh_account_token(account_id: str, db: Session = Depends(get_db)):
    account = db.get(SocialAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.platform == "youtube":
        await refresh_google_token(account)
    elif account.platform == "tiktok":
        await refresh_tiktok_token(account)
    db.commit()
    db.refresh(account)
    return _to_account_out(account)


@app.get("/api/sources", response_model=List[SourceChannelOut], dependencies=[Depends(require_auth)])
def list_sources(db: Session = Depends(get_db)):
    return [SourceChannelOut.model_validate(s) for s in db.query(SourceChannel).all()]


@app.patch("/api/sources/{source_id}", response_model=SourceChannelOut, dependencies=[Depends(require_auth)])
def update_source(source_id: str, body: SourceChannelUpdate, db: Session = Depends(get_db)):
    src = db.get(SourceChannel, source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Source channel not found")
    if body.external_channel_id is not None:
        src.external_channel_id = body.external_channel_id.strip()
    if body.is_active is not None:
        src.is_active = body.is_active
    if body.shorts_only is not None:
        src.shorts_only = body.shorts_only
    db.commit()
    db.refresh(src)
    return SourceChannelOut.model_validate(src)


@app.get("/api/destinations", response_model=List[DestinationOut], dependencies=[Depends(require_auth)])
def list_destinations(db: Session = Depends(get_db)):
    rows = db.query(PublishingDestination).order_by(PublishingDestination.priority.asc()).all()
    return [
        DestinationOut(
            id=r.id,
            source_channel_id=r.source_channel_id,
            source_channel_name=r.source_channel.name if r.source_channel else "",
            target_account_id=r.target_account_id,
            target_account_name=r.target_account.account_name if r.target_account else "",
            target_platform=r.target_account.platform if r.target_account else "",
            is_enabled=r.is_enabled,
            priority=r.priority,
        )
        for r in rows
    ]


@app.put("/api/destinations", response_model=DestinationOut, dependencies=[Depends(require_auth)])
def toggle_destination(body: DestinationToggle, db: Session = Depends(get_db)):
    row = (
        db.query(PublishingDestination)
        .filter_by(source_channel_id=body.source_channel_id, target_account_id=body.target_account_id)
        .first()
    )
    if not row:
        row = PublishingDestination(
            source_channel_id=body.source_channel_id,
            target_account_id=body.target_account_id,
            is_enabled=body.is_enabled,
        )
        db.add(row)
    else:
        row.is_enabled = body.is_enabled
    db.commit()
    db.refresh(row)
    return DestinationOut(
        id=row.id,
        source_channel_id=row.source_channel_id,
        source_channel_name=row.source_channel.name if row.source_channel else "",
        target_account_id=row.target_account_id,
        target_account_name=row.target_account.account_name if row.target_account else "",
        target_platform=row.target_account.platform if row.target_account else "",
        is_enabled=row.is_enabled,
        priority=row.priority,
    )


@app.get("/api/settings", response_model=AutomationSettingsOut, dependencies=[Depends(require_auth)])
def get_automation_settings(db: Session = Depends(get_db)):
    s = db.get(AutomationSettings, 1)
    if not s:
        s = AutomationSettings(id=1)
        db.add(s)
        db.commit()
        db.refresh(s)
    return AutomationSettingsOut.model_validate(s)


@app.put("/api/settings", response_model=AutomationSettingsOut, dependencies=[Depends(require_auth)])
def update_automation_settings(body: AutomationSettingsUpdate, db: Session = Depends(get_db)):
    s = db.get(AutomationSettings, 1) or AutomationSettings(id=1)
    db.add(s)
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(s, field, val)
    db.commit()
    db.refresh(s)
    return AutomationSettingsOut.model_validate(s)


@app.get("/api/history", response_model=List[UploadHistoryOut], dependencies=[Depends(require_auth)])
def list_upload_history(db: Session = Depends(get_db)):
    rows = db.query(UploadHistory).order_by(UploadHistory.created_at.desc()).limit(100).all()
    return [_to_upload_out(r) for r in rows]


@app.get("/api/logs", response_model=List[ErrorLogOut], dependencies=[Depends(require_auth)])
def list_error_logs(db: Session = Depends(get_db)):
    rows = db.query(ErrorLog).order_by(ErrorLog.created_at.desc()).limit(100).all()
    return [ErrorLogOut.model_validate(r) for r in rows]


@app.post("/api/worker/trigger", dependencies=[Depends(require_auth)])
async def trigger_worker_cycle(db: Session = Depends(get_db)):
    summary = await run_automation_cycle(db)
    state = db.get(WorkerState, 1) or WorkerState(id=1)
    now = datetime.now(timezone.utc)
    auto_settings = db.get(AutomationSettings, 1) or AutomationSettings(id=1)
    state.last_check_at = now
    state.next_check_at = now + timedelta(minutes=auto_settings.check_interval_minutes)
    state.last_summary = summary
    state.status = "idle"
    db.add(state)
    db.commit()
    return {"status": "completed", "summary": summary}
