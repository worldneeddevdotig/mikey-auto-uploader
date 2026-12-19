"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, History, RefreshCw } from "lucide-react";
import { api, ErrorLogItem, UploadHistoryItem } from "@/lib/api";

export default function HistoryPage() {
  const [tab, setTab] = useState<"history" | "logs">("history");
  const [history, setHistory] = useState<UploadHistoryItem[]>([]);
  const [logs, setLogs] = useState<ErrorLogItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.getHistory(), api.getLogs()])
      .then(([h, l]) => {
        setHistory(h);
        setLogs(l);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Upload History &amp; Error Logs</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Complete audit trail of platform deliveries, quality verification, and error diagnostics.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("history")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer ${
              tab === "history" ? "bg-violet-600 text-white" : "border border-zinc-800 bg-zinc-950 text-zinc-400"
            }`}
          >
            <History className="h-3.5 w-3.5" /> Upload History ({history.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("logs")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold cursor-pointer ${
              tab === "logs" ? "bg-violet-600 text-white" : "border border-zinc-800 bg-zinc-950 text-zinc-400"
            }`}
          >
            <AlertCircle className="h-3.5 w-3.5" /> Error Logs ({logs.length})
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex h-48 items-center justify-center text-zinc-400">
          <RefreshCw className="mr-2 h-4 w-4 animate-spin text-violet-400" /> Loading records...
        </div>
      ) : tab === "history" ? (
        <div className="glass-card overflow-x-auto rounded-2xl p-4">
          {history.length === 0 ? (
            <p className="py-12 text-center text-sm text-zinc-500">No upload attempts recorded yet.</p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-zinc-800 text-zinc-400">
                <tr>
                  <th className="py-3 pr-4">Destination</th>
                  <th className="py-3 pr-4">Platform</th>
                  <th className="py-3 pr-4">Status</th>
                  <th className="py-3 pr-4">Quality</th>
                  <th className="py-3 pr-4">Attempts</th>
                  <th className="py-3 pr-4">Timestamp</th>
                  <th className="py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-900">
                {history.map((item) => (
                  <tr key={item.id} className="text-zinc-300">
                    <td className="py-3 pr-4 font-medium text-white">{item.destination_name || item.destination_account_id}</td>
                    <td className="py-3 pr-4 uppercase">{item.platform}</td>
                    <td className="py-3 pr-4">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          item.status === "published"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : item.status === "failed"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-blue-500/15 text-blue-300"
                        }`}
                      >
                        {item.status === "published" && <CheckCircle2 className="h-3 w-3" />}
                        {item.status}
                      </span>
                    </td>
                    <td className="py-3 pr-4">{item.output_resolution || "—"}</td>
                    <td className="py-3 pr-4">
                      {item.attempt_count}/{item.max_attempts}
                    </td>
                    <td className="py-3 pr-4">{new Date(item.created_at).toLocaleString()}</td>
                    <td className="py-3 text-rose-300">{item.error_message || item.platform_post_id || "OK"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {logs.length === 0 ? (
            <div className="glass-card rounded-2xl p-12 text-center text-sm text-zinc-500">
              No errors logged.
            </div>
          ) : (
            logs.map((log) => (
              <div key={log.id} className="glass-card rounded-xl p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono font-semibold text-rose-300">{log.source}</span>
                  <span className="text-zinc-500">{new Date(log.created_at).toLocaleString()}</span>
                </div>
                <p className="mt-1.5 text-sm text-zinc-200">{log.message}</p>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
