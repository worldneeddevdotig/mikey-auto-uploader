"""Automated tests for Mikey Auto Uploader backend."""

from pathlib import Path
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import app
from app.models import (
    AutomationSettings,
    SocialAccount,
    SourceChannel,
    UploadHistory,
    Video,
)
from app.security import decrypt_token, encrypt_token
from app.seed import ensure_schema_and_seed
from app.services.caption_generator import generate_caption_for_platform
from app.services.pipeline import ingest_detected_video, publish_video_to_destinations
from app.services.video_processor import (
    VideoProbeResult,
    build_ffmpeg_command,
    needs_transcode,
)
from app.services.youtube_monitor import is_youtube_short, parse_iso8601_duration


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_mikey.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    ensure_schema_and_seed(db)
    yield db
    db.close()


def test_token_encryption_roundtrip():
    secret = "ya29.a0AfH6SMBxTestToken123"
    encrypted = encrypt_token(secret)
    assert encrypted is not None
    assert encrypted != secret
    assert decrypt_token(encrypted) == secret


def test_youtube_shorts_only_filtering():
    assert parse_iso8601_duration("PT45S") == 45.0
    assert parse_iso8601_duration("PT1M5S") == 65.0

    short_item = {"contentDetails": {"duration": "PT58S"}, "snippet": {"liveBroadcastContent": "none"}}
    exact_60 = {"contentDetails": {"duration": "PT1M"}, "snippet": {"liveBroadcastContent": "none"}}
    long_form = {"contentDetails": {"duration": "PT1M1S"}, "snippet": {"liveBroadcastContent": "none"}}
    live_stream = {"contentDetails": {"duration": "PT30S"}, "snippet": {"liveBroadcastContent": "live"}}

    assert is_youtube_short(short_item) is True
    assert is_youtube_short(exact_60) is True
    assert is_youtube_short(long_form) is False
    assert is_youtube_short(live_stream) is False


def test_long_form_youtube_video_never_ingested(db_session):
    yt_source = db_session.query(SourceChannel).filter_by(platform="youtube").first()
    settings = db_session.get(AutomationSettings, 1)

    res = ingest_detected_video(
        db_session,
        yt_source,
        {
            "external_video_id": "long123",
            "title": "20 Minute Full Gameplay",
            "is_short": False,
            "duration_seconds": 1200,
        },
        settings,
    )
    assert res is None
    assert db_session.query(Video).filter_by(external_video_id="long123").first() is None


def test_video_quality_preservation_commands():
    compliant_4k = VideoProbeResult(
        width=2160,
        height=3840,
        fps=60.0,
        bitrate_kbps=25000,
        video_codec="h264",
        audio_codec="aac",
        pix_fmt="yuv420p",
        duration_seconds=42.0,
        file_size_bytes=120 * 1024 * 1024,
        container_format="mov,mp4,m4a,3gp,3g2,mj2",
    )
    assert compliant_4k.is_vertical_9_16 is True
    assert compliant_4k.resolution_label == "4K (2160x3840)"
    assert needs_transcode(compliant_4k, "tiktok") is False

    cmd_copy = build_ffmpeg_command(Path("in.mp4"), Path("out.mp4"), compliant_4k, "tiktok", True)
    assert "-c" in cmd_copy and "copy" in cmd_copy
    assert "scale=" not in " ".join(cmd_copy)

    webm_source = VideoProbeResult(
        width=1080,
        height=1920,
        fps=60.0,
        bitrate_kbps=15000,
        video_codec="vp9",
        audio_codec="opus",
        pix_fmt="yuv420p",
        duration_seconds=35.0,
        file_size_bytes=50 * 1024 * 1024,
        container_format="matroska,webm",
    )
    assert needs_transcode(webm_source, "instagram") is True
    cmd_hq = build_ffmpeg_command(Path("in.webm"), Path("out.mp4"), webm_source, "instagram", True)
    assert "16" in cmd_hq  # High-quality CRF 16
    assert "scale=" not in " ".join(cmd_hq)  # Never upscales or distorts


def test_caption_generation_limits(db_session):
    settings = db_session.get(AutomationSettings, 1)
    yt_source = db_session.query(SourceChannel).filter_by(platform="youtube").first()
    vid = Video(
        source_channel_id=yt_source.id,
        platform="youtube",
        external_video_id="short_cap_1",
        title="A" * 2500,
        is_short=True,
    )
    text, hashtags = generate_caption_for_platform(vid, "instagram", settings)
    assert len(text) <= 2200
    assert "#reels" in hashtags


@pytest.mark.asyncio
async def test_duplicate_upload_protection(db_session, tmp_path):
    settings = db_session.get(AutomationSettings, 1)
    settings.manual_approval_enabled = False
    settings.duplicate_protection_enabled = True

    # Connect destination accounts
    for acc in db_session.query(SocialAccount).all():
        acc.connection_status = "connected"
        acc.external_account_id = f"ext_{acc.id}"
        acc.access_token_encrypted = encrypt_token("valid_token")

    media_file = tmp_path / "short.mp4"
    media_file.write_bytes(b"fake-mp4-data")

    yt_source = db_session.query(SourceChannel).filter_by(platform="youtube").first()
    vid = Video(
        source_channel_id=yt_source.id,
        platform="youtube",
        external_video_id="dup_test_1",
        title="Clutch Ace Short",
        local_media_path=str(media_file),
        is_short=True,
        approval_status="auto_approved",
        overall_status="pending",
    )
    db_session.add(vid)
    db_session.commit()

    fake_probe = VideoProbeResult(1080, 1920, 60.0, 12000, "h264", "aac", "yuv420p", 30.0, 1024, "mp4")

    with (
        patch("app.services.pipeline.probe_video", return_value=fake_probe),
        patch("app.services.pipeline.prepare_video_for_platform", return_value=(media_file, fake_probe)),
        patch("app.services.pipeline.publish_reel_to_instagram", new=AsyncMock(return_value={"platform_post_id": "ig_1", "status": "published"})) as mock_ig,
        patch("app.services.pipeline.publish_video_to_tiktok", new=AsyncMock(return_value={"platform_post_id": "tt_1", "status": "published"})) as mock_tt,
        patch("app.services.pipeline.publish_video_to_facebook_page", new=AsyncMock(return_value={"platform_post_id": "fb_1", "status": "published"})) as mock_fb,
    ):
        first_run = await publish_video_to_destinations(db_session, vid, force_manual=False)
        assert len(first_run) == 3
        assert all(u.status == "published" for u in first_run)
        assert mock_ig.await_count == 1
        assert mock_tt.await_count == 1
        assert mock_fb.await_count == 1

        # Second run MUST NOT re-upload to already-published destinations
        second_run = await publish_video_to_destinations(db_session, vid, force_manual=True)
        assert len(second_run) == 3
        assert mock_ig.await_count == 1
        assert mock_tt.await_count == 1
        assert mock_fb.await_count == 1


def test_api_endpoints_smoke(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            r_health = client.get("/api/health")
            assert r_health.status_code == 200
            assert r_health.json()["status"] == "ok"
            assert r_health.headers.get("x-content-type-options") == "nosniff"
            assert r_health.headers.get("x-frame-options") == "DENY"
            assert r_health.headers.get("cache-control") == "no-store"

            # Protected endpoints MUST reject unauthenticated requests
            assert client.get("/api/dashboard/stats").status_code == 401
            assert client.get("/api/accounts").status_code == 401
            assert client.get("/api/settings").status_code == 401

            # Auth login + /me + invalid login
            r_bad = client.post("/api/auth/login", json={"email": "mikey@mikeyautouploader.local", "password": "wrong"})
            assert r_bad.status_code == 401

            r_login = client.post("/api/auth/login", json={"email": "mikey@mikeyautouploader.local", "password": "mikeyadmin"})
            assert r_login.status_code == 200
            token = r_login.json()["access_token"]
            auth_headers = {"Authorization": f"Bearer {token}"}

            r_me = client.get("/api/auth/me", headers=auth_headers)
            assert r_me.status_code == 200
            assert r_me.json()["email"] == "mikey@mikeyautouploader.local"

            r_stats = client.get("/api/dashboard/stats", headers=auth_headers)
            assert r_stats.status_code == 200
            data = r_stats.json()
            assert "total_detected" in data
            assert "worker" in data

            r_accounts = client.get("/api/accounts", headers=auth_headers)
            assert r_accounts.status_code == 200
            assert len(r_accounts.json()) >= 7

            r_settings = client.get("/api/settings", headers=auth_headers)
            assert r_settings.status_code == 200
            assert r_settings.json()["check_interval_minutes"] == 5

            # WebAuthn fingerprint registration + login flow
            import base64, json as _json
            r_reg_opts = client.post("/api/auth/webauthn/register/options", headers=auth_headers)
            assert r_reg_opts.status_code == 200
            reg_challenge = r_reg_opts.json()["challenge"]
            reg_cdj = base64.urlsafe_b64encode(
                _json.dumps({"type": "webauthn.create", "challenge": reg_challenge}).encode()
            ).decode().rstrip("=")
            r_reg_ver = client.post(
                "/api/auth/webauthn/register/verify",
                headers=auth_headers,
                json={"id": "cred_fp_1", "clientDataJSON": reg_cdj, "attestationObject": "att_obj_1"},
            )
            assert r_reg_ver.status_code == 200

            r_log_opts = client.post("/api/auth/webauthn/login/options", json={})
            assert r_log_opts.status_code == 200
            log_challenge = r_log_opts.json()["challenge"]
            log_cdj = base64.urlsafe_b64encode(
                _json.dumps({"type": "webauthn.get", "challenge": log_challenge}).encode()
            ).decode().rstrip("=")
            auth_data_bytes = b"\x00" * 32 + b"\x05" + b"\x00" * 4  # UP + UV flags set
            auth_data_b64 = base64.urlsafe_b64encode(auth_data_bytes).decode().rstrip("=")
            r_log_ver = client.post(
                "/api/auth/webauthn/login/verify",
                json={"id": "cred_fp_1", "clientDataJSON": log_cdj, "authenticatorData": auth_data_b64, "signature": "sig_1"},
            )
            assert r_log_ver.status_code == 200
            assert "access_token" in r_log_ver.json()
    finally:
        app.dependency_overrides.clear()
