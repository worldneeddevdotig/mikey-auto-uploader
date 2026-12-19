"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, AuthUser, getStoredToken, setStoredToken } from "@/lib/api";
import { Sidebar } from "@/components/Sidebar";

export function AuthShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checking, setChecking] = useState(true);

  const isLoginRoute = pathname === "/login";

  useEffect(() => {
    if (isLoginRoute) {
      setChecking(false);
      return;
    }

    const token = getStoredToken();
    if (!token) {
      setChecking(false);
      router.replace("/login");
      return;
    }

    api
      .me()
      .then((u) => {
        setUser(u);
      })
      .catch(() => {
        setStoredToken(null);
        router.replace("/login");
      })
      .finally(() => {
        setChecking(false);
      });
  }, [pathname, isLoginRoute, router]);

  if (isLoginRoute) {
    return <main className="min-h-screen">{children}</main>;
  }

  if (checking || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-[var(--mm-muted)]">
        Verifying session...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <Sidebar user={user} />
      <main className="flex-1 px-4 py-6 sm:px-8 lg:py-8">
        <div className="mx-auto max-w-7xl">{children}</div>
      </main>
    </div>
  );
}
