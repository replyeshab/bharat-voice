import type { Metadata } from "next";
import { Analytics } from "@vercel/analytics/next";
import "./globals.css";
import "katex/dist/katex.min.css";
import "./visual-refresh.css";
import "./video-background-fix.css";
import "./premium-pink.css";
import "./product-experience.css";
import "./unified-design-system.css";
import "./workspace-colors.css";
import { AuthProvider } from "@/components/auth-provider";
import { ThemeProvider } from "@/components/theme-provider";

export const metadata: Metadata = {
  title: { default: "BharatVoice — Learn in your language", template: "%s · BharatVoice" },
  description: "A multilingual student workspace for notes, PDFs, study summaries, grounded explanations and video lessons.",
  applicationName: "BharatVoice",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" suppressHydrationWarning><body><ThemeProvider><AuthProvider>{children}</AuthProvider></ThemeProvider><Analytics /></body></html>;
}
