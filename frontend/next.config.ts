import type { NextConfig } from "next";

const config: NextConfig = {
  // API base is read client-side from NEXT_PUBLIC_API_BASE (see app/lib/api.ts).
  reactStrictMode: true,
};

export default config;
