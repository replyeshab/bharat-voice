import type { Metadata } from "next";
import { Analytics } from "@vercel/analytics/next";
import "./globals.css";
import "./visual-refresh.css";
import "./video-background-fix.css";
import "./premium-pink.css";
import "./product-experience.css";
import { AuthProvider } from "@/components/auth-provider";
import { ThemeProvider } from "@/components/theme-provider";

export const metadata: Metadata = {
  title: { default: "Bharat Voice — News, in your language", template: "%s · Bharat Voice" },
  description: "A more accessible way to scan, understand and listen to regional news across India's languages.",
  applicationName: "Bharat Voice",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" suppressHydrationWarning><body><ThemeProvider><AuthProvider>{children}</AuthProvider></ThemeProvider><Analytics /></body></html>;
}
