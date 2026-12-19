"use client";

import { createContext, useContext, useEffect, useState } from "react";

export type MinimalTheme = "dark" | "obsidian" | "plum" | "air";

export const MINIMAL_THEMES: Array<{
  id: MinimalTheme;
  label: string;
  swatch: string;
  accent: string;
}> = [
  { id: "dark", label: "Dark", swatch: "#252a34", accent: "#00adb5" },
  { id: "obsidian", label: "Obsidian", swatch: "#0b0d11", accent: "#3b82f6" },
  { id: "plum", label: "Plum", swatch: "#241b2f", accent: "#b794f4" },
  { id: "air", label: "Air", swatch: "#f6f8fa", accent: "#0092ca" },
];

interface ThemeContextValue {
  theme: MinimalTheme;
  setTheme: (theme: MinimalTheme) => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "dark",
  setTheme: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<MinimalTheme>("dark");

  useEffect(() => {
    const saved = localStorage.getItem("mikey_theme") as MinimalTheme | null;
    const initial = saved && MINIMAL_THEMES.some((t) => t.id === saved) ? saved : "dark";
    setThemeState(initial);
    document.documentElement.setAttribute("data-theme", initial);
  }, []);

  const setTheme = (next: MinimalTheme) => {
    setThemeState(next);
    localStorage.setItem("mikey_theme", next);
    document.documentElement.setAttribute("data-theme", next);
  };

  return (
    <ThemeContext.Provider value={{ theme, setTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

export function ThemeSwitcher({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = useTheme();

  return (
    <div className={compact ? "flex items-center gap-1.5" : "space-y-2"}>
      {!compact && (
        <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--mm-muted)]">
          Theme (Minimal Mistakes)
        </p>
      )}
      <div className="grid grid-cols-2 gap-1.5">
        {MINIMAL_THEMES.map((item) => {
          const active = theme === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTheme(item.id)}
              className={`flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                active
                  ? "border-[var(--mm-primary)] bg-[var(--mm-surface)] text-[var(--mm-text)]"
                  : "border-[var(--mm-border)] bg-[var(--mm-inset)] text-[var(--mm-muted)] hover:text-[var(--mm-text)]"
              }`}
            >
              <span
                className="h-3 w-3 shrink-0 rounded-full border border-white/20"
                style={{ background: `linear-gradient(135deg, ${item.swatch} 55%, ${item.accent} 55%)` }}
              />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
