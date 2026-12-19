# API & OAuth Setup Guide

Mikey Auto Uploader uses **official APIs and OAuth 2.0** only—no browser automation or scraping.

## 1. YouTube Data API v3 (Mikey FF YouTube)

1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create a project.
2. Enable **YouTube Data API v3**.
3. Create an **OAuth 2.0 Client ID** (Web application):
   - Authorized redirect URI: `https://<YOUR_RENDER_API>/api/accounts/oauth/youtube/callback`
4. Copy `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and optionally `YOUTUBE_API_KEY` into Render environment variables.
5. In **Settings → Monitored Source Channels**, set the `Mikey FF YouTube` channel ID (e.g. `UC...`).

## 2. TikTok Developer API v2

1. Register an app at [TikTok for Developers](https://developers.tiktok.com/).
2. Enable **Login Kit** and **Content Posting API** (`user.info.basic`, `video.list`, `video.publish`, `video.upload`).
3. Add Redirect URI: `https://<YOUR_RENDER_API>/api/accounts/oauth/tiktok/callback`.
4. Set `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET` in Render.

## 3. Meta Graph API (Instagram Reels & Facebook Pages)

1. Create an app at [Meta for Developers](https://developers.facebook.com/).
2. Add **Facebook Login for Business** and **Instagram Graph API** products.
3. Configure Valid OAuth Redirect URI: `https://<YOUR_RENDER_API>/api/accounts/oauth/instagram/callback` and `.../facebook/callback`.
4. Required permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `publish_video`.
5. Set `META_APP_ID` and `META_APP_SECRET` in Render.

## 4. Authorized Source Media Workflow

Because YouTube Data API and TikTok API do not provide a general raw downloadable video file endpoint, attach your authorized original 1080p/2K/4K MP4 file in the **Videos** page (via direct upload or signed cloud URL) before publishing.
