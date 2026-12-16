"use client";

import { useEffect, useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  BarChart, Bar, Cell,
} from "recharts";
import AppShell from "@/components/AppShell";
import { Card, SortableHeader } from "@/components/ui";
import { downloadHref, fetchJson, onSnapshotChange } from "@/lib/api";
import { formatSigned, compareRows } from "@/lib/format";

export default function Home() {
  const router = useRouter();
  const [summary, setSummary] = useState(null);
  const [history, setHistory] = useState([]);
  const [contributions, setContributions] = useState([]);
  const [routes, setRoutes] = useState([]);
  const [heatmap, setHeatmap] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState("contribution_pp");
  const [sortDir, setSortDir] = useState("desc");
  const [freq, setFreq] = useState("weekly");
  const [monthly, setMonthly] = useState([]);
  const [fromSnapshot, setFromSnapshot] = useState(false);

  useEffect(() => onSnapshotChange(setFromSnapshot), []);

  useEffect(() => {
    async function loadData() {
      try {
        const [summaryData, contribData, routesData, heatmapData, monthlyData] = await Promise.all([
          fetchJson("/api/summary"),
          fetchJson("/api/contributions"),
          fetchJson("/api/routes"),
          fetchJson("/api/heatmap?freq=weekly"),
          fetchJson("/api/index/history?freq=monthly"),
        ]);
        setSummary(summaryData);
        setMonthly(monthlyData);
        setContributions(contribData);
        setRoutes(routesData);
        setHeatmap(heatmapData);
      } catch {
        setError("Could not connect to the AIRIX API. Is the backend running?");
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  useEffect(() => {
    async function loadHistory() {
      try {
        setHistory(await fetchJson(`/api/index/history?freq=${freq}`));
      } catch {
        setError("Could not connect to the AIRIX API. Is the backend running?");
      }
    }
    loadHistory();
  }, [freq]);

  const tableData = useMemo(() => {
    const contribMap = Object.fromEntries(contributions.map((c) => [c.route, c.contribution_pp]));
    let rows = routes.map((r) => ({
      route: r.route,
      current_index: r.current_index,
      contribution_pp: contribMap[r.route] ?? 0,
    }));
    if (search.trim()) {
      const q = search.trim().toUpperCase();
      rows = rows.filter((r) => r.route.includes(q));
    }
    rows.sort((a, b) => compareRows(a, b, sortKey, sortDir));
    return rows;
  }, [routes, contributions, search, sortKey, sortDir]);

  function toggleSort(key) {
    if (sortKey === key) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortKey(key);
      setSortDir(key === "route" ? "asc" : "desc");
    }
  }

  const goToRoute = (route) => router.push(`/routes/${route}`);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--text-muted)] font-mono-num text-sm">
        LOADING AIRIX...
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--danger)]">
        {error}
      </div>
    );
  }

  const move = (change) => {
    const up = change > 0;
    const flat = change === 0 || change === null || change === undefined;
    return {
      arrow: flat ? "—" : up ? "▲" : "▼",
      color: flat ? "var(--panel-text-muted)" : up ? "var(--panel-amber)" : "var(--panel-teal)",
      size: change === null || change === undefined ? "—" : Math.abs(change),
    };
  };
  const headline = move(summary.airix_21_change_vs_previous);
  const composite = move(summary.change_vs_previous);

  const header = (
    <div>
      <div className="flex items-baseline gap-3">
        <span className="kicker">Airfare Index / Overview</span>
      </div>
      <h1 className="font-heading text-3xl mt-1">AIRIX</h1>
      <p className="text-sm text-[var(--panel-text-muted)] mt-1">
        Airfare Intelligence &amp; Price Index Engine · the pipeline runs on a daily schedule
      </p>
      <div className="mt-6 flex items-end gap-10 flex-wrap">
        <div>
          <p className="lbl mb-1" style={{ color: "var(--panel-text-muted)" }}>AIRIX-21</p>
          <div className="flex items-baseline gap-3">
            <span className="font-mono-num text-6xl font-semibold leading-none" style={{ color: headline.color }}>
              {summary.airix_21 ?? "—"}
            </span>
            <span className="font-mono-num text-sm" style={{ color: headline.color }}>
              {headline.arrow} {headline.size} index points
            </span>
          </div>
          <p className="text-xs mt-2" style={{ color: "var(--panel-text-muted)" }}>
            AIRIX-21, aligned with the CPI 2024 21-day advance-purchase window
          </p>
        </div>
        <div className="pb-1">
          <p className="lbl mb-1" style={{ color: "var(--panel-text-muted)" }}>AIRIX composite · all horizons</p>
          <div className="flex items-baseline gap-2">
            <span className="font-mono-num text-2xl font-semibold" style={{ color: "var(--panel-text)" }}>
              {summary.current_airix}
            </span>
            <span className="font-mono-num text-xs" style={{ color: composite.color }}>
              {composite.arrow} {composite.size}
            </span>
          </div>
        </div>
        <div className="flex gap-8 pb-1">
          <MiniStat label="ROUTES" value={summary.routes_tracked} />
          <MiniStat label="OBSERVATIONS" value={summary.observations} />
          <MiniStat label="DATA QUALITY" value={`${summary.data_quality_pct}%`} />
        </div>
      </div>
    </div>
  );

  return (
    <AppShell header={header}>
      {/* Trend panel */}
      <Card>
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="font-heading text-lg">AIRIX-21 and Composite Trend</h2>
            <div className="flex items-center gap-4 mt-1">
              <span className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
                <span className="w-4 h-0.5 inline-block" style={{ background: "var(--amber)" }} />
                AIRIX-21 (T+21)
              </span>
              <span className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
                <span className="w-4 h-0 inline-block border-t border-dashed" style={{ borderColor: "var(--teal)" }} />
                AIRIX composite (all horizons)
              </span>
            </div>
          </div>
          <div className="flex gap-1">
            {["daily", "weekly", "monthly"].map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFreq(f)}
                aria-pressed={freq === f}
                className={`text-xs px-3 py-1 rounded border transition-colors ${
                  freq === f
                    ? "border-[var(--amber)] text-[var(--amber)]"
                    : "border-[var(--border-strong)] text-[var(--text-muted)] hover:text-[var(--text)]"
                }`}
              >
                {f[0].toUpperCase() + f.slice(1)}
              </button>
            ))}
          </div>
        </div>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey="date" stroke="var(--text-muted)" fontSize={12} />
            <YAxis
              domain={[(min) => Math.floor(min - 1), (max) => Math.ceil(max + 1)]}
              allowDecimals={false}
              stroke="var(--text-muted)"
              fontSize={12}
            />
            <Tooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                fontSize: 13,
              }}
              formatter={(value, name) => [value, name === "airix_21" ? "AIRIX-21" : "AIRIX composite"]}
            />
            <Line type="monotone" dataKey="airix_21" stroke="var(--amber)" strokeWidth={2} dot={{ r: 3 }} />
            <Line
              type="monotone"
              dataKey="airix"
              stroke="var(--teal)"
              strokeWidth={1.5}
              strokeDasharray="5 4"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <MonthlyValues rows={monthly} />
        <Downloads fromSnapshot={fromSnapshot} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <Heatmap data={heatmap} />
        </div>
        <RouteNetworkMap contributions={contributions} />
      </div>

      {/* Contributions panel */}
      <Card>
        <div className="flex items-center justify-between mb-1">
          <h2 className="font-heading text-lg">Route Contributions to Latest AIRIX Composite Movement</h2>
        </div>
        <div className="flex items-center gap-4 mb-4">
          <p className="text-xs text-[var(--text-muted)]">Select a bar, or a route in the table below, to open it</p>
          <span className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
            <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--amber)" }} />
            Pushing AIRIX up
          </span>
          <span className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
            <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--teal)" }} />
            Pulling AIRIX down
          </span>
        </div>
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={contributions} layout="vertical" margin={{ left: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis type="number" stroke="var(--text-muted)" fontSize={12} />
            <YAxis type="category" dataKey="route" width={80} stroke="var(--text-muted)" fontSize={12} />
            <Tooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                fontSize: 13,
              }}
              formatter={(value) => [formatSigned(value, " index points"), "Contribution"]}
            />
            <Bar dataKey="contribution_pp" radius={[0, 3, 3, 0]} onClick={(d) => goToRoute(d.route)} cursor="pointer">
              {contributions.map((entry, i) => (
                <Cell key={i} fill={entry.contribution_pp >= 0 ? "var(--amber)" : "var(--teal)"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>

      {/* Sortable / searchable route table */}
      <Card className="!p-0 overflow-hidden">
        <div className="flex items-center justify-between p-6 pb-4">
          <h2 className="font-heading text-lg">All Routes</h2>
          <input
            type="search"
            aria-label="Search routes"
            placeholder="Search route (e.g. DEL)"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="text-sm px-3 py-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg)] text-[var(--text)] placeholder:text-[var(--text-muted)] outline-none focus:border-[var(--amber)] w-48"
          />
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-t border-b border-[var(--border)]">
              <SortableHeader label="ROUTE" sortKey="route" currentKey={sortKey} dir={sortDir} onClick={toggleSort} />
              <SortableHeader label="INDEX" sortKey="current_index" currentKey={sortKey} dir={sortDir} onClick={toggleSort} align="right" />
              <SortableHeader label="CONTRIBUTION (INDEX POINTS)" sortKey="contribution_pp" currentKey={sortKey} dir={sortDir} onClick={toggleSort} align="right" />
            </tr>
          </thead>
          <tbody>
            {tableData.map((row) => (
              <tr
                key={row.route}
                onClick={() => goToRoute(row.route)}
                className="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--bg)] cursor-pointer transition-colors"
              >
                <td className="px-4 py-3 font-medium">
                  <Link href={`/routes/${row.route}`} className="hover:underline">
                    {row.route}
                  </Link>
                </td>
                <td className="px-4 py-3 text-right font-mono-num">{row.current_index}</td>
                <td
                  className="px-4 py-3 text-right font-mono-num"
                  style={{ color: row.contribution_pp >= 0 ? "var(--amber)" : "var(--teal)" }}
                >
                  {formatSigned(row.contribution_pp)}
                </td>
              </tr>
            ))}
            {tableData.length === 0 && (
              <tr>
                <td colSpan={3} className="px-4 py-8 text-center text-[var(--text-muted)] text-sm">
                  No routes match &quot;{search}&quot;
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>
    </AppShell>
  );
}

function MonthlyValues({ rows }) {
  const cell = (v) => (v === null || v === undefined ? "—" : v.toFixed(2));
  return (
    <Card>
      <h2 className="font-heading text-lg">Monthly Values</h2>
      <p className="text-xs text-[var(--text-muted)] mt-1 mb-4">
        Complete months. Direct: each item&apos;s month against the base period. Short index: month-on-month
        matched-item relatives, chained (CPI 2024 Expert Group 4.6.1.1). Final once the month is complete.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              <th scope="col" className="px-3 py-2 lbl text-left whitespace-nowrap">MONTH</th>
              <th scope="col" className="px-3 py-2 lbl text-right whitespace-nowrap">AIRIX-21</th>
              <th scope="col" className="px-3 py-2 lbl text-right whitespace-nowrap">AIRIX-21 SHORT</th>
              <th scope="col" className="px-3 py-2 lbl text-right whitespace-nowrap">AIRIX</th>
              <th scope="col" className="px-3 py-2 lbl text-right whitespace-nowrap">AIRIX SHORT</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.period_start} className="border-b border-[var(--border)]">
                <td className="px-3 py-2 font-mono-num whitespace-nowrap">{r.period_start.slice(0, 7)}</td>
                <td className="px-3 py-2 font-mono-num text-right">{cell(r.airix_21)}</td>
                <td className="px-3 py-2 font-mono-num text-right">{cell(r.airix_21_short_index)}</td>
                <td className="px-3 py-2 font-mono-num text-right">{cell(r.airix)}</td>
                <td className="px-3 py-2 font-mono-num text-right">{cell(r.airix_short_index)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Downloads({ fromSnapshot }) {
  const datasets = [
    ["series", "All-India series"],
    ["routes", "Route indices"],
  ];
  return (
    <Card>
      <h2 className="font-heading text-lg">Downloads</h2>
      <p className="text-xs text-[var(--text-muted)] mt-1 mb-4">
        AIRIX-21 and AIRIX, direct and short index, with a data-version stamp (data as-of date, the
        SHA-256 of the cleaned quote file and the method version).
      </p>
      <table className="w-full text-sm">
        <tbody>
          {datasets.map(([dataset, label]) =>
            ["daily", "weekly", "monthly"].map((freq) => (
              <tr key={`${dataset}-${freq}`} className="border-b border-[var(--border)]">
                <td className="px-3 py-2">{label}</td>
                <td className="px-3 py-2 text-[var(--text-muted)]">{freq}</td>
                {["csv", "json"].map((format) => (
                  <td key={format} className="px-3 py-2 text-right">
                    <a
                      href={downloadHref(dataset, freq, format, fromSnapshot)}
                      download
                      className="font-mono-num text-xs text-[var(--amber)] hover:underline"
                    >
                      {format.toUpperCase()}
                    </a>
                  </td>
                ))}
              </tr>
            )),
          )}
        </tbody>
      </table>
    </Card>
  );
}

function MiniStat({ label, value }) {
  return (
    <div>
      <p className="lbl" style={{ color: "var(--panel-text-muted)" }}>{label}</p>
      <p className="font-mono-num text-lg font-medium">{value}</p>
    </div>
  );
}

const HEAT_LOW = [11, 107, 99]; // teal: below 100
const HEAT_MID = [238, 236, 230]; // neutral: 100
const HEAT_HIGH = [161, 78, 5]; // amber: above 100

function mix(from, to, t) {
  return from.map((c, i) => Math.round(c + (to[i] - c) * t));
}

function luminance([r, g, b]) {
  const f = (c) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}

/** Diverging colour centred on 100; text is black or white, whichever contrasts more. */
function heatColours(value, maxDev) {
  const t = Math.max(-1, Math.min(1, (value - 100) / maxDev));
  const rgb = t < 0 ? mix(HEAT_MID, HEAT_LOW, -t) : mix(HEAT_MID, HEAT_HIGH, t);
  const l = luminance(rgb);
  const text = (l + 0.05) / 0.05 >= 1.05 / (l + 0.05) ? "#000000" : "#ffffff";
  return { background: `rgb(${rgb.join(",")})`, color: text };
}

function Heatmap({ data }) {
  if (!data || data.routes.length === 0) return null;

  const allValues = data.matrix.flat().filter((v) => v !== null);
  const maxDev = Math.max(...allValues.map((v) => Math.abs(v - 100)), 0.1);
  const legendLow = (100 - maxDev).toFixed(1);
  const legendHigh = (100 + maxDev).toFixed(1);

  return (
    <Card className="overflow-x-auto">
      <h2 className="font-heading text-lg mb-2">Sector-Wise Fare Index Heatmap (Weekly)</h2>
      <div className="mb-5 text-xs text-[var(--text-muted)]">
        <div
          className="h-3 w-64 max-w-full rounded-sm"
          role="img"
          aria-label={`Colour scale centred on 100: teal below, amber above, from ${legendLow} to ${legendHigh}`}
          style={{
            background: `linear-gradient(to right, rgb(${HEAT_LOW.join(",")}), rgb(${HEAT_MID.join(",")}), rgb(${HEAT_HIGH.join(",")}))`,
          }}
        />
        <div className="flex justify-between w-64 max-w-full mt-1 font-mono-num">
          <span>{legendLow}</span>
          <span>100</span>
          <span>{legendHigh}</span>
        </div>
      </div>
      <table className="text-xs border-separate" style={{ borderSpacing: 2 }}>
        <caption className="sr-only">Weekly route index by route and week ending</caption>
        <thead>
          <tr>
            <th scope="col" className="text-left pr-3 pb-1 lbl">ROUTE</th>
            {data.periods.map((p) => (
              <th key={p} scope="col" className="px-2 pb-1 lbl font-mono-num">{p}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.routes.map((route, ri) => (
            <tr key={route}>
              <th scope="row" className="pr-3 py-1 font-medium text-left">{route}</th>
              {data.matrix[ri].map((value, ci) => (
                <td
                  key={ci}
                  title={value === null ? "no data" : `${route}, week ending ${data.periods[ci]}: ${value}`}
                  className="w-14 h-8 text-center font-mono-num rounded"
                  style={value === null ? { background: "var(--border)" } : heatColours(value, maxDev)}
                >
                  {value === null ? "" : value}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

const CITY_POSITIONS = {
  DEL: { x: 160, y: 50, label: "Delhi" },
  BOM: { x: 80, y: 210, label: "Mumbai" },
  HYD: { x: 195, y: 240, label: "Hyderabad" },
  MAA: { x: 225, y: 320, label: "Chennai" },
  BLR: { x: 165, y: 300, label: "Bengaluru" },
  CCU: { x: 320, y: 140, label: "Kolkata" },
};

function RouteNetworkMap({ contributions }) {
  const contribMap = Object.fromEntries((contributions || []).map((c) => [c.route, c.contribution_pp]));
  const routes = Object.keys(contribMap).length ? Object.keys(contribMap) : [
    "DEL-BOM", "DEL-BLR", "DEL-HYD", "DEL-CCU", "DEL-MAA",
    "BOM-BLR", "BOM-HYD", "BOM-MAA", "BLR-HYD", "CCU-BLR",
  ];
  const description = routes
    .map((route) => `${route} ${formatSigned(contribMap[route] ?? 0, " index points")}`)
    .join("; ");

  return (
    <Card>
      <h2 className="font-heading text-lg mb-1">Route Network</h2>
      <p className="text-xs text-[var(--text-muted)] mb-4">Schematic layout, not to scale</p>
      <svg viewBox="0 0 380 380" className="w-full" role="img" aria-labelledby="route-map-title route-map-desc">
        <title id="route-map-title">Route network: contribution of each route to the latest movement</title>
        <desc id="route-map-desc">{description}</desc>
        {routes.map((route) => {
          const [a, b] = route.split("-");
          const from = CITY_POSITIONS[a];
          const to = CITY_POSITIONS[b];
          if (!from || !to) return null;
          const value = contribMap[route] ?? 0;
          const color = value >= 0 ? "var(--amber)" : "var(--teal)";
          return (
            <line
              key={route}
              x1={from.x} y1={from.y} x2={to.x} y2={to.y}
              stroke={color} strokeWidth={2.5}
              strokeDasharray={value >= 0 ? undefined : "6 4"}
            >
              <title>{`${route}: ${formatSigned(value, " index points")}`}</title>
            </line>
          );
        })}
        {Object.entries(CITY_POSITIONS).map(([code, city]) => (
          <g key={code}>
            <circle cx={city.x} cy={city.y} r={6} fill="var(--surface)" stroke="var(--text)" strokeWidth={1.5} />
            <text x={city.x} y={city.y - 12} textAnchor="middle" fontSize={13} fill="var(--text)" fontWeight={600} stroke="var(--surface)" strokeWidth={4} paintOrder="stroke" strokeLinejoin="round">
              {code}
            </text>
            <text x={city.x} y={city.y + 22} textAnchor="middle" fontSize={12} fill="var(--text-muted)" stroke="var(--surface)" strokeWidth={4} paintOrder="stroke" strokeLinejoin="round">
              {city.label}
            </text>
          </g>
        ))}
      </svg>
      <div className="flex items-center gap-4 mt-2 text-xs text-[var(--text-muted)]">
        <span className="flex items-center gap-1.5">
          <span className="w-4 h-0.5 inline-block" style={{ background: "var(--amber)" }} aria-hidden="true" />
          Rising (solid)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-4 inline-block border-t-2 border-dashed" style={{ borderColor: "var(--teal)" }} aria-hidden="true" />
          Falling (dashed)
        </span>
      </div>
    </Card>
  );
}
