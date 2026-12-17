// AIRIX_PAGES=1 builds the static GitHub Pages site (out/, under /airix);
// without it, local development and `next start` are unchanged.
const pages = process.env.AIRIX_PAGES === "1";
const basePath = pages ? "/airix" : "";
// The live API for local use (override with NEXT_PUBLIC_API_URL at build
// time); the static site has none and reads only the bundled snapshot.
const apiUrl = pages ? "" : process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  env: { AIRIX_PAGES: pages ? "1" : "", AIRIX_BASE_PATH: basePath, AIRIX_API_URL: apiUrl },
  ...(pages
    ? {
        output: "export",
        basePath,
        trailingSlash: true,
        images: { unoptimized: true },
        productionBrowserSourceMaps: false,
      }
    : {
        // Pages renamed in version 1.2; old links keep working. (The static
        // site has small pages at these paths instead.)
        async redirects() {
          return [
            { source: "/lead-time", destination: "/booking-window", permanent: true },
            { source: "/validation", destination: "/method", permanent: true },
          ];
        },
      }),
};

export default nextConfig;
