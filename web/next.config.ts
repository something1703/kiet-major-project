import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Plain HTML/JS/CSS in out/, served by Caddy on the lab server. No Node.js server runs in production.
  // Static export means no dynamic route segments: pages take IDs from the query string (/staff/team?id=...).
  output: "export",
  // /staff/ → out/staff/index.html, which Caddy serves without rewrites.
  trailingSlash: true,
  // The image optimiser needs a server; our images are small and served as they are.
  images: { unoptimized: true },
};

export default nextConfig;
