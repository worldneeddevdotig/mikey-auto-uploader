"""Idempotent database bootstrap and default Mikey Auto Uploader seed data."""

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from app.config import get_settings
from app.db import Base, engine
from app.models import (
    AutomationSettings,
    PublishingDestination,
    SocialAccount,
    SourceChannel,
    User,
    WorkerState,
)
from app.security import hash_password


DEFAULT_USER_ID = "00000000-0000-0000-0000-000000000001"


def ensure_schema_and_seed(db: Session) -> None:
    """Create tables if missing (for SQLite/dev) and seed default Mikey records."""
    bind = db.get_bind() or engine
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    if "password_hash" not in user_cols:
        db.execute(text("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)"))
        db.commit()

    settings = get_settings()
    admin_user = db.get(User, DEFAULT_USER_ID)
    if not admin_user:
        admin_user = User(
            id=DEFAULT_USER_ID,
            email=settings.admin_email,
            full_name="Mikey Admin",
            password_hash=hash_password(settings.admin_password),
            role="admin",
        )
        db.add(admin_user)
        db.flush()
    elif not admin_user.password_hash:
        admin_user.password_hash = hash_password(settings.admin_password)
        db.flush()

    if not db.get(AutomationSettings, 1):
        db.add(AutomationSettings(id=1))

    if not db.get(WorkerState, 1):
        db.add(WorkerState(id=1, status="idle"))

    seed_accounts = [
        ("10000000-0000-0000-0000-000000000001", "youtube", "Mikey FF YouTube", "@MikeyFF", "source"),
        ("10000000-0000-0000-0000-000000000002", "instagram", "Mikey Core Instagram", "@mikeycore", "destination"),
        ("10000000-0000-0000-0000-000000000003", "tiktok", "Mikey Core TikTok", "@mikeycore", "destination"),
        ("10000000-0000-0000-0000-000000000004", "facebook", "Mikey Core Facebook Page", "Mikey Core", "destination"),
        ("10000000-0000-0000-0000-000000000005", "tiktok", "Mikey Topup Center TikTok (Source)", "@mikeytopupcenter", "source"),
        ("10000000-0000-0000-0000-000000000006", "instagram", "Mikey Topup Center Instagram", "@mikeytopupcenter", "destination"),
        ("10000000-0000-0000-0000-000000000007", "tiktok", "Mikey Topup Center TikTok (Secondary)", "@mikeytopup2", "destination"),
    ]
    for acc_id, platform, name, handle, role in seed_accounts:
        if not db.get(SocialAccount, acc_id):
            db.add(
                SocialAccount(
                    id=acc_id,
                    user_id=DEFAULT_USER_ID,
                    platform=platform,
                    account_name=name,
                    account_handle=handle,
                    account_role=role,
                    connection_status="disconnected",
                )
            )

    db.flush()

    seed_sources = [
        (
            "20000000-0000-0000-0000-000000000001",
            "10000000-0000-0000-0000-000000000001",
            "Mikey FF YouTube",
            "youtube",
            "REPLACE_WITH_MIKEY_FF_CHANNEL_ID",
            True,
        ),
        (
            "20000000-0000-0000-0000-000000000002",
            "10000000-0000-0000-0000-000000000005",
            "Mikey Topup Center TikTok",
            "tiktok",
            "REPLACE_WITH_MIKEY_TOPUP_OPEN_ID",
            False,
        ),
    ]
    for src_id, acc_id, name, platform, ext_id, shorts_only in seed_sources:
        if not db.get(SourceChannel, src_id):
            db.add(
                SourceChannel(
                    id=src_id,
                    social_account_id=acc_id,
                    name=name,
                    platform=platform,
                    external_channel_id=ext_id,
                    shorts_only=shorts_only,
                    is_active=True,
                )
            )

    db.flush()

    seed_routes = [
        ("20000000-0000-0000-0000-000000000001", "10000000-0000-0000-0000-000000000002", 1),
        ("20000000-0000-0000-0000-000000000001", "10000000-0000-0000-0000-000000000003", 2),
        ("20000000-0000-0000-0000-000000000001", "10000000-0000-0000-0000-000000000004", 3),
        ("20000000-0000-0000-0000-000000000002", "10000000-0000-0000-0000-000000000006", 1),
        ("20000000-0000-0000-0000-000000000002", "10000000-0000-0000-0000-000000000007", 2),
    ]
    for src_id, target_id, priority in seed_routes:
        exists = (
            db.query(PublishingDestination)
            .filter_by(source_channel_id=src_id, target_account_id=target_id)
            .first()
        )
        if not exists:
            db.add(
                PublishingDestination(
                    source_channel_id=src_id,
                    target_account_id=target_id,
                    is_enabled=True,
                    priority=priority,
                )
            )

    db.commit()
