"""Pydantic request and response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: Optional[str] = None
    role: str

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SocialAccountOut(BaseModel):
    id: str
    platform: str
    account_name: str
    account_handle: Optional[str] = None
    account_role: str
    external_account_id: Optional[str] = None
    avatar_url: Optional[str] = None
    token_expires_at: Optional[datetime] = None
    token_expiring_soon: bool = False
    connection_status: str
    last_error: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class SocialAccountConnectManual(BaseModel):
    external_account_id: str
    account_handle: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None


class CaptionOut(BaseModel):
    id: str
    platform: str
    caption_text: str
    hashtags: str
    is_custom: bool

    model_config = {"from_attributes": True}


class CaptionUpdate(BaseModel):
    platform: str = Field(..., pattern="^(instagram|tiktok|facebook|default)$")
    caption_text: str
    hashtags: str = ""


class UploadHistoryOut(BaseModel):
    id: str
    video_id: str
    destination_account_id: str
    destination_name: Optional[str] = None
    platform: str
    status: str
    platform_post_id: Optional[str] = None
    platform_post_url: Optional[str] = None
    attempt_count: int
    max_attempts: int
    next_retry_at: Optional[datetime] = None
    quality_verified: bool
    output_resolution: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class VideoOut(BaseModel):
    id: str
    source_channel_id: str
    source_channel_name: Optional[str] = None
    platform: str
    external_video_id: str
    title: str
    description: Optional[str] = ""
    thumbnail_url: Optional[str] = None
    source_url: Optional[str] = None
    authorized_media_url: Optional[str] = None
    has_local_media: bool = False
    duration_seconds: Optional[float] = None
    is_short: bool
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    bitrate_kbps: Optional[int] = None
    video_codec: Optional[str] = None
    audio_codec: Optional[str] = None
    detected_at: datetime
    published_at_source: Optional[datetime] = None
    approval_status: str
    overall_status: str
    captions: List[CaptionOut] = []
    uploads: List[UploadHistoryOut] = []

    model_config = {"from_attributes": True}


class AttachMediaRequest(BaseModel):
    authorized_media_url: str


class AutomationSettingsOut(BaseModel):
    auto_publish_enabled: bool
    manual_approval_enabled: bool
    check_interval_minutes: int
    duplicate_protection_enabled: bool
    max_retries: int
    retry_delay_seconds: int
    preserve_original_quality: bool
    default_caption_template: str
    default_hashtags_instagram: str
    default_hashtags_tiktok: str
    default_hashtags_facebook: str

    model_config = {"from_attributes": True}


class AutomationSettingsUpdate(BaseModel):
    auto_publish_enabled: Optional[bool] = None
    manual_approval_enabled: Optional[bool] = None
    check_interval_minutes: Optional[int] = Field(None, ge=1, le=1440)
    duplicate_protection_enabled: Optional[bool] = None
    max_retries: Optional[int] = Field(None, ge=0, le=10)
    retry_delay_seconds: Optional[int] = Field(None, ge=10, le=3600)
    preserve_original_quality: Optional[bool] = None
    default_caption_template: Optional[str] = None
    default_hashtags_instagram: Optional[str] = None
    default_hashtags_tiktok: Optional[str] = None
    default_hashtags_facebook: Optional[str] = None


class SourceChannelOut(BaseModel):
    id: str
    name: str
    platform: str
    external_channel_id: str
    shorts_only: bool
    is_active: bool
    last_polled_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SourceChannelUpdate(BaseModel):
    external_channel_id: Optional[str] = None
    is_active: Optional[bool] = None
    shorts_only: Optional[bool] = None


class DestinationToggle(BaseModel):
    source_channel_id: str
    target_account_id: str
    is_enabled: bool


class DestinationOut(BaseModel):
    id: str
    source_channel_id: str
    source_channel_name: str
    target_account_id: str
    target_account_name: str
    target_platform: str
    is_enabled: bool
    priority: int


class ErrorLogOut(BaseModel):
    id: str
    source: str
    severity: str
    video_id: Optional[str] = None
    social_account_id: Optional[str] = None
    message: str
    details: Dict[str, Any] = {}
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkerStateOut(BaseModel):
    status: str
    last_check_at: Optional[datetime] = None
    next_check_at: Optional[datetime] = None
    last_heartbeat_at: Optional[datetime] = None
    last_summary: Dict[str, Any] = {}

    model_config = {"from_attributes": True}


class DashboardStatsOut(BaseModel):
    total_detected: int
    published_count: int
    failed_count: int
    pending_count: int
    connected_accounts: int
    total_accounts: int
    worker: WorkerStateOut
    auto_publish_enabled: bool
    manual_approval_enabled: bool
    recent_activity: List[UploadHistoryOut]
    daily_stats: List[Dict[str, Any]]
