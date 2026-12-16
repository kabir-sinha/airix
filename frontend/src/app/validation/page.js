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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function loadData() {
      try {
        setData(await fetchJson("/api/backtest"));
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
            <strong>Recovery test on simulated data.</strong> The reference is the
            simulated true index (each route&apos;s common price movement in the
            demonstration data), not market data. Both series are on the same
            base period (1–7 July 2026 = 100).
          </p>
          <details className="mt-2 text-xs text-[var(--text-muted)]">
            <summary className="cursor-pointer select-none">Technical note</summary>
            <p className="mt-1">
              To compare against a monthly series (DGCA average fares or the CPI 2024
              Airfare item index), run{" "}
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
        <StatCard label="Bias" value={summary.bias} />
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
    </AppShell>
  );
}
