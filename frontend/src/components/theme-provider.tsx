"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
type Theme = "light" | "dark";
const ThemeContext = createContext<{ theme: Theme; toggleTheme: () => void; largeText: boolean; setLargeText: (enabled: boolean) => void } | null>(null);
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");
  const [largeText, setLargeTextState] = useState(false);
  useEffect(() => {
    const saved = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("bv_theme="))?.split("=")[1];
    const preferred = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    const nextTheme: Theme = saved === "dark" || saved === "light" ? saved : preferred;
    setTheme(nextTheme);
    document.documentElement.dataset.theme = nextTheme;
    const savedLargeText = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("bv_large_text="))?.split("=")[1] === "true";
    setLargeTextState(savedLargeText);
    document.documentElement.dataset.largeText = savedLargeText ? "true" : "false";
  }, []);
  const toggleTheme = useCallback(() => {
    setTheme((current) => {
      const next = current === "light" ? "dark" : "light";
      document.documentElement.dataset.theme = next;
      document.cookie = `bv_theme=${next}; Path=/; Max-Age=31536000; SameSite=Lax`;
      return next;
    });
  }, []);
  const setLargeText = useCallback((enabled: boolean) => {
    setLargeTextState(enabled);
    document.documentElement.dataset.largeText = enabled ? "true" : "false";
    document.cookie = `bv_large_text=${enabled}; Path=/; Max-Age=31536000; SameSite=Lax`;
  }, []);
  const value = useMemo(() => ({ theme, toggleTheme, largeText, setLargeText }), [theme, toggleTheme, largeText, setLargeText]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
export function useTheme() { const context = useContext(ThemeContext); if (!context) throw new Error("useTheme must be used within ThemeProvider"); return context; }
