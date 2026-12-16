"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from "recharts";
import AppShell, { SimpleHeader } from "@/components/AppShell";
import { Card, SortableHeader } from "@/components/ui";
import { fetchAllRouteDetails } from "@/lib/api";
import { formatSigned, compareRows } from "@/lib/format";

const HORIZONS = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"];

export default function LeadTimeIndex() {
  const router = useRouter();
  const [routeDetails, setRouteDetails] = useState(null);
  const [error, setError] = useState(null);
  const [sortKey, setSortKey] = useState("premium_t1_pct");
  const [sortDir, setSortDir] = useState("desc");

  useEffect(() => {
    async function load() {
      try {
        setRouteDetails(await fetchAllRouteDetails());
      } catch {
        setError("Could not load lead-time data. Is the backend running?");
      }
    }
    load();
  }, []);

  const national = useMemo(() => {
    if (!routeDetails || routeDetails.length === 0) return null;
    const curve = HORIZONS.map((h) => {
      const values = routeDetails
        .map((d) => d.fare_by_horizon?.[h])
        .filter((v) => v != null && v > 0);
      const mean = values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0;
      return { horizon: h, fare: Math.round(mean) };
    });
    const meanElasticity =
      routeDetails.reduce((sum, d) => sum + (d.lead_time_elasticity ?? 0), 0) / routeDetails.length;
    const meanIncrease =
      routeDetails.reduce((sum, d) => sum + (d.premium_t1_pct ?? 0), 0) / routeDetails.length;
    const meanT21 =
      routeDetails.reduce((sum, d) => sum + (d.premium_t21_pct ?? 0), 0) / routeDetails.length;
    return {
      curve,
      meanElasticity: Number(meanElasticity.toFixed(3)),
      meanIncrease: Number(meanIncrease.toFixed(1)),
      meanT21: Number(meanT21.toFixed(1)),
    };
  }, [routeDetails]);

  const tableData = useMemo(() => {
    if (!routeDetails) return [];
    return [...routeDetails].sort((a, b) => compareRows(a, b, sortKey, sortDir));
  }, [routeDetails, sortKey, sortDir]);

  function toggleSort(key) {
    if (sortKey === key) {
      setSortDir(sortDir === "asc" ? "desc" : "asc");
    } else {
      setSortKey(key);
      setSortDir(key === "route" ? "asc" : "desc");
    }
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--danger)]">
        {error}
      </div>
    );
  }

  if (!routeDetails || !national) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] text-[var(--text-muted)] font-mono-num text-sm">
        LOADING LEAD-TIME INDEX...
      </div>
    );
  }

  const maxIncrease = Math.max(...routeDetails.map((d) => d.premium_t1_pct ?? 0), 0.01);

  const header = (
    <SimpleHeader
      title="Lead-Time Index"
      subtitle="How fares rise as departure nears, T+45 to T+1, from the same flights tracked every day"
    />
  );

  return (
    <AppShell header={header}>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <h2 className="font-heading text-lg mb-1">Fare vs advance-purchase window</h2>
          <p className="lbl mb-6">Latest day · mean fare across {routeDetails.length} tracked routes</p>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={national.curve}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="horizon" stroke="var(--text-muted)" fontSize={12} />
              <YAxis stroke="var(--text-muted)" fontSize={12} />
              <Tooltip
                formatter={(value) => `₹${value.toLocaleString("en-IN")}`}
                contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", fontSize: 13 }}
              />
              <Line type="monotone" dataKey="fare" stroke="var(--amber)" strokeWidth={2} dot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>
        </Card>

        <Card>
          <h2 className="font-heading text-lg mb-4">Window statistics</h2>
          <div className="space-y-3">
            <div className="flex items-baseline justify-between border-b border-[var(--border)] pb-3">
              <span className="lbl">T+45 mean fare</span>
              <span className="font-mono-num text-lg font-medium">₹{national.curve[0].fare.toLocaleString("en-IN")}</span>
            </div>
            <div className="flex items-baseline justify-between border-b border-[var(--border)] pb-3">
              <span className="lbl">T+1 mean fare</span>
              <span className="font-mono-num text-lg font-medium">₹{national.curve[national.curve.length - 1].fare.toLocaleString("en-IN")}</span>
            </div>
            <div className="flex items-baseline justify-between border-b border-[var(--border)] pb-3">
              <span className="lbl">Avg T+21 premium over T+45</span>
              <span className="font-mono-num text-lg font-medium" style={{ color: "var(--amber)" }}>{formatSigned(national.meanT21, "%")}</span>
            </div>
            <div className="flex items-baseline justify-between border-b border-[var(--border)] pb-3">
              <span className="lbl">Avg T+1 premium over T+45</span>
              <span className="font-mono-num text-lg font-medium" style={{ color: "var(--amber)" }}>{formatSigned(national.meanIncrease, "%")}</span>
            </div>
            <div className="flex items-baseline justify-between">
              <span className="lbl">Avg elasticity</span>
              <span className="font-mono-num text-lg font-medium" style={{ color: "var(--teal)" }}>{formatSigned(national.meanElasticity)}</span>
            </div>
          </div>
          <p className="text-xs text-[var(--text-muted)] mt-4 leading-relaxed">
            Elasticity is each route&apos;s slope of log fare on log days to departure; the premiums are each
            route&apos;s T+21 and T+1 fares over T+45 on the same flights. All are averaged across routes, not
            read from the average curve above.
          </p>
        </Card>
      </div>

      <Card className="!p-0 overflow-hidden">
        <div className="p-6 pb-4">
          <h2 className="font-heading text-lg">Fare by route and lead time</h2>
          <p className="lbl mt-1">All tracked routes · select a route to open its detail</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[1040px]">
            <thead>
              <tr className="border-t border-b border-[var(--border)]">
                <SortableHeader label="ROUTE" sortKey="route" currentKey={sortKey} dir={sortDir} onClick={toggleSort} />
                {HORIZONS.map((h) => (
                  <th key={h} scope="col" className="px-4 py-3 lbl text-right">{h}</th>
                ))}
                <SortableHeader label="T+21 VS T+45" sortKey="premium_t21_pct" currentKey={sortKey} dir={sortDir} onClick={toggleSort} align="right" />
                <SortableHeader label="T+1 VS T+45" sortKey="premium_t1_pct" currentKey={sortKey} dir={sortDir} onClick={toggleSort} align="right" />
                <SortableHeader label="ELASTICITY" sortKey="lead_time_elasticity" currentKey={sortKey} dir={sortDir} onClick={toggleSort} align="right" />
                <th scope="col" className="px-4 py-3 lbl text-center w-40">T+1 PREMIUM</th>
              </tr>
            </thead>
            <tbody>
              {tableData.map((d) => (
                <tr
                  key={d.route}
                  onClick={() => router.push(`/routes/${d.route}`)}
                  className="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--bg)] cursor-pointer transition-colors"
                >
                  <td className="px-4 py-3 font-medium font-mono-num">
                    <Link href={`/routes/${d.route}`} className="hover:underline">
                      {d.route}
                    </Link>
                  </td>
                  {HORIZONS.map((h) => (
                    <td key={h} className="px-4 py-3 text-right font-mono-num">
                      ₹{d.fare_by_horizon?.[h]?.toLocaleString("en-IN") ?? "—"}
                    </td>
                  ))}
                  <td className="px-4 py-3 text-right font-mono-num">
                    {formatSigned(d.premium_t21_pct, "%")}
                  </td>
                  <td className="px-4 py-3 text-right font-mono-num font-medium" style={{ color: "var(--amber)" }}>
                    {formatSigned(d.premium_t1_pct, "%")}
                  </td>
                  <td className="px-4 py-3 text-right font-mono-num">
                    {formatSigned(d.lead_time_elasticity)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="h-2 rounded-sm bg-[var(--border)] overflow-hidden" aria-hidden="true">
                      <div
                        className="h-2 rounded-sm"
                        style={{
                          width: `${((d.premium_t1_pct ?? 0) / maxIncrease) * 100}%`,
                          background: "var(--amber)",
                        }}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </AppShell>
  );
}
