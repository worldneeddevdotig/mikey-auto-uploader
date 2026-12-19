# Deployment Guide (Supabase + Render + Vercel)

## Step 1: Supabase Database

1. Create a new project on [Supabase](https://supabase.com/).
2. Open **SQL Editor** and run `supabase/migrations/001_initial_schema.sql`.
3. Copy your **Connection String** (Transaction/Session pooler or direct URI) from **Project Settings → Database**.
4. Format as `postgresql+psycopg://postgres:[PASSWORD]@db.[PROJECT_REF].supabase.co:5432/postgres?sslmode=require`.

## Step 2: Render (Backend API + 24/7 Persistent Worker)

1. Push this repository to GitHub.
2. In [Render](https://render.com/), click **New → Blueprint** and select the repo (`render.yaml` is pre-configured).
3. Render will create two services:
   - `mikey-auto-uploader-api` (FastAPI web service)
   - `mikey-auto-uploader-worker` (24/7 persistent background worker)
4. Generate a Fernet encryption key locally:
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
5. Fill in the environment variables (`DATABASE_URL`, `TOKEN_ENCRYPTION_KEY`, `CORS_ORIGINS`, `BACKEND_PUBLIC_URL`, `FRONTEND_URL`, and OAuth keys) on both Render services.
6. Note: Ensure `ffmpeg` is available on Render (Render's native Python environment or a Dockerfile with `apt-get install -y ffmpeg` if transcoding is needed).

## Step 3: Vercel (Next.js Dashboard)

1. Import the repository in [Vercel](https://vercel.com/).
2. Set **Root Directory** to `frontend`.
3. Add environment variable:
   - `NEXT_PUBLIC_API_URL=https://mikey-auto-uploader-api.onrender.com`
4. Deploy. Update `CORS_ORIGINS` and `FRONTEND_URL` in Render to match your Vercel domain.
