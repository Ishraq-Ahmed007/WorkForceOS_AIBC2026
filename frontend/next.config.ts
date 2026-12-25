import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // The local AI can need up to a minute to read a message; the default is 30 seconds.
    proxyTimeout: 150_000,
    // Every page waits for the login check (done in the browser by the app shell)
    // before it shows, so no page can be "instant" by design. Validate only pages
    // that opt in with `export const instant = true`.
    instantInsights: { validationLevel: "manual-warning" },
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // The browser talks to the API through this app (same origin), so the login
  // cookie never has to cross sites. API_URL is where the FastAPI server runs.
  rewrites() {
    const api = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  // Basic security headers for every page. (A strict Content-Security-Policy is
  // not set yet: Next.js needs inline scripts; see docs/SECURITY_REVIEW.md.)
  headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
