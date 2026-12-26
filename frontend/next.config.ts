import type { NextConfig } from "next";

// All addresses come from the environment (see .env.example); scripts/start.sh passes them on.
const webPort = process.env.DATAMATE_WEB_PORT ?? "3210";
const api = (process.env.DATAMATE_API_URL ?? `http://127.0.0.1:${process.env.DATAMATE_API_PORT ?? "8210"}`).replace(/\/$/, "");
const dev = process.env.NODE_ENV === "development";

// The page may talk to the DataMate API and to nothing else, even if something slipped through.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self' ${new URL(api).origin}${dev ? ` ws://127.0.0.1:${webPort} ws://localhost:${webPort}` : ""}`,
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  devIndicators: false,
  // the browser check builds into its own folder, so it never disturbs a running DataMate
  distDir: process.env.DATAMATE_WEB_DIST ?? ".next",
  poweredByHeader: false,
  env: { NEXT_PUBLIC_API: api },
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: csp },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    },
  ],
};

export default config;
