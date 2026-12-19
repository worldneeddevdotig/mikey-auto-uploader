"""Platform-specific caption and hashtag generation."""

from app.models import AutomationSettings, Video


PLATFORM_CHAR_LIMITS = {
    "instagram": 2200,
    "tiktok": 2200,
    "facebook": 63206,
}


def generate_caption_for_platform(
    video: Video,
    platform: str,
    settings: AutomationSettings,
) -> tuple[str, str]:
    """Generate a clean platform-specific caption and hashtag string."""
    hashtags_map = {
        "instagram": settings.default_hashtags_instagram,
        "tiktok": settings.default_hashtags_tiktok,
        "facebook": settings.default_hashtags_facebook,
    }
    hashtags = hashtags_map.get(platform, "").strip()
    template = settings.default_caption_template or "{title}\n\n{hashtags}"

    rendered = template.format(
        title=video.title.strip(),
        description=(video.description or "").strip(),
        hashtags=hashtags,
        source=video.platform.title(),
    ).strip()

    limit = PLATFORM_CHAR_LIMITS.get(platform, 2200)
    if len(rendered) > limit:
        rendered = rendered[: limit - 3].rstrip() + "..."

    return rendered, hashtags
