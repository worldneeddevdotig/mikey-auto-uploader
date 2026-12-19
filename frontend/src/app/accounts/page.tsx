"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  KeyRound,
  RefreshCw,
  Save,
  Unlink,
} from "lucide-react";
import { api, SocialAccount } from "@/lib/api";

interface OAuthCfg {
  platform: "youtube" | "tiktok" | "meta";
  client_id: string;
  has_client_secret: boolean;
  has_api_key: boolean;
  configured: boolean;
}

const PLATFORM_LABELS: Record<"youtube" | "tiktok" | "meta", { title: string; idLabel: string; secretLabel: string }> = {
  youtube: { title: "YouTube / Google OAuth", idLabel: "Google Client ID", secretLabel: "Google Client Secret" },
  tiktok: { title: "TikTok Developer OAuth", idLabel: "TikTok Client Key", secretLabel: "TikTok Client Secret" },
  meta: { title: "Meta (Instagram & Facebook)", idLabel: "Meta App ID", secretLabel: "Meta App Secret" },
};

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [configs, setConfigs] = useState<OAuthCfg[]>([]);
  const [showKeys, setShowKeys] = useState(false);
  const [keyForms, setKeyForms] = useState<Record<string, { client_id: string; client_secret: string; api_key: string }>>({
    youtube: { client_id: "", client_secret: "", api_key: "" },
    tiktok: { client_id: "", client_secret: "", api_key: "" },
    meta: { client_id: "", client_secret: "", api_key: "" },
  });
  const [savingPlatform, setSavingPlatform] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [setupModal, setSetupModal] = useState<{ account: SocialAccount; message: string } | null>(null);
  const [manualId, setManualId] = useState("");
  const [manualHandle, setManualHandle] = useState("");
  const [manualToken, setManualToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const loadAccounts = async () => {
    try {
      const [data, cfgs] = await Promise.all([api.getAccounts(), api.getOAuthConfigs()]);
      setAccounts(data);
      setConfigs(cfgs);
      setKeyForms((prev) => {
        const next = { ...prev };
        for (const c of cfgs) {
          next[c.platform] = {
            client_id: c.client_id || prev[c.platform]?.client_id || "",
            client_secret: "",
            api_key: "",
          };
        }
        return next;
      });
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load accounts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAccounts();
  }, []);

  const handleSaveOAuthKeys = async (platform: "youtube" | "tiktok" | "meta") => {
    const form = keyForms[platform];
    setSavingPlatform(platform);
    setNotice(null);
    try {
      await api.saveOAuthConfig(platform, {
        client_id: form.client_id.trim(),
        client_secret: form.client_secret.trim() || undefined,
        api_key: form.api_key.trim() || undefined,
      });
      setNotice(`Saved encrypted ${PLATFORM_LABELS[platform].title} credentials.`);
      await loadAccounts();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to save API keys");
    } finally {
      setSavingPlatform(null);
    }
  };

  const handleConnect = async (acc: SocialAccount) => {
    setNotice(null);
    try {
      const res = await api.getOAuthUrl(acc.id);
      if (res.configured && res.auth_url) {
        window.location.href = res.auth_url;
      } else {
        setShowKeys(true);
        setManualId(acc.external_account_id || "");
        setManualHandle(acc.account_handle || "");
        setManualToken("");
        setSetupModal({ account: acc, message: res.message });
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "OAuth initialization failed");
    }
  };

  const handleSaveManual = async () => {
    if (!setupModal || !manualId.trim()) return;
    try {
      await api.connectManual(setupModal.account.id, {
        external_account_id: manualId.trim(),
        account_handle: manualHandle.trim() || undefined,
        access_token: manualToken.trim() || undefined,
      });
      setSetupModal(null);
      setNotice(`Saved credentials for ${setupModal.account.account_name}.`);
      await loadAccounts();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to save credentials");
    }
  };

  const handleDisconnect = async (acc: SocialAccount) => {
    await api.disconnectAccount(acc.id);
    setNotice(`Disconnected ${acc.account_name}.`);
    await loadAccounts();
  };

  const handleRefresh = async (acc: SocialAccount) => {
    await api.refreshAccount(acc.id);
    setNotice(`Token refresh attempted for ${acc.account_name}.`);
    await loadAccounts();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Account Management</h1>
          <p className="mt-1 text-sm text-neutral-400">
            Save your platform OAuth app keys once, then connect each account via official OAuth 2.0.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowKeys(!showKeys)}
          className="mm-btn-secondary inline-flex items-center gap-2 px-3.5 py-2 text-xs font-semibold"
        >
          <KeyRound className="h-3.5 w-3.5" />
          Platform OAuth App Keys
          {showKeys ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </button>
      </div>

      {notice && (
        <div className="rounded border border-neutral-700 bg-neutral-950 px-4 py-3 text-sm text-neutral-200">
          {notice}
        </div>
      )}

      {/* Platform OAuth App Keys Panel */}
      {showKeys && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {(["youtube", "tiktok", "meta"] as const).map((plat) => {
            const cfg = configs.find((c) => c.platform === plat);
            const meta = PLATFORM_LABELS[plat];
            const form = keyForms[plat];
            return (
              <div key={plat} className="mm-card space-y-3 p-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-white">{meta.title}</h2>
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                      cfg?.configured
                        ? "bg-white text-black"
                        : "border border-neutral-700 text-neutral-400"
                    }`}
                  >
                    {cfg?.configured ? "Configured" : "Not set"}
                  </span>
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-neutral-400">{meta.idLabel}</label>
                  <input
                    type="text"
                    value={form.client_id}
                    onChange={(e) =>
                      setKeyForms({ ...keyForms, [plat]: { ...form, client_id: e.target.value } })
                    }
                    className="mm-input mt-1 w-full px-2.5 py-1.5 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-neutral-400">
                    {meta.secretLabel} {cfg?.has_client_secret ? "(saved — leave blank to keep)" : ""}
                  </label>
                  <input
                    type="password"
                    value={form.client_secret}
                    onChange={(e) =>
                      setKeyForms({ ...keyForms, [plat]: { ...form, client_secret: e.target.value } })
                    }
                    placeholder={cfg?.has_client_secret ? "••••••••" : ""}
                    className="mm-input mt-1 w-full px-2.5 py-1.5 text-xs"
                  />
                </div>

                {plat === "youtube" && (
                  <div>
                    <label className="block text-[11px] font-medium text-neutral-400">
                      YouTube API Key (optional) {cfg?.has_api_key ? "(saved)" : ""}
                    </label>
                    <input
                      type="password"
                      value={form.api_key}
                      onChange={(e) =>
                        setKeyForms({ ...keyForms, [plat]: { ...form, api_key: e.target.value } })
                      }
                      placeholder={cfg?.has_api_key ? "••••••••" : ""}
                      className="mm-input mt-1 w-full px-2.5 py-1.5 text-xs"
                    />
                  </div>
                )}

                <button
                  type="button"
                  disabled={savingPlatform === plat || !form.client_id.trim()}
                  onClick={() => handleSaveOAuthKeys(plat)}
                  className="mm-btn-primary inline-flex w-full items-center justify-center gap-1.5 px-3 py-2 text-xs"
                >
                  <Save className="h-3.5 w-3.5" />
                  {savingPlatform === plat ? "Saving..." : "Save Keys"}
                </button>
              </div>
            );
          })}
        </div>
      )}

      {loading ? (
        <div className="flex h-48 items-center justify-center text-neutral-400">
          <RefreshCw className="mr-2 h-4 w-4 animate-spin" /> Loading accounts...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {accounts.map((acc) => (
            <div key={acc.id} className="mm-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-block rounded border border-neutral-800 bg-neutral-950 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-neutral-300">
                      {acc.platform} · {acc.account_role}
                    </span>
                    <h3 className="mt-2 text-base font-semibold text-white">{acc.account_name}</h3>
                    <p className="text-xs text-neutral-400">
                      {acc.account_handle || "No handle set"}
                      {acc.external_account_id ? ` · ID: ${acc.external_account_id}` : ""}
                    </p>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium ${
                      acc.connection_status === "connected"
                        ? "bg-white text-black"
                        : acc.connection_status === "expired"
                        ? "border border-amber-500/40 text-amber-300"
                        : "border border-neutral-800 text-neutral-400"
                    }`}
                  >
                    {acc.connection_status === "connected" ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    )}
                    {acc.connection_status}
                  </span>
                </div>

                {acc.token_expiring_soon && (
                  <div className="mt-3 rounded border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
                    Token expiring soon ({acc.token_expires_at ? new Date(acc.token_expires_at).toLocaleDateString() : ""}). Refresh or reconnect.
                  </div>
                )}

                {acc.last_error && (
                  <div className="mt-3 rounded border border-red-500/30 bg-red-950/20 px-3 py-2 text-xs text-red-200">
                    {acc.last_error}
                  </div>
                )}
              </div>

              <div className="mt-5 flex flex-wrap gap-2 border-t border-neutral-800 pt-4">
                <button
                  type="button"
                  onClick={() => handleConnect(acc)}
                  className="mm-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  {acc.connection_status === "connected" ? "Reconnect OAuth" : "Connect Account"}
                </button>

                {acc.connection_status === "connected" && (
                  <>
                    {(acc.platform === "youtube" || acc.platform === "tiktok") && (
                      <button
                        type="button"
                        onClick={() => handleRefresh(acc)}
                        className="mm-btn-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Refresh Token
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDisconnect(acc)}
                      className="inline-flex items-center gap-1.5 rounded border border-red-500/30 bg-red-950/20 px-3 py-2 text-xs font-medium text-red-300 hover:bg-red-950/40 cursor-pointer"
                    >
                      <Unlink className="h-3.5 w-3.5" /> Disconnect
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {setupModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
          <div className="mm-card w-full max-w-lg p-6">
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-5 w-5 text-white" />
              <h3 className="text-lg font-bold text-white">
                Connect {setupModal.account.account_name}
              </h3>
            </div>
            <p className="mt-2 rounded border border-neutral-800 bg-black p-3 text-xs leading-relaxed text-neutral-300">
              {setupModal.message}
            </p>
            <p className="mt-3 text-xs text-neutral-400">
              Or paste a direct Account ID + developer access token below:
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-neutral-300">
                  External Account / Channel / Page ID
                </label>
                <input
                  type="text"
                  value={manualId}
                  onChange={(e) => setManualId(e.target.value)}
                  placeholder="e.g. UC... or IG User ID / Page ID"
                  className="mm-input mt-1 w-full px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-neutral-300">Handle (optional)</label>
                <input
                  type="text"
                  value={manualHandle}
                  onChange={(e) => setManualHandle(e.target.value)}
                  className="mm-input mt-1 w-full px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-neutral-300">
                  Access Token (encrypted at rest)
                </label>
                <input
                  type="password"
                  value={manualToken}
                  onChange={(e) => setManualToken(e.target.value)}
                  placeholder="Paste authorized OAuth access token"
                  className="mm-input mt-1 w-full px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSetupModal(null)}
                className="mm-btn-secondary px-4 py-2 text-xs font-medium"
              >
                Close
              </button>
              <button
                type="button"
                onClick={handleSaveManual}
                disabled={!manualId.trim()}
                className="mm-btn-primary px-4 py-2 text-xs"
              >
                Save Credentials
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
