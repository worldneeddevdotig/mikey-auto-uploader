"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Film,
  Play,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, DashboardStats, SocialAccount } from "@/lib/api";

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [triggering, setTriggering] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setError(null);
      const [s, a] = await Promise.all([api.getDashboardStats(), api.getAccounts()]);
      setStats(s);
      setAccounts(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to backend API");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 30000);
    return () => clearInterval(timer);
  }, []);

  const handleRunNow = async () => {
    setTriggering(true);
    try {
      await api.triggerWorker();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to trigger worker");
    } finally {
      setTriggering(false);
    }
  };

  const formatTime = (iso: string | null) => {
    if (!iso) return "Not scheduled yet";
    return new Date(iso).toLocaleString();
  };

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="flex items-center gap-3 text-zinc-400">
          <RefreshCw className="h-5 w-5 animate-spin text-violet-400" />
          <span>Loading Mikey Auto Uploader telemetry...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Distribution Overview
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            24/7 automated short-form video monitoring and multi-platform publishing.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRunNow}
          disabled={triggering}
          className="btn-primary inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold"
        >
          {triggering ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          {triggering ? "Running Check..." : "Run Check Now"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-950/30 p-4 text-sm text-red-200">
          Backend connection notice: {error}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="glass-card rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Total Detected</span>
            <Film className="h-4 w-4 text-violet-400" />
          </div>
          <p className="mt-3 text-3xl font-bold text-white">{stats?.total_detected ?? 0}</p>
          <p className="mt-1 text-xs text-zinc-500">Shorts &amp; TikTok source videos</p>
        </div>

        <div className="glass-card rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Published</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-3 text-3xl font-bold text-white">{stats?.published_count ?? 0}</p>
          <p className="mt-1 text-xs text-zinc-500">Verified platform deliveries</p>
        </div>

        <div className="glass-card rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Pending Queue</span>
            <Clock className="h-4 w-4 text-blue-400" />
          </div>
          <p className="mt-3 text-3xl font-bold text-white">{stats?.pending_count ?? 0}</p>
          <p className="mt-1 text-xs text-zinc-500">Awaiting media, approval, or upload</p>
        </div>

        <div className="glass-card rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-400">Failed Uploads</span>
            <AlertTriangle className="h-4 w-4 text-rose-400" />
          </div>
          <p className="mt-3 text-3xl font-bold text-white">{stats?.failed_count ?? 0}</p>
          <p className="mt-1 text-xs text-zinc-500">Auto-retry &amp; manual recovery ready</p>
        </div>
      </div>

      {/* Automation Status + Chart */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="glass-card rounded-2xl p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">7-Day Distribution Velocity</h2>
              <p className="text-xs text-zinc-400">Detected vs. published uploads across all destinations</p>
            </div>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats?.daily_stats || []}>
                <defs>
                  <linearGradient id="purpleGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ffffff" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#ffffff" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="blueGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#737373" stopOpacity={0.25} />
                    <stop offset="95%" stopColor="#737373" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#262626" />
                <XAxis dataKey="date" stroke="#737373" fontSize={12} />
                <YAxis stroke="#737373" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0a0a0a",
                    borderColor: "#262626",
                    borderRadius: "6px",
                    color: "#ffffff",
                  }}
                />
                <Area type="monotone" dataKey="detected" stroke="#ffffff" fill="url(#purpleGrad)" strokeWidth={2} name="Detected" />
                <Area type="monotone" dataKey="published" stroke="#a3a3a3" fill="url(#blueGrad)" strokeWidth={2} name="Published" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="glass-card flex flex-col justify-between rounded-2xl p-5">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">Automation Status</h2>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                  stats?.auto_publish_enabled
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                }`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${stats?.auto_publish_enabled ? "bg-emerald-400" : "bg-amber-400"}`} />
                {stats?.auto_publish_enabled ? "Auto-Publish ON" : "Auto-Publish OFF"}
              </span>
            </div>

            <div className="mt-5 space-y-3.5 text-sm">
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-2.5">
                <span className="text-zinc-400">Worker State</span>
                <span className="font-mono text-xs uppercase text-violet-300">{stats?.worker.status || "idle"}</span>
              </div>
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-2.5">
                <span className="text-zinc-400">Approval Mode</span>
                <span className="text-zinc-200">{stats?.manual_approval_enabled ? "Manual Approval" : "Auto-Approved"}</span>
              </div>
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-2.5">
                <span className="text-zinc-400">Last Check</span>
                <span className="text-xs text-zinc-300">{formatTime(stats?.worker.last_check_at || null)}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-400">Next Scheduled Check</span>
                <span className="text-xs text-blue-300">{formatTime(stats?.worker.next_check_at || null)}</span>
              </div>
            </div>
          </div>

          <div className="mt-6 rounded-xl border border-blue-500/25 bg-blue-950/20 p-3 text-xs text-blue-200">
            <div className="flex items-center gap-2 font-medium">
              <ShieldCheck className="h-4 w-4 text-blue-400" />
              <span>Duplicate Protection Active</span>
            </div>
            <p className="mt-1 text-blue-300/80">
              Unique constraints prevent re-uploading the same video to any destination.
            </p>
          </div>
        </div>
      </div>

      {/* Connected Accounts & Recent Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="glass-card rounded-2xl p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Connected Social Accounts</h2>
            <span className="inline-flex items-center gap-1.5 text-xs text-zinc-400">
              <Users className="h-3.5 w-3.5 text-violet-400" />
              {stats?.connected_accounts ?? 0} / {stats?.total_accounts ?? 0} active
            </span>
          </div>
          <div className="space-y-2.5">
            {accounts.map((acc) => (
              <div
                key={acc.id}
                className="flex items-center justify-between rounded-xl border border-zinc-800/80 bg-zinc-950/60 px-3.5 py-2.5"
              >
                <div>
                  <p className="text-sm font-medium text-white">{acc.account_name}</p>
                  <p className="text-xs text-zinc-500">
                    {acc.platform.toUpperCase()} · {acc.account_role}
                  </p>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    acc.connection_status === "connected"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : acc.connection_status === "expired"
                      ? "bg-amber-500/15 text-amber-300"
                      : "bg-zinc-800 text-zinc-400"
                  }`}
                >
                  {acc.connection_status}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="glass-card rounded-2xl p-5">
          <h2 className="mb-4 text-base font-semibold text-white">Recent Upload Activity</h2>
          {stats?.recent_activity && stats.recent_activity.length > 0 ? (
            <div className="space-y-2.5">
              {stats.recent_activity.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between rounded-xl border border-zinc-800/80 bg-zinc-950/60 px-3.5 py-2.5"
                >
                  <div className="min-w-0 pr-3">
                    <p className="truncate text-sm font-medium text-white">
                      {item.destination_name || item.platform}
                    </p>
                    <p className="text-xs text-zinc-500">
                      {new Date(item.created_at).toLocaleString()} {item.output_resolution ? `· ${item.output_resolution}` : ""}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      item.status === "published"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : item.status === "failed"
                        ? "bg-rose-500/15 text-rose-300"
                        : "bg-blue-500/15 text-blue-300"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-zinc-800 text-sm text-zinc-500">
              No uploads recorded yet. Connect accounts and trigger a check to begin.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
