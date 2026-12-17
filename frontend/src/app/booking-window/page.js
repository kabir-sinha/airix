"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import AppShell from "@/components/AppShell";
import { axisStyle, Card, lastPointDot, LoadError, Metric, PageSkeleton, Skeleton, SkeletonCard, SortableHeader, tooltipStyle } from "@/components/ui";
import { fetchAllRouteDetails, fetchSummary } from "@/lib/api";
import { compareRows, count, fixed, longDate, regularTicks, rupees, signedPct } from "@/lib/format";
import { COLLECTION } from "@/lib/sources";
import { useAnimateOnce, useLoad } from "@/lib/useLoad";

const HORIZONS = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"];
const SUBTITLE = "How fares rise as departure nears, from 45 days to 1 day ahead, on the same flights.";
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;

export default function BookingWindow() {
  const { data, error, phase } = useLoad(() => Promise.all([fetchSummary(), fetchAllRouteDetails()]));
  const [sortKey, setSortKey] = useState("premium_t1_pct");
  const [dir, setDir] = useState("desc");
  const animate = useAnimateOnce();
  const rows = useMemo(() => (data ? [...data[1]].sort((a, b) => compareRows(a, b, sortKey, dir)) : []), [data, sortKey, dir]);

  if (error) return <AppShell title="Booking window"><LoadError what="booking-window data" /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title="Booking window" subtitle={SUBTITLE} stamp=" ">
        <PageSkeleton phase={phase}>
          <div className="space-y-6">
            <div className="grid gap-6 sm:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="card"><Skeleton height={64} /></div>)}</div>
            <SkeletonCard height={280} />
            <SkeletonCard height={400} />
          </div>
        </PageSkeleton>
      </AppShell>
    );
  }

  const [summary, details] = data;
  const latest = longDate(summary.latest_date);
  const curve = HORIZONS.map((h) => ({ horizon: h, fare: Math.round(mean(details.map((d) => d.fare_by_horizon[h]).filter((v) => v != null))) }));
  const ticks = regularTicks(0, Math.max(...curve.map((c) => c.fare)) * 1.1);
  const sortBy = (key) => {
    if (key === sortKey) setDir(dir === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDir(key === "route" ? "asc" : "desc"); }
  };
  const header = (label, key, right = true) => (
    <SortableHeader label={label} sortKey={key} currentKey={sortKey} dir={dir} onClick={sortBy} align={right ? "right" : "left"} />
  );

  return (
    <AppShell title="Booking window" subtitle={SUBTITLE} stamp={`Latest day, ${latest}`}>
      <div className="grid gap-6 sm:grid-cols-3 items-stretch">
        <Metric label="T+21 premium" value={signedPct(mean(details.map((d) => d.premium_t21_pct)))} note="Average over routes, same flights, over T+45" />
        <Metric label="T+1 premium" term="t1-premium" value={signedPct(mean(details.map((d) => d.premium_t1_pct)))} note="Average over routes, same flights, over T+45" />
        <Metric label="Lead-time elasticity" term="lead-time-elasticity" value={fixed(mean(details.map((d) => d.lead_time_elasticity)), 3)} note="Average over routes" />
      </div>

      <Card title="Chart 1. Average fare by booking window" subtitle="Mean of the routes' geometric-mean fares at each window."
        stamp={`Latest day, ${latest}`} source={COLLECTION}>
        <div style={{ height: 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={curve} margin={{ top: 8, right: 32, bottom: 24, left: 16 }}>
              <CartesianGrid stroke="var(--hairline)" vertical={false} />
              <XAxis dataKey="horizon" {...axisStyle} padding={{ left: 16, right: 16 }}
                label={{ value: "Days before departure", position: "insideBottom", offset: -16, fill: "var(--muted)", fontSize: 12 }} />
              <YAxis {...axisStyle} ticks={ticks} domain={[0, ticks[ticks.length - 1]]} width={72} tickFormatter={(v) => `₹${count(v)}`}
                label={{ value: "Fare (₹)", angle: -90, position: "insideLeft", offset: -8, fill: "var(--muted)", fontSize: 12, style: { textAnchor: "middle" } }} />
              <Tooltip {...tooltipStyle} formatter={(v) => [rupees(v), "Average fare"]} />
              <Line type="linear" dataKey="fare" stroke="var(--accent)" strokeWidth={2} dot={lastPointDot(curve.length)} activeDot={{ r: 3.5 }} isAnimationActive={animate} animationDuration={250} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card title="Table 1. Fares by route and window" subtitle="Geometric-mean fare at each window; premiums on the same flights."
        stamp={`Latest day, ${latest}`} source={COLLECTION}>
        <div className="overflow-x-auto">
          <table className="data-table">
            <caption className="sr-only">Fares by route and booking window</caption>
            <thead>
              <tr>
                {header("Route", "route", false)}
                {HORIZONS.map((h) => <th key={h} scope="col" className="r">{h}</th>)}
                {header("T+21 premium", "premium_t21_pct")}
                {header("T+1 premium", "premium_t1_pct")}
                {header("Elasticity", "lead_time_elasticity")}
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.route}>
                  <th scope="row" className="num" style={{ color: "var(--text)" }}>
                    <Link href={`/routes/${d.route}`} className="underline underline-offset-2">{d.route}</Link>
                  </th>
                  {HORIZONS.map((h) => <td key={h} className="r num">{rupees(d.fare_by_horizon[h])}</td>)}
                  <td className="r num">{signedPct(d.premium_t21_pct)}</td>
                  <td className="r num">{signedPct(d.premium_t1_pct)}</td>
                  <td className="r num">{fixed(d.lead_time_elasticity, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </AppShell>
  );
}
