-- Add encrypted per-platform OAuth app credentials table
CREATE TABLE IF NOT EXISTS oauth_app_configs (
    platform TEXT PRIMARY KEY CHECK (platform IN ('youtube', 'tiktok', 'meta')),
    client_id TEXT NOT NULL DEFAULT '',
    client_secret_encrypted TEXT,
    api_key_encrypted TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
