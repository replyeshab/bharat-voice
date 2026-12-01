import type { NextConfig } from "next";

// Browser requests go to the Vercel origin. Next.js proxies them to FastAPI,
// which lets the HttpOnly session cookie remain same-site in the browser.
const backendUrl = (process.env.BACKEND_URL ?? "https://bharat-voice.onrender.com").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  experimental: { optimizePackageImports: ["lucide-react"] },
  async headers() {
    return [{
      source: "/reset-password",
      headers: [{ key: "Referrer-Policy", value: "no-referrer" }],
    }];
  },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
