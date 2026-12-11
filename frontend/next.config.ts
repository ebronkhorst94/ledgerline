import type { NextConfig } from "next";

const apiUrl = process.env.API_URL ?? "http://localhost:8080";
// /ask runs up to AGENT_MAX_SECONDS; the proxy waits that long plus 30 s for the judge and stream
const agentMaxSeconds = Number(process.env.AGENT_MAX_SECONDS ?? 120);

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/:path*` }];
  },
  experimental: {
    agentFeedback: true,
    // ms; rewrite proxy default is 30 s
    proxyTimeout: (agentMaxSeconds + 30) * 1000,
  },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
