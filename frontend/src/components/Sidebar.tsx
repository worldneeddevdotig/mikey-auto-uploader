"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import {
  Film,
  Fingerprint,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  Users,
  X,
} from "lucide-react";
import { api, AuthUser } from "@/lib/api";
import { registerFingerprint } from "@/lib/webauthn";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/videos", label: "Videos", icon: Film },
  { href: "/accounts", label: "Accounts", icon: Users },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/history", label: "History & Logs", icon: History },
];

export function Sidebar({ user }: { user: AuthUser | null }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [bioMsg, setBioMsg] = useState<string | null>(null);
  const [enrolling, setEnrolling] = useState(false);

  const handleLogout = async () => {
    await api.logout();
    router.replace("/login");
  };

  const handleEnrollFingerprint = async () => {
    setBioMsg(null);
    setEnrolling(true);
    try {
      await registerFingerprint();
      setBioMsg("Fingerprint passkey registered.");
    } catch (err) {
      setBioMsg(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setEnrolling(false);
    }
  };

  const navContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <div className="mb-6 border-b border-neutral-800 px-2 pb-4 pt-1">
          <p className="text-sm font-bold tracking-tight text-white">MIKEY AUTO</p>
          <p className="text-[11px] uppercase tracking-widest text-neutral-500">Uploader</p>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded px-3 py-2 text-sm font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-white text-black"
                    : "text-neutral-400 hover:bg-neutral-900 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-2 border-t border-neutral-800 pt-3">
        {user && (
          <p className="truncate text-xs text-neutral-500" title={user.email}>
            {user.email}
          </p>
        )}
        {bioMsg && <p className="text-[11px] text-neutral-300">{bioMsg}</p>}
        <button
          type="button"
          onClick={handleEnrollFingerprint}
          disabled={enrolling}
          className="mm-btn-secondary inline-flex w-full items-center justify-center gap-2 px-3 py-1.5 text-xs font-medium"
        >
          <Fingerprint className="h-3.5 w-3.5" />
          {enrolling ? "Enrolling..." : "Register Fingerprint"}
        </button>
        <button
          type="button"
          onClick={handleLogout}
          className="mm-btn-secondary inline-flex w-full items-center justify-center gap-2 px-3 py-1.5 text-xs font-medium"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <>
      <header className="mm-sidebar sticky top-0 z-40 flex items-center justify-between border-b px-4 py-3 lg:hidden">
        <span className="text-sm font-bold tracking-tight text-white">MIKEY AUTO UPLOADER</span>
        <button
          type="button"
          onClick={() => setMobileOpen(!mobileOpen)}
          aria-label="Toggle navigation"
          className="mm-btn-secondary p-2"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="mm-sidebar w-64 border-r">{navContent}</div>
          <div className="flex-1 bg-black/75" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <aside className="mm-sidebar hidden w-64 shrink-0 border-r lg:block">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>
    </>
  );
}
