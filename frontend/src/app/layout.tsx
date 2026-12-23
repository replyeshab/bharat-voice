import type { Metadata } from "next";
import "./globals.css";
import "katex/dist/katex.min.css";
import "./visual-refresh.css";
import "./video-background-fix.css";
import "./premium-pink.css";
import "./product-experience.css";
import "./unified-design-system.css";
import "./workspace-colors.css";
import "./dashboard-editorial.css";
import "./motion-effects.css";
import "./landing-editorial.css";
import { AuthProvider } from "@/components/auth-provider";
import { ThemeProvider } from "@/components/theme-provider";

export const metadata: Metadata = {
  title: { default: "BharatVoice — News in your language", template: "%s · BharatVoice" },
  description: "A multilingual newspaper intelligence workspace for grounded summaries, translation and accessible reading.",
  applicationName: "BharatVoice",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" suppressHydrationWarning><body><ThemeProvider><AuthProvider>{children}</AuthProvider></ThemeProvider></body></html>;
}
