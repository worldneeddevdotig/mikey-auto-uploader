"""SQLAlchemy ORM models matching supabase/migrations/001_initial_schema.sql."""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


JSONType = JSON().with_variant(JSONB, "postgresql")
UUIDType = String(36).with_variant(Uuid(as_uuid=False), "postgresql")


class User(Base):
    __tablename__ = "users"

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    email = Column(String(255), unique=True, nullable=False)
    full_name = Column(String(255))
    password_hash = Column(String(255))
    role = Column(String(50), nullable=False, default="admin")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class WebAuthnCredential(Base):
    __tablename__ = "webauthn_credentials"

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    credential_id = Column(String(512), unique=True, nullable=False)
    public_key = Column(Text, nullable=False)
    device_name = Column(String(255), nullable=False, default="Biometric Passkey")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    user_id = Column(UUIDType, ForeignKey("users.id", ondelete="CASCADE"))
    platform = Column(String(32), nullable=False)
    account_name = Column(String(255), nullable=False)
    account_handle = Column(String(255))
    account_role = Column(String(32), nullable=False, default="destination")
    external_account_id = Column(String(255))
    avatar_url = Column(Text)
    access_token_encrypted = Column(Text)
    refresh_token_encrypted = Column(Text)
    token_expires_at = Column(DateTime(timezone=True))
    scopes = Column(Text)
    connection_status = Column(String(32), nullable=False, default="disconnected")
    last_error = Column(Text)
    metadata_json = Column("metadata", JSONType, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class SourceChannel(Base):
    __tablename__ = "source_channels"
    __table_args__ = (UniqueConstraint("platform", "external_channel_id", name="uq_source_platform_channel"),)

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    social_account_id = Column(UUIDType, ForeignKey("social_accounts.id", ondelete="SET NULL"))
    name = Column(String(255), nullable=False)
    platform = Column(String(32), nullable=False)
    external_channel_id = Column(String(255), nullable=False)
    shorts_only = Column(Boolean, nullable=False, default=True)
    is_active = Column(Boolean, nullable=False, default=True)
    last_polled_at = Column(DateTime(timezone=True))
    last_video_id = Column(String(255))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    social_account = relationship("SocialAccount")
    destinations = relationship("PublishingDestination", back_populates="source_channel", cascade="all, delete-orphan")


class PublishingDestination(Base):
    __tablename__ = "publishing_destinations"
    __table_args__ = (UniqueConstraint("source_channel_id", "target_account_id", name="uq_dest_source_target"),)

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    source_channel_id = Column(UUIDType, ForeignKey("source_channels.id", ondelete="CASCADE"), nullable=False)
    target_account_id = Column(UUIDType, ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=False)
    is_enabled = Column(Boolean, nullable=False, default=True)
    priority = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    source_channel = relationship("SourceChannel", back_populates="destinations")
    target_account = relationship("SocialAccount")


class Video(Base):
    __tablename__ = "videos"
    __table_args__ = (UniqueConstraint("platform", "external_video_id", name="uq_video_platform_external"),)

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    source_channel_id = Column(UUIDType, ForeignKey("source_channels.id", ondelete="CASCADE"), nullable=False)
    platform = Column(String(32), nullable=False)
    external_video_id = Column(String(255), nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text, default="")
    thumbnail_url = Column(Text)
    source_url = Column(Text)
    authorized_media_url = Column(Text)
    local_media_path = Column(Text)
    duration_seconds = Column(Numeric(10, 2))
    is_short = Column(Boolean, nullable=False, default=False)
    width = Column(Integer)
    height = Column(Integer)
    fps = Column(Numeric(6, 2))
    bitrate_kbps = Column(Integer)
    video_codec = Column(String(64))
    audio_codec = Column(String(64))
    file_size_bytes = Column(Integer)
    detected_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    published_at_source = Column(DateTime(timezone=True))
    approval_status = Column(String(32), nullable=False, default="pending")
    overall_status = Column(String(32), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    source_channel = relationship("SourceChannel")
    captions = relationship("Caption", back_populates="video", cascade="all, delete-orphan")
    uploads = relationship("UploadHistory", back_populates="video", cascade="all, delete-orphan")


class Caption(Base):
    __tablename__ = "captions"
    __table_args__ = (UniqueConstraint("video_id", "platform", name="uq_caption_video_platform"),)

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    video_id = Column(UUIDType, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    platform = Column(String(32), nullable=False)
    caption_text = Column(Text, nullable=False)
    hashtags = Column(Text, nullable=False, default="")
    is_custom = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    video = relationship("Video", back_populates="captions")


class UploadHistory(Base):
    __tablename__ = "upload_history"
    __table_args__ = (UniqueConstraint("video_id", "destination_account_id", name="uq_upload_video_destination"),)

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    video_id = Column(UUIDType, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    destination_account_id = Column(UUIDType, ForeignKey("social_accounts.id", ondelete="CASCADE"), nullable=False)
    platform = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    platform_post_id = Column(String(255))
    platform_post_url = Column(Text)
    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    next_retry_at = Column(DateTime(timezone=True))
    quality_verified = Column(Boolean, nullable=False, default=False)
    output_resolution = Column(String(64))
    error_message = Column(Text)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    video = relationship("Video", back_populates="uploads")
    destination_account = relationship("SocialAccount")


class AutomationSettings(Base):
    __tablename__ = "automation_settings"

    id = Column(Integer, primary_key=True, default=1)
    auto_publish_enabled = Column(Boolean, nullable=False, default=False)
    manual_approval_enabled = Column(Boolean, nullable=False, default=True)
    check_interval_minutes = Column(Integer, nullable=False, default=5)
    duplicate_protection_enabled = Column(Boolean, nullable=False, default=True)
    max_retries = Column(Integer, nullable=False, default=3)
    retry_delay_seconds = Column(Integer, nullable=False, default=120)
    preserve_original_quality = Column(Boolean, nullable=False, default=True)
    default_caption_template = Column(Text, nullable=False, default="{title}\n\n{hashtags}")
    default_hashtags_instagram = Column(Text, nullable=False, default="#reels #viral #gaming #shorts #mikey")
    default_hashtags_tiktok = Column(Text, nullable=False, default="#fyp #foryou #gaming #viral #shorts")
    default_hashtags_facebook = Column(Text, nullable=False, default="#reels #gaming #video #shorts")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ErrorLog(Base):
    __tablename__ = "error_logs"

    id = Column(UUIDType, primary_key=True, default=new_uuid)
    source = Column(String(128), nullable=False)
    severity = Column(String(32), nullable=False, default="error")
    video_id = Column(UUIDType, ForeignKey("videos.id", ondelete="SET NULL"))
    social_account_id = Column(UUIDType, ForeignKey("social_accounts.id", ondelete="SET NULL"))
    message = Column(Text, nullable=False)
    details = Column(JSONType, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class WorkerState(Base):
    __tablename__ = "worker_state"

    id = Column(Integer, primary_key=True, default=1)
    status = Column(String(32), nullable=False, default="idle")
    last_check_at = Column(DateTime(timezone=True))
    next_check_at = Column(DateTime(timezone=True))
    last_heartbeat_at = Column(DateTime(timezone=True))
    last_summary = Column(JSONType, nullable=False, default=dict)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class OAuthAppConfig(Base):
    __tablename__ = "oauth_app_configs"

    platform = Column(String(32), primary_key=True)
    client_id = Column(String(512), nullable=False, default="")
    client_secret_encrypted = Column(Text)
    api_key_encrypted = Column(Text)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
