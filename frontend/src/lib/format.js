/**
 * Number and date formats for every page: en-IN separators, a true minus
 * sign, index values to 1 decimal and errors to 2.
 */

const MINUS = "−";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const isMissing = (v) => v === null || v === undefined || Number.isNaN(Number(v));

/** Fixed decimals, en-IN grouping, true minus; a value that rounds to zero has no sign. */
export function fixed(value, digits = 1) {
  if (isMissing(value)) return "—";
  const n = Number(value);
  const text = Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return n < 0 && Number(Math.abs(n).toFixed(digits)) !== 0 ? `${MINUS}${text}` : text;
}

/** Whole numbers with en-IN grouping: 44,640. */
export const count = (value) => (isMissing(value) ? "—" : Math.round(Number(value)).toLocaleString("en-IN"));

/** Index value to 1 decimal. */
export const indexValue = (value) => fixed(value, 1);

/** Error or score to 2 decimals. */
export const score = (value) => fixed(value, 2);

/** Rupees, whole: ₹4,317. */
export const rupees = (value) => (isMissing(value) ? "—" : `₹${count(value)}`);

/** Percentage with its sign: +6.7%, −0.4%. */
export function signedPct(value, digits = 1) {
  if (isMissing(value)) return "—";
  const text = fixed(value, digits);
  return Number(Number(value).toFixed(digits)) > 0 ? `+${text}%` : `${text}%`;
}

/**
 * A change with direction: { text, arrow, tone } where tone is "rise",
 * "fall" or "flat". A change that rounds to zero reads "unchanged".
 */
export function change(value, digits = 1, unit = "") {
  if (isMissing(value)) return { text: "—", arrow: "", tone: "flat" };
  const rounded = Number(Number(value).toFixed(digits));
  if (rounded === 0) return { text: "unchanged", arrow: "", tone: "flat" };
  const text = `${rounded > 0 ? "+" : ""}${fixed(value, digits)}${unit}`;
  return rounded > 0 ? { text, arrow: "▲", tone: "rise" } : { text, arrow: "▼", tone: "fall" };
}

/** "2026-08-31" -> "31 Aug 2026". */
export function longDate(iso) {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

/** "2026-08-31" -> "31 Aug". */
export function shortDate(iso) {
  if (!iso) return "";
  const [, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
}

/** "2026-07" or "2026-07-01" -> "Jul 2026". */
export function monthName(iso) {
  if (!iso) return "—";
  const [y, m] = iso.slice(0, 7).split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
}

/** Ticks at a regular step covering [min, max]. */
export function regularTicks(min, max, targetCount = 5) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) return [min];
  const raw = (max - min) / targetCount;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw);
  const start = Math.floor(min / step) * step;
  const ticks = [];
  for (let v = start; v <= max + step * 1e-9; v += step) ticks.push(Number(v.toFixed(10)));
  if (ticks[ticks.length - 1] < max) ticks.push(Number((start + ticks.length * step).toFixed(10)));
  return ticks;
}

const CITIES = { DEL: "Delhi", BOM: "Mumbai", BLR: "Bengaluru", HYD: "Hyderabad", MAA: "Chennai", CCU: "Kolkata" };

/** "DEL-BOM" -> "DEL–BOM" (en dash), for titles; URLs keep the hyphen. */
export const routeTitle = (route) => String(route).replace("-", "\u2013");

/** "DEL-BOM" -> "Delhi – Mumbai". */
export function routeCities(route) {
  const [from, to] = String(route).split("-");
  return `${CITIES[from] || from} \u2013 ${CITIES[to] || to}`;
}

/** Sort comparator for table rows: text alphabetically, numbers numerically. */
export function compareRows(a, b, key, dir) {
  const av = a[key];
  const bv = b[key];
  const diff = typeof av === "string" || typeof bv === "string"
    ? String(av ?? "").localeCompare(String(bv ?? ""))
    : (av ?? -Infinity) - (bv ?? -Infinity);
  return dir === "asc" ? diff : -diff;
}
