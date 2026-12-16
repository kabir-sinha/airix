// The API base URL is set once, here. Override it with NEXT_PUBLIC_API_URL.
export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export const SNAPSHOT_NOTICE = "Live API unavailable: showing the latest published snapshot";

let usingSnapshot = false;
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
 * "routes-DEL-BOM.json", "/api/index/history?freq=weekly" -> "index-history-weekly.json".
 */
export function snapshotName(path) {
  return `${path.replace(/^\/api\//, "").replace("?freq=", "-").replaceAll("/", "-")}.json`;
}

/**
 * Fetches an API path and returns its JSON. When the live API cannot be
 * reached (or fails with a server error), the response comes from the latest
 * published snapshot instead. A client error, such as an unknown route, is thrown.
 */
export async function fetchJson(path) {
  let res = null;
  try {
    res = await fetch(`${API_URL}${path}`);
  } catch {
    res = null;
  }
  if (res && res.ok) return res.json();
  if (res && res.status < 500) {
    throw new Error(`The AIRIX API returned ${res.status} for ${path}`);
  }
  const snapshot = await fetch(`/snapshot/${snapshotName(path)}`);
  if (!snapshot.ok) {
    throw new Error(`The live API is unavailable and the snapshot has no ${path}`);
  }
  if (!usingSnapshot) {
    usingSnapshot = true;
    listeners.forEach((listener) => listener(true));
  }
  return snapshot.json();
}

/**
 * Fetches the detail record (fares, index, lead-time measures, sold-out
 * rate, contribution, DGCA weight) for every tracked route. There is no bulk
 * endpoint, so this calls /api/routes/{route} once per route.
 */
export async function fetchAllRouteDetails() {
  const routesList = await fetchJson("/api/routes");
  return Promise.all(routesList.map((r) => fetchJson(`/api/routes/${r.route}`)));
}
