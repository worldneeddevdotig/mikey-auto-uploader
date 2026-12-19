"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Fingerprint } from "lucide-react";
import { api } from "@/lib/api";
import { loginWithFingerprint } from "@/lib/webauthn";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [bioLoading, setBioLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parseError = (err: unknown, fallback: string) => {
    if (err instanceof Error) {
      try {
        const parsed = JSON.parse(err.message);
        if (parsed?.detail) return String(parsed.detail);
      } catch {
        return err.message;
      }
    }
    return fallback;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.login(email, password);
      router.replace("/");
    } catch (err) {
      setError(parseError(err, "Invalid email or password."));
    } finally {
      setLoading(false);
    }
  };

  const handleFingerprintLogin = async () => {
    setError(null);
    setBioLoading(true);
    try {
      await loginWithFingerprint(email.trim() || undefined);
      router.replace("/");
    } catch (err) {
      setError(parseError(err, "Fingerprint sign-in failed."));
    } finally {
      setBioLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-black px-4 py-12 text-white">
      <div className="w-full max-w-sm">
        <div className="mb-8">
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Sign in
          </h1>
          <p className="mt-1 text-sm text-neutral-400">
            Access your distribution console.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 border border-neutral-800 bg-neutral-950 p-6 rounded-md">
          {error && (
            <div className="border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-300 rounded">
              {error}
            </div>
          )}

          <div>
            <label htmlFor="email" className="block text-xs font-medium text-neutral-300">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1.5 w-full rounded border border-neutral-800 bg-black px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="password" className="block text-xs font-medium text-neutral-300">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="mt-1.5 w-full rounded border border-neutral-800 bg-black px-3 py-2 text-sm text-white placeholder-neutral-600 focus:border-white focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={loading || bioLoading}
            className="inline-flex w-full items-center justify-center gap-2 rounded bg-white px-4 py-2.5 text-sm font-semibold text-black transition hover:bg-neutral-200 disabled:opacity-50 cursor-pointer"
          >
            {loading ? "Signing in..." : "Continue"}
            <ArrowRight className="h-4 w-4" />
          </button>

          <div className="relative py-2">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-neutral-800" />
            </div>
            <div className="relative flex justify-center text-[11px] uppercase tracking-wider">
              <span className="bg-neutral-950 px-2 text-neutral-500">or</span>
            </div>
          </div>

          <button
            type="button"
            onClick={handleFingerprintLogin}
            disabled={loading || bioLoading}
            className="inline-flex w-full items-center justify-center gap-2 rounded border border-neutral-700 bg-black px-4 py-2.5 text-sm font-medium text-white transition hover:border-white disabled:opacity-50 cursor-pointer"
          >
            <Fingerprint className="h-4 w-4" />
            {bioLoading ? "Verifying fingerprint..." : "Sign in with Fingerprint"}
          </button>
        </form>
      </div>
    </div>
  );
}
