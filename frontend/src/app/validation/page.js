"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import AppShell, { SimpleHeader } from "@/components/AppShell";
import { Card, StatCard } from "@/components/ui";
import { fetchJson } from "@/lib/api";

export default function Validation() {
  const [data, setData] = useState(null);
  const [sensitivity, setSensitivity] = useState(null);
  const [cpi, setCpi] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function loadData() {
      try {
        const [backtest, sensitivityData, cpiData] = await Promise.all([
          fetchJson("/api/backtest"),
          fetchJson("/api/sensitivity").catch(() => null),
          fetchJson("/api/cpi-comparison").catch(() => null),
        ]);
        setData(backtest);
        setSensitivity(sensitivityData);
        setCpi(cpiData);
      } catch {
        setError("No recovery test results found. Run backtest_index.py, then reload.");
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--text-muted)] font-mono-num text-sm">
        LOADING RECOVERY TEST...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] flex-col gap-4">
        <p className="text-[var(--danger)]">{error || "No data"}</p>
        <Link href="/" className="text-[var(--amber)] underline text-sm">Back to dashboard</Link>
      </div>
    );
  }

  const { summary, series } = data;
  const isSimulated = summary.data_source === "simulated_true_index";
  const unit = summary.frequency === "monthly" ? "month" : "day";
  const periodKey = summary.frequency === "monthly" ? "month" : "collection_round";

  const header = (
    <SimpleHeader
      title="Method Validation"
      subtitle={`${summary.periods_compared}-${unit} recovery test of the computed index against a reference series`}
    />
  );

  return (
    <AppShell header={header}>
      {isSimulated && (
        <div className="bp-card border-[var(--amber)] p-4 text-sm">
          <i className="bp-corner tl" aria-hidden="true" />
          <i className="bp-corner tr" aria-hidden="true" />
          <i className="bp-corner bl" aria-hidden="true" />
          <i className="bp-corner br" aria-hidden="true" />
          <p>
            <strong>Recovery test.</strong> Reference: the simulated true index, each
            route&apos;s common price movement, on the same base (1–7 July 2026 = 100).
          </p>
          <details className="mt-2 text-xs text-[var(--text-muted)]">
            <summary className="cursor-pointer select-none">Technical note</summary>
            <p className="mt-1">
              To compare with a monthly series, run{" "}
              <code>backtest_index.py --reference &lt;monthly_file.csv&gt; --label &lt;source&gt;</code>.
              Both series are rebased to their first common month.
            </p>
          </details>
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
        <StatCard label="Periods Compared" value={summary.periods_compared} />
        <StatCard label="MAE" value={summary.mae} />
        <StatCard label="RMSE" value={summary.rmse} />
        <StatCard label="Bias" value={fixed(summary.bias, 4)} />
        <StatCard label="MAPE" value={`${summary.mape_pct}%`} color="var(--amber)" />
      </div>

      <Card>
        <h2 className="font-heading text-lg mb-6">Computed AIRIX vs. Reference Index</h2>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={series}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis
              dataKey={periodKey}
              stroke="var(--text-muted)"
              fontSize={12}
              label={{
                value: unit === "day" ? "Collection day (day 1 = 1 July 2026)" : "Month",
                position: "insideBottom",
                offset: -4,
                fill: "var(--text-muted)",
                fontSize: 12,
              }}
            />
            <YAxis
              domain={[(min) => Math.floor(min - 1), (max) => Math.ceil(max + 1)]}
              allowDecimals={false}
              stroke="var(--text-muted)"
              fontSize={12}
            />
            <Tooltip
              contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", fontSize: 13 }}
              labelFormatter={(label) => (unit === "day" ? `Day ${label}` : label)}
            />
            <Legend verticalAlign="top" height={32} />
            <Line type="monotone" dataKey="computed_airix" name="Computed AIRIX" stroke="var(--amber)" strokeWidth={2} dot={false} />
            <Line type="monotone" dataKey="reference_airix" name="Reference" stroke="var(--teal)" strokeWidth={2} strokeDasharray="4 4" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </Card>

      {sensitivity && <SensitivityPanel data={sensitivity} />}
      {cpi && <CpiPanel data={cpi} />}
    </AppShell>
  );
}

const cellClass = "px-3 py-2 font-mono-num text-right";
const headClass = "px-3 py-2 lbl text-right whitespace-nowrap";
/** Fixed decimals with a true minus sign; a value that rounds to zero shows as 0. */
function fixed(v, digits = 2) {
  if (v === null || v === undefined) return "—";
  const text = Math.abs(Number(v)).toFixed(digits);
  return Number(v) < 0 && Number(text) !== 0 ? `−${text}` : text;
}

function SensitivityPanel({ data }) {
  const value = (index, formula, weights) =>
    data.latest.find((r) => r.index === index && r.formula === formula && r.weights === weights)?.value;
  const variants = [
    ["Jevons", "basket", "Jevons, basket weights (published)"],
    ["Dutot", "basket", "Dutot, basket weights"],
    ["Carli", "basket", "Carli, basket weights"],
    ["Jevons", "equal", "Jevons, equal weights"],
  ];
  const comparison = data.method_comparison;
  return (
    <Card>
      <h2 className="font-heading text-lg">Sensitivity</h2>
      <p className="text-xs text-[var(--text-muted)] mt-1 mb-4">Latest day, {data.date}, by elementary formula and weights.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)]">
              <th scope="col" className="px-3 py-2 lbl text-left">VARIANT</th>
              <th scope="col" className={headClass}>AIRIX-21</th>
              <th scope="col" className={headClass}>AIRIX</th>
            </tr>
          </thead>
          <tbody>
            {variants.map(([formula, weights, label]) => (
              <tr key={label} className="border-b border-[var(--border)]">
                <td className="px-3 py-2">{label}</td>
                <td className={cellClass}>{fixed(value("AIRIX-21", formula, weights))}</td>
                <td className={cellClass}>{fixed(value("AIRIX", formula, weights))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {comparison && (
        <>
          <h3 className="font-heading text-base mt-6">Method comparison</h3>
          <p className="text-xs text-[var(--text-muted)] mt-1 mb-4">
            {comparison.runs_per_scenario} simulated runs per scenario, error against the true AIRIX in index points: v1.0 → current.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)]">
                  <th scope="col" className="px-3 py-2 lbl text-left">SCENARIO</th>
                  <th scope="col" className={headClass}>MAE</th>
                  <th scope="col" className={headClass}>RMSE</th>
                  <th scope="col" className={headClass}>BIAS</th>
                  <th scope="col" className={headClass}>DAY-TO-DAY NOISE</th>
                </tr>
              </thead>
              <tbody>
                {comparison.scenarios.map((s) => (
                  <tr key={s.scenario} className="border-b border-[var(--border)]">
                    <td className="px-3 py-2">{s.description[0].toUpperCase() + s.description.slice(1)}</td>
                    {["mae", "rmse", "bias", "day_to_day_noise"].map((m) => (
                      <td key={m} className={`${cellClass} whitespace-nowrap`}>
                        {fixed(s["v1.0"][m])} → {fixed(s.current[m])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}

function CpiPanel({ data }) {
  return (
    <Card>
      <h2 className="font-heading text-lg">CPI comparison</h2>
      <p className="text-xs text-[var(--text-muted)] mt-1 mb-4">
        {data.item} ({data.item_code}) beside AIRIX monthly values, as published; no error metric is computed.
      </p>
      {!data.available ? (
        <div className="text-sm space-y-1">
          {data.error && <p className="text-[var(--danger)]">{data.error}</p>}
          <p>
            Place {data.accepted} in <code>{data.place_file_in}</code>.
          </p>
        </div>
      ) : (
        <>
          <p className="text-sm mb-3">
            Source: {data.source} · {data.first_month} to {data.last_month}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)]">
                  <th scope="col" className="px-3 py-2 lbl text-left">MONTH</th>
                  <th scope="col" className={headClass}>CPI AIRFARE</th>
                  <th scope="col" className={headClass}>AIRIX-21</th>
                  <th scope="col" className={headClass}>AIRIX</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.month} className="border-b border-[var(--border)]">
                    <td className="px-3 py-2 font-mono-num">{r.month}</td>
                    <td className={cellClass}>{fixed(r.cpi_index, 1)}</td>
                    <td className={cellClass}>{fixed(r.airix_21)}</td>
                    <td className={cellClass}>{fixed(r.airix)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}
