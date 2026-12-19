"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  KeyRound,
  RefreshCw,
  Unlink,
} from "lucide-react";
import { api, SocialAccount } from "@/lib/api";

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [setupModal, setSetupModal] = useState<{ account: SocialAccount; message: string } | null>(null);
  const [manualId, setManualId] = useState("");
  const [manualHandle, setManualHandle] = useState("");
  const [manualToken, setManualToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const loadAccounts = async () => {
    try {
      const data = await api.getAccounts();
      setAccounts(data);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load accounts");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAccounts();
  }, []);

  const handleConnect = async (acc: SocialAccount) => {
    setNotice(null);
    try {
      const res = await api.getOAuthUrl(acc.id);
      if (res.configured && res.auth_url) {
        window.location.href = res.auth_url;
      } else {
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
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Account Management</h1>
        <p className="mt-1 text-sm text-zinc-400">
          Connect YouTube, TikTok, Instagram, and Facebook Pages using official OAuth 2.0 APIs.
        </p>
      </div>

      {notice && (
        <div className="rounded-xl border border-violet-500/30 bg-violet-950/30 px-4 py-3 text-sm text-violet-200">
          {notice}
        </div>
      )}

      {loading ? (
        <div className="flex h-48 items-center justify-center text-zinc-400">
          <RefreshCw className="mr-2 h-4 w-4 animate-spin text-violet-400" /> Loading accounts...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {accounts.map((acc) => (
            <div key={acc.id} className="glass-card flex flex-col justify-between rounded-2xl p-5">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-block rounded-md bg-violet-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-300">
                      {acc.platform} · {acc.account_role}
                    </span>
                    <h3 className="mt-2 text-base font-semibold text-white">{acc.account_name}</h3>
                    <p className="text-xs text-zinc-400">
                      {acc.account_handle || "No handle set"}
                      {acc.external_account_id ? ` · ID: ${acc.external_account_id}` : ""}
                    </p>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium ${
                      acc.connection_status === "connected"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : acc.connection_status === "expired"
                        ? "bg-amber-500/15 text-amber-300"
                        : "bg-zinc-800 text-zinc-400"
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
                  <div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
                    Token expiring soon ({acc.token_expires_at ? new Date(acc.token_expires_at).toLocaleDateString() : ""}). Refresh or reconnect.
                  </div>
                )}

                {acc.last_error && (
                  <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
                    {acc.last_error}
                  </div>
                )}
              </div>

              <div className="mt-5 flex flex-wrap gap-2 border-t border-zinc-800/80 pt-4">
                <button
                  type="button"
                  onClick={() => handleConnect(acc)}
                  className="btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold"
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
                        className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800 cursor-pointer"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Refresh Token
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDisconnect(acc)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs font-medium text-rose-300 hover:bg-rose-950/50 cursor-pointer"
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

      {/* Connection Setup Modal when OAuth client keys are not yet configured */}
      {setupModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <div className="glass-card w-full max-w-lg rounded-2xl p-6">
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-5 w-5 text-violet-400" />
              <h3 className="text-lg font-bold text-white">
                Connect {setupModal.account.account_name}
              </h3>
            </div>
            <p className="mt-2 rounded-xl border border-amber-500/30 bg-amber-950/25 p-3 text-xs leading-relaxed text-amber-200">
              {setupModal.message}
            </p>
            <p className="mt-3 text-xs text-zinc-400">
              You can also enter your authorized platform ID and developer access token below to test immediately:
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-zinc-300">
                  External Account / Channel / Page ID
                </label>
                <input
                  type="text"
                  value={manualId}
                  onChange={(e) => setManualId(e.target.value)}
                  placeholder="e.g. UC... or IG User ID / Page ID"
                  className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white focus:border-violet-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-300">Handle (optional)</label>
                <input
                  type="text"
                  value={manualHandle}
                  onChange={(e) => setManualHandle(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white focus:border-violet-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-300">
                  Access Token (encrypted at rest)
                </label>
                <input
                  type="password"
                  value={manualToken}
                  onChange={(e) => setManualToken(e.target.value)}
                  placeholder="Paste authorized OAuth access token"
                  className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white focus:border-violet-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSetupModal(null)}
                className="rounded-xl px-4 py-2 text-xs font-medium text-zinc-400 hover:text-white cursor-pointer"
              >
                Close
              </button>
              <button
                type="button"
                onClick={handleSaveManual}
                disabled={!manualId.trim()}
                className="btn-primary rounded-xl px-4 py-2 text-xs font-semibold"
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
