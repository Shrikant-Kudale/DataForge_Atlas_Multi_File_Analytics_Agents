/** Static export: every page runs in the browser. The analysis engine needs no server; /api/* (AI helper) is a separate Vercel function. */
const nextConfig = {
  output: "export", trailingSlash: true, images: { unoptimized: true }, reactStrictMode: true,
  webpack: (config) => {
    // LangSmith (optional tracing, never used in the browser) mentions Node-only modules; treat them as empty.
    config.resolve.alias = { ...config.resolve.alias, ws: false };
    config.resolve.fallback = { ...config.resolve.fallback, fs: false, net: false, tls: false, child_process: false, "node:fs": false };
    return config;
  },
};
export default nextConfig;
