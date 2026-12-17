// Build-time settings, fixed in next.config.mjs. On the GitHub Pages build
// (AIRIX_PAGES=1) the site is static: it reads only the bundled snapshot and
// lives under the /airix base path.
export const PAGES = process.env.AIRIX_PAGES === "1";
export const BASE_PATH = process.env.AIRIX_BASE_PATH || "";
export const LIVE_SITE = "https://kabir-sinha.github.io/airix/";
