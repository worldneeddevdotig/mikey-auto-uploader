const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN_KEY = "mikey_auth_token";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export interface SocialAccount {
  id: string;
  platform: "youtube" | "tiktok" | "instagram" | "facebook";
  account_name: string;
  account_handle: string | null;
  account_role: "source" | "destination" | "both";
  external_account_id: string | null;
  avatar_url: string | null;
  token_expires_at: string | null;
  token_expiring_soon: boolean;
  connection_status: "connected" | "disconnected" | "expired" | "error" | "pending_setup";
  last_error: string | null;
  updated_at: string;
}

export interface CaptionItem {
  id: string;
  platform: string;
  caption_text: string;
  hashtags: string;
  is_custom: boolean;
}

export interface UploadHistoryItem {
  id: string;
  video_id: string;
  destination_account_id: string;
  destination_name: string | null;
  platform: string;
  status: string;
  platform_post_id: string | null;
  platform_post_url: string | null;
  attempt_count: number;
  max_attempts: number;
  next_retry_at: string | null;
  quality_verified: boolean;
  output_resolution: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface VideoItem {
  id: string;
  source_channel_id: string;
  source_channel_name: string | null;
  platform: string;
  external_video_id: string;
  title: string;
  description: string | null;
  thumbnail_url: string | null;
  source_url: string | null;
  authorized_media_url: string | null;
  has_local_media: boolean;
  duration_seconds: number | null;
  is_short: boolean;
  width: number | null;
  height: number | null;
  fps: number | null;
  bitrate_kbps: number | null;
  video_codec: string | null;
  audio_codec: string | null;
  detected_at: string;
  published_at_source: string | null;
  approval_status: string;
  overall_status: string;
  captions: CaptionItem[];
  uploads: UploadHistoryItem[];
}

export interface AutomationSettings {
  auto_publish_enabled: boolean;
  manual_approval_enabled: boolean;
  check_interval_minutes: number;
  duplicate_protection_enabled: boolean;
  max_retries: number;
  retry_delay_seconds: number;
  preserve_original_quality: boolean;
  default_caption_template: string;
  default_hashtags_instagram: string;
  default_hashtags_tiktok: string;
  default_hashtags_facebook: string;
}

export interface SourceChannel {
  id: string;
  name: string;
  platform: string;
  external_channel_id: string;
  shorts_only: boolean;
  is_active: boolean;
  last_polled_at: string | null;
}

export interface DestinationRoute {
  id: string;
  source_channel_id: string;
  source_channel_name: string;
  target_account_id: string;
  target_account_name: string;
  target_platform: string;
  is_enabled: boolean;
  priority: number;
}

export interface ErrorLogItem {
  id: string;
  source: string;
  severity: string;
  video_id: string | null;
  social_account_id: string | null;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface DashboardStats {
  total_detected: number;
  published_count: number;
  failed_count: number;
  pending_count: number;
  connected_accounts: number;
  total_accounts: number;
  worker: {
    status: string;
    last_check_at: string | null;
    next_check_at: string | null;
    last_heartbeat_at: string | null;
    last_summary: Record<string, unknown>;
  };
  auto_publish_enabled: boolean;
  manual_approval_enabled: boolean;
  recent_activity: UploadHistoryItem[];
  daily_stats: Array<{ date: string; detected: number; published: number; failed: number }>;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `API error ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login: async (email: string, password: string) => {
    const res = await request<{ access_token: string; user: AuthUser }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(res.access_token);
    return res;
  },
  me: () => request<AuthUser>("/api/auth/me"),
  logout: async () => {
    try {
      await request<{ ok: boolean }>("/api/auth/logout", { method: "POST" });
    } finally {
      setStoredToken(null);
    }
  },
  webauthnRegisterOptions: () =>
    request<{
      challenge: string;
      rp: { name: string; id: string };
      user: { id: string; name: string; displayName: string };
      pubKeyCredParams: Array<{ type: string; alg: number }>;
      authenticatorSelection: Record<string, string>;
      timeout: number;
    }>("/api/auth/webauthn/register/options", { method: "POST" }),
  webauthnRegisterVerify: (payload: Record<string, unknown>) =>
    request<{ ok: boolean; credential_id: string }>("/api/auth/webauthn/register/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  webauthnLoginOptions: (email?: string) =>
    request<{
      challenge: string;
      rpId: string;
      allowCredentials: Array<{ type: string; id: string }>;
      timeout: number;
    }>("/api/auth/webauthn/login/options", {
      method: "POST",
      body: JSON.stringify({ email: email || "" }),
    }),
  webauthnLoginVerify: (payload: Record<string, unknown>) =>
    request<{ access_token: string; user: AuthUser }>("/api/auth/webauthn/login/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDashboardStats: () => request<DashboardStats>("/api/dashboard/stats"),
  triggerWorker: () => request<{ status: string; summary: Record<string, unknown> }>("/api/worker/trigger", { method: "POST" }),

  getVideos: (status?: string) =>
    request<VideoItem[]>(`/api/videos${status && status !== "all" ? `?status=${encodeURIComponent(status)}` : ""}`),
  approveVideo: (id: string) => request<VideoItem>(`/api/videos/${id}/approve`, { method: "POST" }),
  rejectVideo: (id: string) => request<VideoItem>(`/api/videos/${id}/reject`, { method: "POST" }),
  publishVideo: (id: string) => request<VideoItem>(`/api/videos/${id}/publish`, { method: "POST" }),
  retryVideo: (id: string) => request<VideoItem>(`/api/videos/${id}/retry`, { method: "POST" }),
  attachMediaUrl: (id: string, authorized_media_url: string) =>
    request<VideoItem>(`/api/videos/${id}/media`, {
      method: "POST",
      body: JSON.stringify({ authorized_media_url }),
    }),
  uploadMediaFile: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<VideoItem>(`/api/videos/${id}/upload-media`, { method: "POST", body: form });
  },
  updateCaption: (id: string, platform: string, caption_text: string, hashtags: string) =>
    request<CaptionItem>(`/api/videos/${id}/captions`, {
      method: "PUT",
      body: JSON.stringify({ platform, caption_text, hashtags }),
    }),

  getAccounts: () => request<SocialAccount[]>("/api/accounts"),
  getOAuthConfigs: () =>
    request<
      Array<{
        platform: "youtube" | "tiktok" | "meta";
        client_id: string;
        has_client_secret: boolean;
        has_api_key: boolean;
        configured: boolean;
      }>
    >("/api/oauth-configs"),
  saveOAuthConfig: (
    platform: "youtube" | "tiktok" | "meta",
    payload: { client_id: string; client_secret?: string; api_key?: string }
  ) =>
    request<{
      platform: string;
      client_id: string;
      has_client_secret: boolean;
      has_api_key: boolean;
      configured: boolean;
    }>(`/api/oauth-configs/${platform}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getOAuthUrl: (id: string) =>
    request<{ configured: boolean; auth_url: string; message: string; platform: string }>(`/api/accounts/${id}/oauth-url`),
  connectManual: (id: string, payload: { external_account_id: string; account_handle?: string; access_token?: string }) =>
    request<SocialAccount>(`/api/accounts/${id}/connect-manual`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  disconnectAccount: (id: string) => request<SocialAccount>(`/api/accounts/${id}/disconnect`, { method: "POST" }),
  refreshAccount: (id: string) => request<SocialAccount>(`/api/accounts/${id}/refresh`, { method: "POST" }),

  getSources: () => request<SourceChannel[]>("/api/sources"),
  updateSource: (id: string, payload: Partial<SourceChannel>) =>
    request<SourceChannel>(`/api/sources/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  getDestinations: () => request<DestinationRoute[]>("/api/destinations"),
  toggleDestination: (source_channel_id: string, target_account_id: string, is_enabled: boolean) =>
    request<DestinationRoute>("/api/destinations", {
      method: "PUT",
      body: JSON.stringify({ source_channel_id, target_account_id, is_enabled }),
    }),

  getSettings: () => request<AutomationSettings>("/api/settings"),
  updateSettings: (payload: Partial<AutomationSettings>) =>
    request<AutomationSettings>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),

  getHistory: () => request<UploadHistoryItem[]>("/api/history"),
  getLogs: () => request<ErrorLogItem[]>("/api/logs"),
};
