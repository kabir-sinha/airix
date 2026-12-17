import { BASE_PATH, PAGES } from "@/lib/site";

// The API base URL, fixed at build time in next.config.mjs (override it with
// NEXT_PUBLIC_API_URL). The static GitHub Pages build has no API and reads
// only the snapshot.
export const API_URL = process.env.AIRIX_API_URL;
const SNAPSHOT_URL = `${BASE_PATH}/snapshot`;

let usingSnapshot = PAGES;
const listeners = new Set();

/** Calls `listener(true)` once any response on the page came from the published snapshot. */
export function onSnapshotChange(listener) {
  listeners.add(listener);
  listener(usingSnapshot);
  return () => listeners.delete(listener);
}

/**
 * File name of an API path in the published snapshot (public/snapshot/), the
 * same rule as backend/export_snapshot.py: "/api/routes/DEL-BOM" ->
 * "routes-DEL-BOM.json", "/api/index/history?freq=weekly" -> "index-history-weekly.json",
 * "/api/download/series?freq=daily&format=csv" -> "download-series-daily.csv".
 */
export function snapshotName(path) {
  const [route, query = ""] = path.replace(/^\/api\//, "").split("?");
  const params = new URLSearchParams(query);
  const freq = params.get("freq");
  return `${route.replaceAll("/", "-")}${freq ? `-${freq}` : ""}.${params.get("format") || "json"}`;
}

/** Link to a download (series or routes, by frequency, csv or json): the live API, or the snapshot copy. */
export function downloadHref(dataset, freq, format, fromSnapshot) {
  const path = `/api/download/${dataset}?freq=${freq}&format=${format}`;
  return PAGES || fromSnapshot ? `${SNAPSHOT_URL}/${snapshotName(path)}` : `${API_URL}${path}`;
}

/**
 * Fetches an API path and returns its JSON. When the live API cannot be
 * reached (or fails with a server error), the response comes from the latest
 * published snapshot instead. A client error, such as an unknown route, is thrown.
 */
export async function fetchJson(path) {
  let res = null;
  if (!PAGES) {
    try {
      res = await fetch(`${API_URL}${path}`);
    } catch {
      res = null;
    }
  }
  if (res && res.ok) return res.json();
  if (res && res.status < 500) {
    throw new Error(`The AIRIX API returned ${res.status} for ${path}`);
  }
  const snapshot = await fetch(`${SNAPSHOT_URL}/${snapshotName(path)}`);
  if (!snapshot.ok) {
    throw new Error(`The live API is unavailable and the snapshot has no ${path}`);
  }
  if (!usingSnapshot) {
    usingSnapshot = true;
    listeners.forEach((listener) => listener(true));
  }
  return snapshot.json();
}

/** Every route's detail record in one request (/api/routes/details). */
export function fetchAllRouteDetails() {
  return fetchJson("/api/routes/details");
}

let summaryPromise = null;

/** /api/summary, fetched once per page load and shared (header badge, pages). */
export function fetchSummary() {
  if (!summaryPromise) summaryPromise = fetchJson("/api/summary").catch((e) => { summaryPromise = null; throw e; });
  return summaryPromise;
}

let metadataPromise = null;

/** /api/metadata (method version and data stamp), fetched once per page load and shared. */
export function fetchMetadata() {
  if (!metadataPromise) metadataPromise = fetchJson("/api/metadata").catch((e) => { metadataPromise = null; throw e; });
  return metadataPromise;
}
