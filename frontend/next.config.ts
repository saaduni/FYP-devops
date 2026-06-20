import type { NextConfig } from "next";
import path from "path";

const nextConfig: NextConfig = {
  output: 'standalone',
  env: {
    NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL,
    NEXT_PUBLIC_WS_URL: process.env.NEXT_PUBLIC_WS_URL,
  },
  images: {
    remotePatterns: [
      {
        protocol: 'https',
        hostname: 'avatars.githubusercontent.com',
      },
    ],
  },
  turbopack: {
    // Pin the workspace root to this directory so Turbopack doesn't
    // walk up and pick up C:\Users\saadq\package-lock.json as the root.
    root: path.resolve(__dirname),
  },
  compiler: {
    // Strip all `console.*` calls from production bundles, keeping only
    // `console.error` and `console.warn`. Development builds are unaffected,
    // so debugging during `next dev` still works as before.
    removeConsole:
      process.env.NODE_ENV === 'production'
        ? { exclude: ['error', 'warn'] }
        : false,
  },
};

export default nextConfig;
