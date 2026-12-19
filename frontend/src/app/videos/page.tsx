"use client";

import { useEffect, useState } from "react";
import {
  Check,
  Film,
  Link2,
  RefreshCw,
  RotateCcw,
  Send,
  Upload,
  X,
} from "lucide-react";
import { api, VideoItem } from "@/lib/api";

export default function VideosPage() {
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [mediaUrlInput, setMediaUrlInput] = useState<Record<string, string>>({});
  const [captionEdits, setCaptionEdits] = useState<Record<string, { platform: string; text: string; hashtags: string }>>({});
  const [editingVideoId, setEditingVideoId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadVideos = async () => {
    try {
      const data = await api.getVideos(statusFilter);
      setVideos(data);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load videos");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadVideos();
  }, [statusFilter]);

  const runAction = async (id: string, fn: () => Promise<unknown>, successMsg: string) => {
    setBusyId(id);
    setNotice(null);
    try {
      await fn();
      setNotice(successMsg);
      await loadVideos();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusyId(null);
    }
  };

  const handleFileUpload = async (id: string, file: File | undefined) => {
    if (!file) return;
    await runAction(id, () => api.uploadMediaFile(id, file), "Authorized source video uploaded and probed.");
  };

  const openCaptionEditor = (v: VideoItem) => {
    const firstCap = v.captions[0] || { platform: "instagram", caption_text: v.title, hashtags: "" };
    setCaptionEdits({
      ...captionEdits,
      [v.id]: {
        platform: firstCap.platform,
        text: firstCap.caption_text,
        hashtags: firstCap.hashtags,
      },
    });
    setEditingVideoId(v.id);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Video Management</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Review detected Shorts &amp; TikTok videos, attach authorized source files, edit captions, and publish.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {["all", "awaiting_media", "awaiting_approval", "pending", "published", "failed"].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-xl px-3 py-1.5 text-xs font-medium transition cursor-pointer ${
                statusFilter === st
                  ? "bg-violet-600 text-white"
                  : "border border-zinc-800 bg-zinc-950 text-zinc-400 hover:text-white"
              }`}
            >
              {st.replace("_", " ")}
            </button>
          ))}
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-violet-500/30 bg-violet-950/30 px-4 py-3 text-sm text-violet-200">
          {notice}
        </div>
      )}

      {loading ? (
        <div className="flex h-48 items-center justify-center text-zinc-400">
          <RefreshCw className="mr-2 h-4 w-4 animate-spin text-violet-400" /> Loading videos...
        </div>
      ) : videos.length === 0 ? (
        <div className="glass-card flex flex-col items-center justify-center rounded-2xl p-12 text-center">
          <Film className="h-10 w-10 text-zinc-600" />
          <h3 className="mt-3 text-base font-semibold text-white">No videos in this view</h3>
          <p className="mt-1 max-w-md text-sm text-zinc-400">
            Once your source channels detect new Shorts or TikTok videos, they will appear here with quality metadata and destination controls.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {videos.map((v) => (
            <div key={v.id} className="glass-card rounded-2xl p-5">
              <div className="flex flex-col gap-5 lg:flex-row">
                {/* Thumbnail */}
                <div className="relative h-44 w-full shrink-0 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950 sm:w-32">
                  {v.thumbnail_url ? (
                    <img src={v.thumbnail_url} alt={v.title} className="h-full w-full object-cover" />
                  ) : (
                    <div className="flex h-full items-center justify-center text-zinc-600">
                      <Film className="h-8 w-8" />
                    </div>
                  )}
                  <span className="absolute bottom-2 left-2 rounded-md bg-black/80 px-2 py-0.5 text-[10px] font-semibold uppercase text-violet-300">
                    {v.platform}
                  </span>
                </div>

                {/* Details */}
                <div className="flex-1 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="text-base font-semibold text-white">{v.title}</h3>
                      <p className="mt-0.5 text-xs text-zinc-400">
                        Source: <span className="text-zinc-200">{v.source_channel_name || v.platform}</span> · Detected{" "}
                        {new Date(v.detected_at).toLocaleString()}
                        {v.width && v.height ? ` · ${v.width}x${v.height}` : ""}
                        {v.fps ? ` @ ${v.fps}fps` : ""}
                      </p>
                    </div>
                    <span className="rounded-full border border-violet-500/30 bg-violet-500/15 px-3 py-1 text-xs font-medium text-violet-200">
                      {v.overall_status.replace("_", " ")}
                    </span>
                  </div>

                  {/* Destination Statuses */}
                  {v.uploads.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {v.uploads.map((u) => (
                        <span
                          key={u.id}
                          className={`rounded-lg border px-2.5 py-1 text-xs ${
                            u.status === "published"
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : u.status === "failed"
                              ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                              : "border-zinc-700 bg-zinc-900 text-zinc-300"
                          }`}
                        >
                          {u.destination_name || u.platform}: {u.status}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Authorized Media Attachment */}
                  {!v.has_local_media && !v.authorized_media_url && (
                    <div className="flex flex-col gap-2 rounded-xl border border-amber-500/25 bg-amber-950/20 p-3 sm:flex-row sm:items-center">
                      <span className="text-xs text-amber-200">
                        Attach authorized original video file or URL:
                      </span>
                      <div className="flex flex-1 flex-wrap items-center gap-2">
                        <input
                          type="url"
                          placeholder="https://storage.../original-4k.mp4"
                          value={mediaUrlInput[v.id] || ""}
                          onChange={(e) => setMediaUrlInput({ ...mediaUrlInput, [v.id]: e.target.value })}
                          className="min-w-[200px] flex-1 rounded-lg border border-zinc-700 bg-black px-3 py-1.5 text-xs text-white focus:border-violet-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={!mediaUrlInput[v.id] || busyId === v.id}
                          onClick={() =>
                            runAction(v.id, () => api.attachMediaUrl(v.id, mediaUrlInput[v.id]), "Authorized media URL attached.")
                          }
                          className="inline-flex items-center gap-1 rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-700 cursor-pointer"
                        >
                          <Link2 className="h-3.5 w-3.5" /> Save URL
                        </button>
                        <label className="inline-flex items-center gap-1 rounded-lg bg-violet-600/25 px-3 py-1.5 text-xs font-medium text-violet-200 hover:bg-violet-600/40 cursor-pointer">
                          <Upload className="h-3.5 w-3.5" /> Upload MP4
                          <input
                            type="file"
                            accept="video/mp4,video/quicktime,video/*"
                            className="hidden"
                            onChange={(e) => handleFileUpload(v.id, e.target.files?.[0])}
                          />
                        </label>
                      </div>
                    </div>
                  )}

                  {/* Actions */}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {v.approval_status === "pending" && (
                      <>
                        <button
                          type="button"
                          disabled={busyId === v.id}
                          onClick={() => runAction(v.id, () => api.approveVideo(v.id), "Video approved.")}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600/20 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-600/30 cursor-pointer"
                        >
                          <Check className="h-3.5 w-3.5" /> Approve
                        </button>
                        <button
                          type="button"
                          disabled={busyId === v.id}
                          onClick={() => runAction(v.id, () => api.rejectVideo(v.id), "Video rejected.")}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600/20 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-600/30 cursor-pointer"
                        >
                          <X className="h-3.5 w-3.5" /> Reject
                        </button>
                      </>
                    )}

                    <button
                      type="button"
                      disabled={busyId === v.id}
                      onClick={() => runAction(v.id, () => api.publishVideo(v.id), "Manual publish triggered.")}
                      className="btn-primary inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-semibold"
                    >
                      <Send className="h-3.5 w-3.5" /> Manual Publish
                    </button>

                    <button
                      type="button"
                      disabled={busyId === v.id}
                      onClick={() => runAction(v.id, () => api.retryVideo(v.id), "Retry triggered.")}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 cursor-pointer"
                    >
                      <RotateCcw className="h-3.5 w-3.5" /> Retry
                    </button>

                    <button
                      type="button"
                      onClick={() => openCaptionEditor(v)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 cursor-pointer"
                    >
                      Edit Captions
                    </button>
                  </div>

                  {/* Inline Caption Editor */}
                  {editingVideoId === v.id && captionEdits[v.id] && (
                    <div className="mt-3 space-y-2 rounded-xl border border-zinc-800 bg-black/80 p-3.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-violet-300">Platform Caption Editor</span>
                        <select
                          value={captionEdits[v.id].platform}
                          onChange={(e) => {
                            const plat = e.target.value;
                            const found = v.captions.find((c) => c.platform === plat);
                            setCaptionEdits({
                              ...captionEdits,
                              [v.id]: {
                                platform: plat,
                                text: found ? found.caption_text : v.title,
                                hashtags: found ? found.hashtags : "",
                              },
                            });
                          }}
                          className="rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-white"
                        >
                          <option value="instagram">Instagram</option>
                          <option value="tiktok">TikTok</option>
                          <option value="facebook">Facebook</option>
                        </select>
                      </div>
                      <textarea
                        rows={3}
                        value={captionEdits[v.id].text}
                        onChange={(e) =>
                          setCaptionEdits({
                            ...captionEdits,
                            [v.id]: { ...captionEdits[v.id], text: e.target.value },
                          })
                        }
                        className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2 text-xs text-white focus:border-violet-500 focus:outline-none"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEditingVideoId(null)}
                          className="rounded-lg px-3 py-1 text-xs text-zinc-400 hover:text-white cursor-pointer"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            runAction(
                              v.id,
                              () =>
                                api.updateCaption(
                                  v.id,
                                  captionEdits[v.id].platform,
                                  captionEdits[v.id].text,
                                  captionEdits[v.id].hashtags
                                ),
                              "Caption saved."
                            ).then(() => setEditingVideoId(null))
                          }
                          className="btn-primary rounded-lg px-3 py-1 text-xs font-semibold"
                        >
                          Save Caption
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
