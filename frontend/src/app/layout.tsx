import type { Metadata } from "next";
import "./globals.css";
import { AuthShell } from "@/components/AuthShell";

export const metadata: Metadata = {
  title: "Mikey Auto Uploader — 24/7 Social Media Distribution",
  description: "Automated high-quality short-form video distribution across YouTube Shorts, TikTok, Instagram Reels, and Facebook Pages.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <body className="antialiased" suppressHydrationWarning>
        <AuthShell>{children}</AuthShell>
      </body>
    </html>
  );
}
