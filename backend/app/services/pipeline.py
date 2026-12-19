"""Core video monitoring, quality preservation, and distribution pipeline."""

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AutomationSettings,
    Caption,
    ErrorLog,
    PublishingDestination,
    SocialAccount,
    SourceChannel,
    UploadHistory,
    Video,
)
from app.services.caption_generator import generate_caption_for_platform
from app.services.meta_service import publish_reel_to_instagram, publish_video_to_facebook_page
from app.services.tiktok_service import fetch_recent_tiktok_videos, publish_video_to_tiktok
from app.services.video_processor import prepare_video_for_platform, probe_video
from app.services.youtube_monitor import fetch_recent_youtube_shorts

logger = logging.getLogger("mikey.pipeline")


def _log_error(
    db: Session,
    source: str,
    message: str,
    severity: str = "error",
    video_id: Optional[str] = None,
    social_account_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        ErrorLog(
            source=source,
            severity=severity,
            video_id=video_id,
            social_account_id=social_account_id,
            message=message,
            details=details or {},
        )
    )


def ensure_default_captions(db: Session, video: Video, settings: AutomationSettings) -> None:
    """Create default platform-specific captions if not already present."""
    for platform in ("instagram", "tiktok", "facebook"):
        existing = (
            db.query(Caption)
            .filter_by(video_id=video.id, platform=platform)
            .first()
        )
        if not existing:
            text, hashtags = generate_caption_for_platform(video, platform, settings)
            db.add(
                Caption(
                    video_id=video.id,
                    platform=platform,
                    caption_text=text,
                    hashtags=hashtags,
                    is_custom=False,
                )
            )


def _get_caption_for_platform(db: Session, video: Video, platform: str, settings: AutomationSettings) -> str:
    cap = db.query(Caption).filter_by(video_id=video.id, platform=platform).first()
    if cap:
        return cap.caption_text
    text, _ = generate_caption_for_platform(video, platform, settings)
    return text


async def _ensure_local_media(video: Video) -> Path:
    """Return local media Path, downloading from authorized_media_url if needed."""
    if video.local_media_path and Path(video.local_media_path).exists():
        return Path(video.local_media_path)

    if not video.authorized_media_url:
        raise RuntimeError("No authorized source media file or URL attached to this video")

    settings = get_settings()
    dest_dir = settings.media_path / "sources"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{video.id}.mp4"

    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        resp = await client.get(video.authorized_media_url)
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to download authorized media ({resp.status_code})")
        dest_path.write_bytes(resp.content)

    video.local_media_path = str(dest_path)
    return dest_path


def ingest_detected_video(
    db: Session,
    source: SourceChannel,
    item: Dict[str, Any],
    settings: AutomationSettings,
) -> Optional[Video]:
    """Persist a newly detected video if not already recorded."""
    if source.platform == "youtube" and source.shorts_only and not item.get("is_short", False):
        return None

    existing = (
        db.query(Video)
        .filter_by(platform=source.platform, external_video_id=item["external_video_id"])
        .first()
    )
    if existing:
        return None

    published_at = None
    if item.get("published_at"):
        try:
            published_at = datetime.fromisoformat(str(item["published_at"]).replace("Z", "+00:00"))
        except ValueError:
            published_at = None

    has_media = bool(item.get("authorized_media_url") or item.get("local_media_path"))
    if not has_media:
        overall_status = "awaiting_media"
        approval_status = "pending" if settings.manual_approval_enabled else "auto_approved"
    elif settings.manual_approval_enabled:
        overall_status = "awaiting_approval"
        approval_status = "pending"
    else:
        overall_status = "pending"
        approval_status = "auto_approved"

    video = Video(
        source_channel_id=source.id,
        platform=source.platform,
        external_video_id=item["external_video_id"],
        title=item["title"],
        description=item.get("description", ""),
        thumbnail_url=item.get("thumbnail_url"),
        source_url=item.get("source_url"),
        authorized_media_url=item.get("authorized_media_url"),
        local_media_path=item.get("local_media_path"),
        duration_seconds=item.get("duration_seconds"),
        is_short=bool(item.get("is_short", True)),
        width=item.get("width"),
        height=item.get("height"),
        published_at_source=published_at,
        approval_status=approval_status,
        overall_status=overall_status,
    )
    db.add(video)
    db.flush()

    ensure_default_captions(db, video, settings)
    return video


async def poll_source_channels(db: Session) -> Dict[str, Any]:
    """Poll all active source channels for new Shorts / TikTok videos."""
    settings = db.get(AutomationSettings, 1) or AutomationSettings(id=1)
    sources = db.query(SourceChannel).filter_by(is_active=True).all()
    summary: Dict[str, Any] = {"polled": 0, "new_videos": 0, "errors": []}

    for source in sources:
        summary["polled"] += 1
        try:
            items: List[Dict[str, Any]] = []
            if source.platform == "youtube":
                if not source.external_channel_id or source.external_channel_id.startswith("REPLACE_"):
                    continue
                items = await fetch_recent_youtube_shorts(
                    channel_id=source.external_channel_id,
                    account=source.social_account,
                )
            elif source.platform == "tiktok":
                if not source.social_account or source.social_account.connection_status != "connected":
                    continue
                items = await fetch_recent_tiktok_videos(account=source.social_account)

            for item in items:
                created = ingest_detected_video(db, source, item, settings)
                if created:
                    summary["new_videos"] += 1

            source.last_polled_at = datetime.now(timezone.utc)
        except Exception as exc:
            msg = f"Polling failed for {source.name}: {exc}"
            logger.warning(msg)
            summary["errors"].append(msg)
            _log_error(
                db,
                source=f"poll:{source.platform}",
                message=msg,
                social_account_id=source.social_account_id,
            )

    db.commit()
    return summary


async def publish_video_to_destinations(
    db: Session,
    video: Video,
    force_manual: bool = False,
) -> List[UploadHistory]:
    """Publish a video to all enabled destination accounts with strict duplicate protection."""
    settings = db.get(AutomationSettings, 1) or AutomationSettings(id=1)

    if not force_manual and settings.manual_approval_enabled and video.approval_status not in ("approved", "auto_approved"):
        video.overall_status = "awaiting_approval"
        db.commit()
        return []

    destinations = (
        db.query(PublishingDestination)
        .filter_by(source_channel_id=video.source_channel_id, is_enabled=True)
        .order_by(PublishingDestination.priority.asc())
        .all()
    )
    if not destinations:
        return []

    try:
        raw_path = await _ensure_local_media(video)
        probe = probe_video(raw_path)
        video.width = probe.width
        video.height = probe.height
        video.fps = probe.fps
        video.bitrate_kbps = probe.bitrate_kbps
        video.video_codec = probe.video_codec
        video.audio_codec = probe.audio_codec
        video.file_size_bytes = probe.file_size_bytes
    except Exception as exc:
        video.overall_status = "awaiting_media" if "No authorized source media" in str(exc) else "failed"
        _log_error(db, source="media_prepare", message=str(exc), video_id=video.id)
        db.commit()
        return []

    video.overall_status = "publishing"
    db.commit()

    results: List[UploadHistory] = []
    processed_dir = get_settings().media_path / "processed" / video.id

    for dest in destinations:
        target: SocialAccount = dest.target_account
        upload = (
            db.query(UploadHistory)
            .filter_by(video_id=video.id, destination_account_id=target.id)
            .first()
        )

        # Strict duplicate protection: never upload twice to the same destination
        if upload and upload.status == "published" and settings.duplicate_protection_enabled:
            results.append(upload)
            continue

        if not upload:
            upload = UploadHistory(
                video_id=video.id,
                destination_account_id=target.id,
                platform=target.platform,
                status="pending",
                max_attempts=settings.max_retries,
            )
            db.add(upload)
            db.flush()

        if upload.attempt_count >= settings.max_retries and not force_manual:
            results.append(upload)
            continue

        upload.status = "processing"
        upload.attempt_count += 1
        upload.started_at = datetime.now(timezone.utc)
        upload.error_message = None
        db.commit()

        try:
            if target.connection_status != "connected":
                raise RuntimeError(f"Destination account '{target.account_name}' is not connected ({target.connection_status})")

            prepared_path, out_probe = prepare_video_for_platform(
                raw_path,
                processed_dir,
                target.platform,
                preserve_original_quality=settings.preserve_original_quality,
            )
            caption = _get_caption_for_platform(db, video, target.platform, settings)

            upload.status = "uploading"
            db.commit()

            if target.platform == "tiktok":
                pub_res = await publish_video_to_tiktok(target, prepared_path, caption)
            elif target.platform == "facebook":
                pub_res = await publish_video_to_facebook_page(target, prepared_path, caption)
            elif target.platform == "instagram":
                public_url = video.authorized_media_url or f"{get_settings().backend_public_url.rstrip('/')}/api/media/{video.id}/{prepared_path.name}"
                pub_res = await publish_reel_to_instagram(target, public_url, caption)
            else:
                raise RuntimeError(f"Unsupported destination platform: {target.platform}")

            upload.status = "published"
            upload.platform_post_id = pub_res.get("platform_post_id")
            upload.platform_post_url = pub_res.get("platform_post_url")
            upload.quality_verified = True
            upload.output_resolution = out_probe.resolution_label
            upload.completed_at = datetime.now(timezone.utc)
            upload.next_retry_at = None
        except Exception as exc:
            err_msg = str(exc)
            upload.status = "failed"
            upload.error_message = err_msg
            if upload.attempt_count < settings.max_retries:
                upload.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=settings.retry_delay_seconds)
            _log_error(
                db,
                source=f"publish:{target.platform}",
                message=err_msg,
                video_id=video.id,
                social_account_id=target.id,
            )

        db.commit()
        results.append(upload)

    # Update overall video status based on destination results
    statuses = [r.status for r in results]
    if statuses and all(s == "published" for s in statuses):
        video.overall_status = "published"
    elif any(s == "published" for s in statuses):
        video.overall_status = "partial"
    elif any(s == "failed" for s in statuses):
        video.overall_status = "failed"
    db.commit()
    return results


async def run_automation_cycle(db: Session) -> Dict[str, Any]:
    """Run one complete monitoring + auto-publishing + retry cycle."""
    settings = db.get(AutomationSettings, 1) or AutomationSettings(id=1)
    poll_summary = await poll_source_channels(db)
    published_videos = 0

    if settings.auto_publish_enabled:
        ready_videos = (
            db.query(Video)
            .filter(Video.overall_status.in_(["pending", "partial"]))
            .all()
        )
        for vid in ready_videos:
            if settings.manual_approval_enabled and vid.approval_status not in ("approved", "auto_approved"):
                continue
            if not vid.local_media_path and not vid.authorized_media_url:
                vid.overall_status = "awaiting_media"
                continue
            await publish_video_to_destinations(db, vid, force_manual=False)
            published_videos += 1

    # Process due retries
    now = datetime.now(timezone.utc)
    due_retries = (
        db.query(UploadHistory)
        .filter(
            UploadHistory.status == "failed",
            UploadHistory.next_retry_at.isnot(None),
            UploadHistory.next_retry_at <= now,
        )
        .all()
    )
    retried_videos = set()
    for uh in due_retries:
        if uh.attempt_count < settings.max_retries and uh.video_id not in retried_videos:
            retried_videos.add(uh.video_id)
            vid = db.get(Video, uh.video_id)
            if vid and (vid.local_media_path or vid.authorized_media_url):
                await publish_video_to_destinations(db, vid, force_manual=False)

    db.commit()
    return {
        "poll": poll_summary,
        "processed_videos": published_videos,
        "retried_videos": len(retried_videos),
    }
