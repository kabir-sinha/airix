// The API base URL is set once, here. Override it with NEXT_PUBLIC_API_URL.
export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

/** Fetches an API path and returns its JSON. Throws when the response is not OK. */
export async function fetchJson(path) {
  const res = await fetch(`${API_URL}${path}`);
  if (!res.ok) {
    throw new Error(`The AIRIX API returned ${res.status} for ${path}`);
  }
  return res.json();
}

/**
 * Fetches the detail record (fare, index, elasticity, lead-time curve,
 * contribution, DGCA weight) for every tracked route. There is no bulk
 * endpoint, so this calls /api/routes/{route} once per route.
 */
export async function fetchAllRouteDetails() {
  const routesList = await fetchJson("/api/routes");
  return Promise.all(routesList.map((r) => fetchJson(`/api/routes/${r.route}`)));
}
