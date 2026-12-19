"use client";

import { useEffect, useState } from "react";
import { RefreshCw, Save } from "lucide-react";
import { api, AutomationSettings, DestinationRoute, SourceChannel } from "@/lib/api";

export default function SettingsPage() {
  const [settings, setSettings] = useState<AutomationSettings | null>(null);
  const [sources, setSources] = useState<SourceChannel[]>([]);
  const [destinations, setDestinations] = useState<DestinationRoute[]>([]);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = async () => {
    const [s, src, dst] = await Promise.all([
      api.getSettings(),
      api.getSources(),
      api.getDestinations(),
    ]);
    setSettings(s);
    setSources(src);
    setDestinations(dst);
  };

  useEffect(() => {
    loadAll().catch((err) => setNotice(err instanceof Error ? err.message : "Failed to load settings"));
  }, []);

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    setNotice(null);
    try {
      const updated = await api.updateSettings(settings);
      setSettings(updated);
      setNotice("Automation settings saved.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleRoute = async (route: DestinationRoute) => {
    await api.toggleDestination(route.source_channel_id, route.target_account_id, !route.is_enabled);
    await loadAll();
  };

  const handleUpdateChannelId = async (src: SourceChannel, external_channel_id: string) => {
    await api.updateSource(src.id, { external_channel_id });
    setNotice(`Updated channel ID for ${src.name}.`);
    await loadAll();
  };

  if (!settings) {
    return (
      <div className="flex h-48 items-center justify-center text-zinc-400">
        <RefreshCw className="mr-2 h-4 w-4 animate-spin text-violet-400" /> Loading settings...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Automation Settings</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Configure 24/7 polling, approval workflow, quality preservation, captions, and routing.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSave}
          disabled={saving}
          className="btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold"
        >
          <Save className="h-4 w-4" />
          {saving ? "Saving..." : "Save Settings"}
        </button>
      </div>

      {notice && (
        <div className="rounded-xl border border-violet-500/30 bg-violet-950/30 px-4 py-3 text-sm text-violet-200">
          {notice}
        </div>
      )}

      {/* Core Toggles */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="glass-card space-y-4 rounded-2xl p-5">
          <h2 className="text-base font-semibold text-white">Workflow Controls</h2>

          {[
            {
              key: "auto_publish_enabled" as const,
              label: "Automatic Publishing",
              desc: "Publish detected videos automatically without manual intervention.",
            },
            {
              key: "manual_approval_enabled" as const,
              label: "Manual Approval Mode",
              desc: "Require approval in the Videos tab before publishing.",
            },
            {
              key: "duplicate_protection_enabled" as const,
              label: "Duplicate Protection",
              desc: "Never upload the same video twice to the same destination.",
            },
            {
              key: "preserve_original_quality" as const,
              label: "Preserve Original Video Quality",
              desc: "Prefer lossless stream copy & 4K/2K/1080p 9:16 without upscaling.",
            },
          ].map((item) => (
            <label key={item.key} className="flex items-start justify-between gap-4 rounded-xl border border-zinc-800/80 bg-zinc-950/60 p-3.5 cursor-pointer">
              <div>
                <p className="text-sm font-medium text-white">{item.label}</p>
                <p className="text-xs text-zinc-400">{item.desc}</p>
              </div>
              <input
                type="checkbox"
                checked={settings[item.key]}
                onChange={(e) => setSettings({ ...settings, [item.key]: e.target.checked })}
                className="mt-1 h-4 w-4 accent-violet-500 cursor-pointer"
              />
            </label>
          ))}
        </div>

        <div className="glass-card space-y-4 rounded-2xl p-5">
          <h2 className="text-base font-semibold text-white">Schedule &amp; Retry Policy</h2>

          <div>
            <label className="block text-xs font-medium text-zinc-300">Detection Interval (minutes)</label>
            <input
              type="number"
              min={1}
              max={1440}
              value={settings.check_interval_minutes}
              onChange={(e) => setSettings({ ...settings, check_interval_minutes: Number(e.target.value) })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-300">Max Retries on Failure</label>
            <input
              type="number"
              min={0}
              max={10}
              value={settings.max_retries}
              onChange={(e) => setSettings({ ...settings, max_retries: Number(e.target.value) })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-300">Retry Delay (seconds)</label>
            <input
              type="number"
              min={10}
              max={3600}
              value={settings.retry_delay_seconds}
              onChange={(e) => setSettings({ ...settings, retry_delay_seconds: Number(e.target.value) })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-sm text-white"
            />
          </div>
        </div>
      </div>

      {/* Captions & Hashtags */}
      <div className="glass-card space-y-4 rounded-2xl p-5">
        <h2 className="text-base font-semibold text-white">Caption &amp; Hashtag Templates</h2>
        <div>
          <label className="block text-xs font-medium text-zinc-300">
            Default Caption Template (supports {"{title}"}, {"{description}"}, {"{hashtags}"}, {"{source}"})
          </label>
          <textarea
            rows={3}
            value={settings.default_caption_template}
            onChange={(e) => setSettings({ ...settings, default_caption_template: e.target.value })}
            className="mt-1 w-full rounded-xl border border-zinc-700 bg-black p-3 text-sm text-white"
          />
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-zinc-300">Instagram Hashtags</label>
            <input
              type="text"
              value={settings.default_hashtags_instagram}
              onChange={(e) => setSettings({ ...settings, default_hashtags_instagram: e.target.value })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-300">TikTok Hashtags</label>
            <input
              type="text"
              value={settings.default_hashtags_tiktok}
              onChange={(e) => setSettings({ ...settings, default_hashtags_tiktok: e.target.value })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-300">Facebook Hashtags</label>
            <input
              type="text"
              value={settings.default_hashtags_facebook}
              onChange={(e) => setSettings({ ...settings, default_hashtags_facebook: e.target.value })}
              className="mt-1 w-full rounded-xl border border-zinc-700 bg-black px-3 py-2 text-xs text-white"
            />
          </div>
        </div>
      </div>

      {/* Source Channels & Destination Routing */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="glass-card space-y-3 rounded-2xl p-5">
          <h2 className="text-base font-semibold text-white">Monitored Source Channels</h2>
          {sources.map((src) => (
            <div key={src.id} className="rounded-xl border border-zinc-800 bg-zinc-950/60 p-3.5">
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold text-white">{src.name}</p>
                <span className="rounded-md bg-blue-500/15 px-2 py-0.5 text-[10px] font-bold uppercase text-blue-300">
                  {src.platform} {src.shorts_only ? "· Shorts Only" : ""}
                </span>
              </div>
              <div className="mt-2 flex gap-2">
                <input
                  type="text"
                  defaultValue={src.external_channel_id}
                  onBlur={(e) => {
                    if (e.target.value !== src.external_channel_id) {
                      handleUpdateChannelId(src, e.target.value);
                    }
                  }}
                  className="flex-1 rounded-lg border border-zinc-700 bg-black px-2.5 py-1.5 text-xs text-white"
                />
              </div>
            </div>
          ))}
        </div>

        <div className="glass-card space-y-3 rounded-2xl p-5">
          <h2 className="text-base font-semibold text-white">Destination Routing Matrix</h2>
          {destinations.map((route) => (
            <label
              key={route.id}
              className="flex items-center justify-between rounded-xl border border-zinc-800 bg-zinc-950/60 px-3.5 py-2.5 cursor-pointer"
            >
              <div>
                <p className="text-sm font-medium text-white">
                  {route.source_channel_name} → {route.target_account_name}
                </p>
                <p className="text-xs text-zinc-500 uppercase">{route.target_platform}</p>
              </div>
              <input
                type="checkbox"
                checked={route.is_enabled}
                onChange={() => handleToggleRoute(route)}
                className="h-4 w-4 accent-violet-500 cursor-pointer"
              />
            </label>
          ))}
        </div>
      </div>
    </div>
  );
}
