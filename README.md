# Mikey Auto Uploader

24/7 automated short-form video distribution platform built with **Next.js + Tailwind CSS** (Vercel), **Python FastAPI + Persistent Worker** (Render), **FFmpeg**, and **Supabase PostgreSQL**.

## Architecture

1. **Frontend (`frontend/`)** — Next.js App Router SaaS dashboard (dark theme, pure black canvas, purple & blue accents) deployed on **Vercel**.
2. **Backend API + Persistent Worker (`backend/`)** — FastAPI REST API + 24/7 background polling/publishing worker (`python -m app.worker`) deployed on **Render**.
3. **Database (`supabase/migrations/001_initial_schema.sql`)** — **Supabase PostgreSQL** storing encrypted OAuth tokens, source channels, videos, captions, upload history (with strict `(video_id, destination_account_id)` duplicate protection), automation settings, and error logs.

## Distribution Workflows

- **Source 1 — Mikey FF YouTube (Shorts Only)**: Detects newly published YouTube Shorts (duration <= 60s, ignores long-form videos) and publishes to **Mikey Core Instagram**, **Mikey Core TikTok**, and **Mikey Core Facebook Page**.
- **Source 2 — Mikey Topup Center TikTok**: Detects newly published TikTok videos and publishes to **Mikey Topup Center Instagram** and **Mikey Topup Center TikTok (Secondary)**.

## High-Quality Video Preservation

- Uses `ffprobe` to inspect resolution (1080x1920, 2K, 4K 9:16), FPS, bitrate, and codecs.
- Uses **lossless stream copy** (`-c copy`) whenever the original MP4 is already compliant with the target platform.
- Never upscales low-resolution video, never adds watermarks, and never stretches or crops aspect ratios.

## Local Development

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate  # or source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run the persistent worker in a second terminal:
```bash
cd backend
python -m app.worker
```

Run tests:
```bash
cd backend
pytest -v
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

## Documentation

- [API & OAuth Setup Guide](docs/API_SETUP.md)
- [Supabase, Render & Vercel Deployment Guide](docs/DEPLOYMENT.md)
