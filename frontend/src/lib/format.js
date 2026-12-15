/**
 * Formats a number with its sign: "+1.2", "−0.4" (true minus sign) or "0".
 * Returns "—" for a missing value.
 */
export function formatSigned(value, suffix = "") {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (value > 0) return `+${value}${suffix}`;
  if (value < 0) return `−${Math.abs(value)}${suffix}`;
  return `0${suffix}`;
}

/** Sort comparator for table rows: text keys alphabetically, numbers numerically. */
export function compareRows(a, b, key, dir) {
  const av = a[key];
  const bv = b[key];
  let diff;
  if (typeof av === "string" || typeof bv === "string") {
    diff = String(av ?? "").localeCompare(String(bv ?? ""));
  } else {
    diff = (av ?? -Infinity) - (bv ?? -Infinity);
  }
  return dir === "asc" ? diff : -diff;
}
