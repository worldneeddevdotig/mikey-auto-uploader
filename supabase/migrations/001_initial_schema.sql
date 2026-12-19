-- Mikey Auto Uploader - Initial Supabase PostgreSQL Schema
-- Run this migration in your Supabase SQL Editor or via Supabase CLI.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Users
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT UNIQUE NOT NULL,
    full_name TEXT,
    password_hash TEXT,
    role TEXT NOT NULL DEFAULT 'admin',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS webauthn_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    credential_id TEXT UNIQUE NOT NULL,
    public_key TEXT NOT NULL,
    device_name TEXT NOT NULL DEFAULT 'Biometric Passkey',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Social Accounts (OAuth tokens stored encrypted at rest via Fernet)
CREATE TABLE IF NOT EXISTS social_accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'tiktok', 'instagram', 'facebook')),
    account_name TEXT NOT NULL,
    account_handle TEXT,
    account_role TEXT NOT NULL DEFAULT 'destination' CHECK (account_role IN ('source', 'destination', 'both')),
    external_account_id TEXT,
    avatar_url TEXT,
    access_token_encrypted TEXT,
    refresh_token_encrypted TEXT,
    token_expires_at TIMESTAMPTZ,
    scopes TEXT,
    connection_status TEXT NOT NULL DEFAULT 'disconnected'
        CHECK (connection_status IN ('connected', 'disconnected', 'expired', 'error', 'pending_setup')),
    last_error TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_social_accounts_platform ON social_accounts(platform);

-- 3. Source Channels (Monitored accounts)
CREATE TABLE IF NOT EXISTS source_channels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    social_account_id UUID REFERENCES social_accounts(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'tiktok')),
    external_channel_id TEXT NOT NULL,
    shorts_only BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_polled_at TIMESTAMPTZ,
    last_video_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (platform, external_channel_id)
);

-- 4. Publishing Destinations (Source -> Target Account routing)
CREATE TABLE IF NOT EXISTS publishing_destinations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_channel_id UUID NOT NULL REFERENCES source_channels(id) ON DELETE CASCADE,
    target_account_id UUID NOT NULL REFERENCES social_accounts(id) ON DELETE CASCADE,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    priority INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_channel_id, target_account_id)
);

-- 5. Videos (Detected source videos + quality metadata)
CREATE TABLE IF NOT EXISTS videos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_channel_id UUID NOT NULL REFERENCES source_channels(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('youtube', 'tiktok')),
    external_video_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT DEFAULT '',
    thumbnail_url TEXT,
    source_url TEXT,
    authorized_media_url TEXT,
    local_media_path TEXT,
    duration_seconds NUMERIC(10, 2),
    is_short BOOLEAN NOT NULL DEFAULT FALSE,
    width INTEGER,
    height INTEGER,
    fps NUMERIC(6, 2),
    bitrate_kbps INTEGER,
    video_codec TEXT,
    audio_codec TEXT,
    file_size_bytes BIGINT,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at_source TIMESTAMPTZ,
    approval_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (approval_status IN ('pending', 'approved', 'rejected', 'auto_approved')),
    overall_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (overall_status IN ('pending', 'awaiting_media', 'awaiting_approval', 'processing', 'publishing', 'published', 'partial', 'failed', 'ignored')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (platform, external_video_id)
);

CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(overall_status);
CREATE INDEX IF NOT EXISTS idx_videos_detected_at ON videos(detected_at DESC);

-- 6. Captions (Per-video and per-platform captions & hashtags)
CREATE TABLE IF NOT EXISTS captions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id UUID NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('instagram', 'tiktok', 'facebook', 'default')),
    caption_text TEXT NOT NULL,
    hashtags TEXT NOT NULL DEFAULT '',
    is_custom BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (video_id, platform)
);

-- 7. Upload History (Strict duplicate protection via UNIQUE (video_id, destination_account_id))
CREATE TABLE IF NOT EXISTS upload_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id UUID NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    destination_account_id UUID NOT NULL REFERENCES social_accounts(id) ON DELETE CASCADE,
    platform TEXT NOT NULL CHECK (platform IN ('instagram', 'tiktok', 'facebook')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'uploading', 'published', 'failed', 'skipped_duplicate')),
    platform_post_id TEXT,
    platform_post_url TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_retry_at TIMESTAMPTZ,
    quality_verified BOOLEAN NOT NULL DEFAULT FALSE,
    output_resolution TEXT,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (video_id, destination_account_id)
);

CREATE INDEX IF NOT EXISTS idx_upload_history_status ON upload_history(status);
CREATE INDEX IF NOT EXISTS idx_upload_history_video ON upload_history(video_id);

-- 8. Automation Settings
CREATE TABLE IF NOT EXISTS automation_settings (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    auto_publish_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    manual_approval_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    check_interval_minutes INTEGER NOT NULL DEFAULT 5 CHECK (check_interval_minutes >= 1 AND check_interval_minutes <= 1440),
    duplicate_protection_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    max_retries INTEGER NOT NULL DEFAULT 3 CHECK (max_retries >= 0 AND max_retries <= 10),
    retry_delay_seconds INTEGER NOT NULL DEFAULT 120 CHECK (retry_delay_seconds >= 10),
    preserve_original_quality BOOLEAN NOT NULL DEFAULT TRUE,
    default_caption_template TEXT NOT NULL DEFAULT '{title}\n\n{hashtags}',
    default_hashtags_instagram TEXT NOT NULL DEFAULT '#reels #viral #gaming #shorts #mikey',
    default_hashtags_tiktok TEXT NOT NULL DEFAULT '#fyp #foryou #gaming #viral #shorts',
    default_hashtags_facebook TEXT NOT NULL DEFAULT '#reels #gaming #video #shorts',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Error Logs
CREATE TABLE IF NOT EXISTS error_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'error' CHECK (severity IN ('info', 'warning', 'error', 'critical')),
    video_id UUID REFERENCES videos(id) ON DELETE SET NULL,
    social_account_id UUID REFERENCES social_accounts(id) ON DELETE SET NULL,
    message TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_error_logs_created_at ON error_logs(created_at DESC);

-- 10. Worker State (Persists scheduler state across Render restarts)
CREATE TABLE IF NOT EXISTS worker_state (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    status TEXT NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'running', 'paused', 'error')),
    last_check_at TIMESTAMPTZ,
    next_check_at TIMESTAMPTZ,
    last_heartbeat_at TIMESTAMPTZ,
    last_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed default admin, automation settings, worker state, and initial Mikey accounts/channels
INSERT INTO users (id, email, full_name, role)
VALUES ('00000000-0000-0000-0000-000000000001', 'mikey@mikeyautouploader.local', 'Mikey Admin', 'admin')
ON CONFLICT (email) DO NOTHING;

INSERT INTO automation_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;
INSERT INTO worker_state (id, status) VALUES (1, 'idle') ON CONFLICT (id) DO NOTHING;

-- Seed Social Accounts (disconnected until OAuth is completed)
INSERT INTO social_accounts (id, user_id, platform, account_name, account_handle, account_role, connection_status)
VALUES
    ('10000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000001', 'youtube', 'Mikey FF YouTube', '@MikeyFF', 'source', 'disconnected'),
    ('10000000-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000001', 'instagram', 'Mikey Core Instagram', '@mikeycore', 'destination', 'disconnected'),
    ('10000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000001', 'tiktok', 'Mikey Core TikTok', '@mikeycore', 'destination', 'disconnected'),
    ('10000000-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000001', 'facebook', 'Mikey Core Facebook Page', 'Mikey Core', 'destination', 'disconnected'),
    ('10000000-0000-0000-0000-000000000005', '00000000-0000-0000-0000-000000000001', 'tiktok', 'Mikey Topup Center TikTok (Source)', '@mikeytopupcenter', 'source', 'disconnected'),
    ('10000000-0000-0000-0000-000000000006', '00000000-0000-0000-0000-000000000001', 'instagram', 'Mikey Topup Center Instagram', '@mikeytopupcenter', 'destination', 'disconnected'),
    ('10000000-0000-0000-0000-000000000007', '00000000-0000-0000-0000-000000000001', 'tiktok', 'Mikey Topup Center TikTok (Secondary)', '@mikeytopup2', 'destination', 'disconnected')
ON CONFLICT (id) DO NOTHING;

-- Seed Source Channels
INSERT INTO source_channels (id, social_account_id, name, platform, external_channel_id, shorts_only, is_active)
VALUES
    ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', 'Mikey FF YouTube', 'youtube', 'REPLACE_WITH_MIKEY_FF_CHANNEL_ID', TRUE, TRUE),
    ('20000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000005', 'Mikey Topup Center TikTok', 'tiktok', 'REPLACE_WITH_MIKEY_TOPUP_OPEN_ID', FALSE, TRUE)
ON CONFLICT (platform, external_channel_id) DO NOTHING;

-- Seed Default Distribution Routing
INSERT INTO publishing_destinations (source_channel_id, target_account_id, is_enabled, priority)
VALUES
    -- Source 1: Mikey FF YouTube -> Mikey Core Instagram, TikTok, Facebook Page
    ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000002', TRUE, 1),
    ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000003', TRUE, 2),
    ('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000004', TRUE, 3),
    -- Source 2: Mikey Topup Center TikTok -> Mikey Topup Center Instagram & Secondary TikTok
    ('20000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000006', TRUE, 1),
    ('20000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000007', TRUE, 2)
ON CONFLICT (source_channel_id, target_account_id) DO NOTHING;
