"use client";

import Link from "next/link";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import AppShell from "@/components/AppShell";
import { axisStyle, Card, Change, LoadError, Metric, PageSkeleton, Skeleton, SkeletonCard, tooltipStyle } from "@/components/ui";
import { fetchJson, fetchSummary } from "@/lib/api";
import { count, fixed, indexValue, longDate, regularTicks, routeCities, routeTitle, rupees, signedPct } from "@/lib/format";
import { COLLECTION } from "@/lib/sources";
import { useAnimateOnce, useLoad } from "@/lib/useLoad";

const HORIZONS = ["T+45", "T+30", "T+21", "T+15", "T+7", "T+1"];
const PARTS = [
  ["base_fare", "Base fare"],
  ["fuel_surcharge", "Fuel surcharge"],
  ["gst", "GST (5%)"],
  ["airport_charges", "Airport charges"],
];

export default function RouteDetail({ route }) {
  const { data, error, phase } = useLoad(() => Promise.all([fetchSummary(), fetchJson(`/api/routes/${route}`)]), [route]);
  const animate = useAnimateOnce();

  const title = routeTitle(route);
  const subtitle = routeCities(route);
  if (error) return <AppShell title={title} subtitle={subtitle}><LoadError what={`route ${title}`} /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title={title} subtitle={subtitle} stamp=" ">
        <PageSkeleton phase={phase}>
          <div className="space-y-6">
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="card"><Skeleton height={64} /></div>)}</div>
            <SkeletonCard height={280} />
          </div>
        </PageSkeleton>
      </AppShell>
    );
  }

  const [summary, d] = data;
  const latest = longDate(summary.latest_date);
  const curve = HORIZONS.map((h) => ({ horizon: h, fare: d.fare_by_horizon[h] }));
  const top = Math.max(...curve.map((c) => c.fare ?? 0));
  const ticks = regularTicks(0, top * 1.1);
  const up = d.contribution_pp > 0;

  return (
    <AppShell title={title} subtitle={subtitle} stamp={`Latest day, ${latest}`}>
      <p className="t-14"><Link href="/routes" className="underline">← All routes</Link></p>
      <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4 items-stretch">
        <Metric label="Route index" term="index-points" value={indexValue(d.current_index)} delta={d.own_index_change} />
        <Metric label="T+21 fare" value={rupees(d.latest_geomean_fare_t21)} note="Geometric mean of T+21 quotes" />
        <Metric label="T+1 premium" term="t1-premium" value={signedPct(d.premium_t1_pct)} note="Same flights, over T+45" />
        <Metric label="Lead-time elasticity" term="lead-time-elasticity" value={fixed(d.lead_time_elasticity, 3)} />
      </div>

      <Card title="What moved this route" stamp={`Latest day, ${latest}`}>
        <ul className="space-y-3 t-16">
          <li>The route index moved <Change value={d.own_index_change} digits={2} unit=" points" /> to {indexValue(d.current_index)}.</li>
          <li>
            With a weight of {fixed(d.basket_weight_pct, 1)}%{d.weight_source ? ` (${d.weight_source})` : ""}, it
            {" "}{d.contribution_pp === 0 ? "left the composite unchanged" : up ? "pushed the composite up by " : "pulled the composite down by "}
            {d.contribution_pp !== 0 && <Change value={Math.abs(d.contribution_pp) * (up ? 1 : -1)} digits={2} unit=" points" />}
            {d.contribution_rank ? `, the ${ordinal(d.contribution_rank)} largest move of ${d.total_routes} routes.` : "."}
          </li>
          <li>Booked one day ahead, the same flights cost {fixed(d.premium_t1_pct, 1)}% more than 45 days ahead; booked 21 days ahead, {fixed(d.premium_t21_pct, 1)}% more.</li>
          <li>
            {d.sold_out_rate_pct === 0
              ? "No quotes on this route were sold out on the day."
              : <>{fixed(d.sold_out_rate_pct, 1)}% of this route&apos;s quotes were sold out on the day.</>}
          </li>
        </ul>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2 items-stretch">
        <Card title="Chart 1. Fare by booking window" subtitle="Geometric mean of the route's quotes at each window." stamp={`Latest day, ${latest}`}
          source={COLLECTION}>
          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={curve} margin={{ top: 24, right: 8, bottom: 24, left: 16 }}>
                <CartesianGrid stroke="var(--hairline)" vertical={false} />
                <XAxis dataKey="horizon" {...axisStyle}
                  label={{ value: "Days before departure", position: "insideBottom", offset: -16, fill: "var(--muted)", fontSize: 12 }} />
                <YAxis {...axisStyle} ticks={ticks} domain={[0, ticks[ticks.length - 1]]} width={64}
                  tickFormatter={(v) => `₹${count(v)}`}
                  label={{ value: "Fare (₹)", angle: -90, position: "insideLeft", offset: -4, fill: "var(--muted)", fontSize: 12, style: { textAnchor: "middle" } }} />
                <Tooltip {...tooltipStyle} cursor={{ fill: "var(--band)" }} formatter={(v) => [rupees(v), "Fare"]} />
                <Bar dataKey="fare" fill="var(--accent)" radius={[2, 2, 0, 0]} isAnimationActive={animate} animationDuration={250}>
                  <LabelList dataKey="fare" position="top" formatter={(v) => rupees(v)} style={{ fill: "var(--text)", fontSize: 12 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Table 1. Fare breakdown" subtitle="Average T+21 fare and its parts." stamp={`Latest day, ${latest}`}
          source={COLLECTION}>
          <table className="data-table">
            <caption className="sr-only">Average T+21 fare breakdown</caption>
            <tbody>
              {PARTS.map(([key, label]) => (
                <tr key={key}><th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{label}</th><td className="r num">{rupees(d.fare_breakdown[key])}</td></tr>
              ))}
              <tr><th scope="row" style={{ color: "var(--text)" }}>Average T+21 fare</th><td className="r num font-semibold">{rupees(d.average_fare_t21)}</td></tr>
            </tbody>
          </table>
          <p className="t-12 muted mt-4">
            Arithmetic averages of the day&apos;s T+21 quotes; the parts add up to the average fare. The T+21 fare above
            ({rupees(d.latest_geomean_fare_t21)}) is a geometric mean, so it is a little lower. A convenience fee of about
            {" "}{rupees(d.convenience_fee_avg)} depends on the booking channel and is not part of the fare.
          </p>
        </Card>
      </div>
    </AppShell>
  );
}

function ordinal(n) {
  const s = ["th", "st", "nd", "rd"];
  const v = n % 100;
  return `${n}${s[(v - 20) % 10] || s[v] || s[0]}`;
}
