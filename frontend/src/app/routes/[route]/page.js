"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from "recharts";
import AppShell from "@/components/AppShell";
import { Card, StatCard } from "@/components/ui";
import { fetchJson } from "@/lib/api";
import { formatSigned } from "@/lib/format";

export default function RouteDetail() {
  const params = useParams();
  const route = params.route;

  const [detail, setDetail] = useState(null);
  const [showExplain, setShowExplain] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function loadData() {
      try {
        setDetail(await fetchJson(`/api/routes/${route}`));
      } catch {
        setError("Could not load this route. Check the route code and that the backend is running.");
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [route]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--text-muted)] font-mono-num text-sm">
        LOADING ROUTE...
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] flex-col gap-4">
        <p className="text-[var(--danger)]">{error || "Route not found"}</p>
        <Link href="/" className="text-[var(--amber)] underline text-sm">Back to dashboard</Link>
      </div>
    );
  }

  const chartData = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"].map((h) => ({
    horizon: h,
    fare: detail.fare_by_horizon[h],
  }));

  const contribUp = detail.contribution_pp >= 0;
  const contribColor = contribUp ? "var(--amber)" : "var(--teal)";
  const ownChangeUp = (detail.own_index_change ?? 0) >= 0;

  const header = (
    <div>
      <Link href="/routes" className="text-xs text-[var(--panel-text-muted)] hover:text-[var(--panel-text)] transition-colors">
        ← Route Index
      </Link>
      <span className="kicker ml-3">Route Analytics</span>
      <h1 className="font-mono-num font-heading text-4xl mt-3">{detail.route}</h1>
      <p className="text-sm text-[var(--panel-text-muted)] mt-1">Route detail &amp; lead-time analysis</p>
    </div>
  );

  return (
    <AppShell header={header}>
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <StatCard label="Current Route Index" value={detail.current_index} />
        <StatCard
          label="T+21 fare (geometric mean)"
          value={detail.latest_geomean_fare_t21 != null ? `₹${detail.latest_geomean_fare_t21.toLocaleString("en-IN")}` : "—"}
        />
        <StatCard label="T+1 premium over T+45" value={formatSigned(detail.premium_t1_pct, "%")} color="var(--amber)" />
        <StatCard label="Lead-time elasticity" value={formatSigned(detail.lead_time_elasticity)} color="var(--teal)" />
      </div>

      <Card>
        <h2 className="font-heading text-lg mb-6">Fare by Booking Horizon (T+45 → T+1)</h2>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey="horizon" stroke="var(--text-muted)" fontSize={12} />
            <YAxis stroke="var(--text-muted)" fontSize={12} />
            <Tooltip
              formatter={(value) => `₹${value.toLocaleString("en-IN")}`}
              contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", fontSize: 13 }}
            />
            <Line type="monotone" dataKey="fare" stroke="var(--amber)" strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </Card>

      <Card>
        <h2 className="font-heading text-lg mb-4">Fare Breakdown (T+21, average)</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
          {Object.entries(detail.fare_breakdown).map(([component, value]) => (
            <div key={component}>
              <p className="lbl mb-1">{component.replace("_", " ")}</p>
              <p className="font-mono-num">{value != null ? `₹${value.toLocaleString("en-IN")}` : "—"}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-heading text-lg">Explain Movement</h2>
          <button
            type="button"
            onClick={() => setShowExplain(!showExplain)}
            aria-expanded={showExplain}
            aria-controls="explain-movement"
            className="text-xs font-medium px-4 py-2 rounded border border-[var(--border-strong)] hover:border-[var(--amber)] transition-colors"
          >
            {showExplain ? "Hide" : "Explain Movement"}
          </button>
        </div>

        {showExplain && (
          <div id="explain-movement">
            <ul className="space-y-3 text-sm leading-relaxed">
              <li className="flex gap-3">
                <span className="font-mono-num" style={{ color: ownChangeUp ? "var(--amber)" : "var(--teal)" }}>
                  {formatSigned(detail.own_index_change)}
                </span>
                <span>
                  index points: this route&apos;s own index moved from the previous day to{" "}
                  <strong className="font-mono-num">{detail.current_index}</strong> on the latest day.
                </span>
              </li>
              <li className="flex gap-3">
                <span className="font-mono-num" style={{ color: contribColor }}>
                  {formatSigned(detail.contribution_pp)}
                </span>
                <span>
                  index points contributed to the AIRIX composite movement, scaled by this route&apos;s{" "}
                  <strong className="font-mono-num">{detail.basket_weight_pct}%</strong> basket weight
                  {detail.weight_source ? ` (${detail.weight_source})` : ""}.
                </span>
              </li>
              <li className="flex gap-3">
                <span className="font-mono-num text-[var(--text-muted)]">
                  #{detail.contribution_rank}/{detail.total_routes}
                </span>
                <span>
                  ranked driver of the AIRIX movement on the latest day: {detail.contribution_rank === 1
                    ? "the single largest mover, positive or negative, of all tracked routes."
                    : `out of ${detail.total_routes} tracked routes, ordered by absolute contribution.`}
                </span>
              </li>
              <li className="flex gap-3">
                <span className="font-mono-num" style={{ color: "var(--amber)" }}>
                  {formatSigned(detail.premium_t1_pct, "%")}
                </span>
                <span>
                  T+1 premium — on the latest day, the same flights cost this much more at T+1 than at T+45,
                  independent of the calendar-time AIRIX trend above.
                </span>
              </li>
            </ul>

            <div className="mt-5 pt-4 border-t border-[var(--border)] text-sm">
              <span className="text-[var(--text-muted)]">Summary — </span>
              <span>
                <strong className="font-mono-num">{detail.route}</strong> was the{" "}
                <strong>
                  {detail.contribution_rank === 1
                    ? "#1 driver"
                    : `#${detail.contribution_rank} of ${detail.total_routes} drivers`}
                </strong>{" "}
                of the latest day&apos;s AIRIX movement, {contribUp ? "pushing it up" : "pulling it down"} by{" "}
                <strong className="font-mono-num" style={{ color: contribColor }}>
                  {Math.abs(detail.contribution_pp)} index points
                </strong>
                , and booking near departure costs{" "}
                <strong className="font-mono-num">{detail.premium_t1_pct}%</strong> more than
                booking 45 days out.
              </span>
            </div>
          </div>
        )}
      </Card>
    </AppShell>
  );
}
