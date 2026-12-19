"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    app_name: str = "Mikey Auto Uploader API"
    environment: str = "development"
    port: int = 8000
    cors_origins: str = "http://localhost:3000"
    backend_public_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"

    database_url: str = "sqlite:///./mikey_local.db"
    token_encryption_key: str = ""
    api_shared_secret: str = ""
    admin_email: str = "mikey@mikeyautouploader.local"
    admin_password: str = "mikeyadmin"

    media_storage_dir: str = "./media_storage"

    # Google / YouTube
    google_client_id: str = ""
    google_client_secret: str = ""
    youtube_api_key: str = ""

    # TikTok
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""

    # Meta (Instagram & Facebook)
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_graph_version: str = "v21.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def media_path(self) -> Path:
        path = Path(self.media_storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
