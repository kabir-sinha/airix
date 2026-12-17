"use client";

import Link from "next/link";
import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import AppShell from "@/components/AppShell";
import {
  axisStyle, Card, Change, InfoTip, lastPointDot, LoadError, Metric, PageSkeleton, Skeleton, SkeletonCard, tooltipStyle,
} from "@/components/ui";
import { fetchJson, fetchSummary } from "@/lib/api";
import { count, fixed, indexValue, longDate, monthName, regularTicks, shortDate } from "@/lib/format";
import { useAnimateOnce, useLoad } from "@/lib/useLoad";

const CHART_HEIGHT = 300;

export default function Overview() {
  const { data, error, phase } = useLoad(() => Promise.all([
    fetchSummary(),
    fetchJson("/api/contributions"),
    fetchJson("/api/heatmap?freq=weekly"),
  ]));

  if (error) return <AppShell title="Overview"><LoadError what="the overview" /></AppShell>;
  if (phase !== "ready") return <OverviewSkeleton phase={phase} />;

  const [summary, contributions, heatmap] = data;
  const latest = longDate(summary.latest_date);
  return (
    <AppShell title="Overview" subtitle="How domestic airfares compare with the base week, 1–7 July 2026." stamp={`Latest day, ${latest}`}>
      <Hero summary={summary} latest={latest} />
      <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4 items-stretch">
        <Metric label="AIRIX composite" term="airix-composite" value={indexValue(summary.current_airix)}
          delta={summary.change_vs_previous} />
        <Metric label="Routes" value={count(summary.routes_tracked)} note="City pairs in the basket" />
        <Metric label="Quotes" value={count(summary.observations)} note="Fares collected, all days" />
        <Metric label="Used as collected" value={`${fixed(summary.data_quality_pct, 1)}%`} note="Share of quotes used unchanged" />
      </div>
      <Trend />
      <Contributions rows={contributions} latest={latest} />
      <Heatmap data={heatmap} />
      <HowItWorks />
    </AppShell>
  );
}

function Hero({ summary, latest }) {
  const gap = summary.airix_21 - 100;
  const rounded = Number(gap.toFixed(1));
  const sentence = rounded === 0
    ? "Fares are at the base-week level"
    : `Fares are ${fixed(Math.abs(gap), 1)}% ${rounded > 0 ? "above" : "below"} the base week`;
  return (
    <section className="card" aria-label="AIRIX-21">
      <p className="t-14 muted flex items-center gap-2">
        AIRIX-21 <InfoTip term="airix-21" />
      </p>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-2 mt-2">
        <p className="t-56 font-semibold num">{indexValue(summary.airix_21)}</p>
        <Change value={summary.airix_21_change_vs_previous} unit=" points on the day" className="t-16 pb-1" />
      </div>
      <p className="t-20 mt-4">{sentence}, for flights booked 21 days ahead.</p>
      <p className="t-14 muted mt-1">Data to {latest} · base week = 100 <InfoTip term="index-points" /></p>
    </section>
  );
}

const FREQS = [
  { key: "daily", label: "Daily", stamp: (d) => `Latest day, ${longDate(d)}`, axis: "Date" },
  { key: "weekly", label: "Weekly", stamp: (d) => `Week ending ${longDate(d)}`, axis: "Week ending" },
  { key: "monthly", label: "Monthly", stamp: (d) => `Month to ${longDate(d)}`, axis: "Month" },
];

function Trend() {
  const [freq, setFreq] = useState("weekly");
  const { data, error, phase } = useLoad(() => fetchJson(`/api/index/history?freq=${freq}`), [freq]);
  const animate = useAnimateOnce();
  const spec = FREQS.find((f) => f.key === freq);

  const values = (data || []).flatMap((d) => [d.airix_21, d.airix]).filter((v) => v != null);
  const ticks = regularTicks(Math.floor(Math.min(...values) - 0.5), Math.ceil(Math.max(...values) + 0.5));
  const xTicks = freq === "daily" ? (data || []).filter((_, i) => i % 7 === 0).map((d) => d.date) : undefined;
  const xFormat = freq === "monthly" ? monthName : shortDate;

  const toggle = (
    <div role="group" aria-label="Frequency" className="flex gap-4">
      {FREQS.map((f) => (
        <button key={f.key} type="button" className="tab" aria-pressed={freq === f.key} onClick={() => setFreq(f.key)}>
          {f.label}
        </button>
      ))}
    </div>
  );

  return (
    <Card title="Trend" subtitle="AIRIX-21 and the all-horizon composite, in index points." actions={toggle}
      stamp={data && data.length ? spec.stamp(data[data.length - 1].date) : " "}>
      <div style={{ height: CHART_HEIGHT }}>
        {error ? <p className="t-14 muted">The trend could not be loaded.</p>
          : phase !== "ready" ? <Skeleton height={CHART_HEIGHT} />
            : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="var(--hairline)" vertical={false} />
                  <XAxis dataKey="date" {...axisStyle} ticks={xTicks} tickFormatter={xFormat}
                    label={{ value: spec.axis, position: "insideBottom", offset: -16, fill: "var(--muted)", fontSize: 12 }} />
                  <YAxis {...axisStyle} domain={[ticks[0], ticks[ticks.length - 1]]} ticks={ticks} width={56}
                    tickFormatter={(v) => fixed(v, 0)}
                    label={{ value: "Index (base week = 100)", angle: -90, position: "insideLeft", offset: 8, fill: "var(--muted)", fontSize: 12, style: { textAnchor: "middle" } }} />
                  <Tooltip {...tooltipStyle} labelFormatter={(l) => (freq === "monthly" ? monthName(l) : longDate(l))}
                    formatter={(v, name) => [indexValue(v), name]} />
                  <Legend verticalAlign="top" height={28} iconType="plainline" wrapperStyle={{ fontSize: 14, color: "var(--text)" }} />
                  <Line name="AIRIX-21" type="linear" dataKey="airix_21" stroke="var(--accent)" strokeWidth={2}
                    dot={lastPointDot(data.length)} activeDot={{ r: 3.5 }} isAnimationActive={animate} animationDuration={250} />
                  <Line name="AIRIX composite" type="linear" dataKey="airix" stroke="var(--muted)" strokeWidth={1.5}
                    strokeDasharray="5 4" dot={false} isAnimationActive={animate} animationDuration={250} />
                </LineChart>
              </ResponsiveContainer>
            )}
      </div>
    </Card>
  );
}

function Contributions({ rows, latest }) {
  const sorted = [...rows].sort((a, b) => b.contribution_pp - a.contribution_pp);
  const max = Math.max(...sorted.map((r) => Math.abs(r.contribution_pp)), 0.01);
  return (
    <Card title="What moved the composite" stamp={`Latest day, ${latest}`}
      subtitle="Each route's contribution to the day's change in the composite, in index points. It is the day's change, not the route's level.">
      <ul className="space-y-2" aria-label="Contribution by route">
        {sorted.map((r) => {
          const v = r.contribution_pp;
          const width = `${(Math.abs(v) / max) * 50}%`;
          const tone = v > 0 ? "rise" : v < 0 ? "fall" : "flat";
          return (
            <li key={r.route} className="grid grid-cols-[88px_1fr_96px] items-center gap-3 t-14">
              <Link href={`/routes/${r.route}`} className="num whitespace-nowrap underline-offset-2 hover:underline">{r.route}</Link>
              <div className="relative h-4" aria-hidden="true">
                <div className="absolute inset-y-0 left-1/2 w-px" style={{ background: "var(--input-border)" }} />
                {tone !== "flat" && (
                  <div className="absolute inset-y-0 rounded-sm"
                    style={{ background: `var(--${tone})`, width, ...(v > 0 ? { left: "50%" } : { right: "50%" }) }} />
                )}
              </div>
              <Change value={v} digits={2} className="text-right" />
            </li>
          );
        })}
      </ul>
      <p className="t-12 muted mt-4 flex justify-between"><span>◀ pulled the composite down</span><span>pushed it up ▶</span></p>
    </Card>
  );
}

function Heatmap({ data }) {
  if (!data || !data.routes.length) return null;
  const devs = data.matrix.flat().filter((v) => v != null).map((v) => Math.abs(v - 100));
  const maxDev = Math.max(...devs, 1);
  const tint = (v) => {
    if (v == null) return "transparent";
    const share = Math.min(1, Math.abs(v - 100) / maxDev);
    const colour = v >= 100 ? "var(--rise)" : "var(--fall)";
    return `color-mix(in srgb, ${colour} calc(${share} * var(--heat-max)), var(--surface))`;
  };
  const last = data.periods[data.periods.length - 1];
  return (
    <Card title="Routes by week" stamp={`Week ending ${longDate(last)}`}
      subtitle="Each route's index for the week, coloured by distance from the base week (100).">
      <div className="flex flex-wrap items-center gap-3 t-12 muted mb-4" aria-label="Colour scale">
        <span className="num">{indexValue(100 - maxDev)}</span>
        <span className="h-3 w-40 rounded-sm border hairline"
          style={{ background: "linear-gradient(90deg, color-mix(in srgb, var(--fall) var(--heat-max), var(--surface)), var(--surface), color-mix(in srgb, var(--rise) var(--heat-max), var(--surface)))" }} />
        <span className="num">{indexValue(100 + maxDev)}</span>
        <span>▼ below 100 · 100 = base week · above 100 ▲</span>
      </div>
      <div className="overflow-x-auto">
        <table className="data-table">
          <caption className="sr-only">Weekly route index by week ending</caption>
          <thead>
            <tr>
              <th scope="col">Route</th>
              {data.periods.map((p) => <th key={p} scope="col" className="r">{shortDate(p)}</th>)}
            </tr>
          </thead>
          <tbody>
            {data.routes.map((route, i) => (
              <tr key={route}>
                <th scope="row" className="num" style={{ color: "var(--text)" }}>
                  <Link href={`/routes/${route}`} className="hover:underline">{route}</Link>
                </th>
                {data.matrix[i].map((v, j) => (
                  <td key={data.periods[j]} className="r num" style={{ background: tint(v) }}>
                    {indexValue(v)}
                    <span className="sr-only">{v > 100 ? " above base" : v < 100 ? " below base" : ""}</span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

const STEPS = [
  ["Collect", "The same 60 flights on 10 routes are quoted every day at six booking windows, from the panel and the collector."],
  ["Check", "Each quote is kept, filled in or replaced, with a reason; implausible fares are judged on past and same-day data only."],
  ["Index", "Each flight is compared with its own base-week fare; the route index is the geometric mean (Jevons)."],
  ["Weight", "Routes are weighted by DGCA passenger traffic into the all-India figure."],
  ["Publish", "Daily, weekly and monthly values, final when published, with downloads and a data stamp."],
];

function HowItWorks() {
  return (
    <details className="card">
      <summary className="t-16 font-semibold flex items-center justify-between">
        How AIRIX works
        <span aria-hidden="true" className="muted t-14">Show</span>
      </summary>
      <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5 mt-4">
        {STEPS.map(([name, text], i) => (
          <li key={name} className="border-t hairline pt-3">
            <p className="t-14 font-semibold"><span className="muted num">{i + 1}</span> {name}</p>
            <p className="t-14 muted mt-1">{text}</p>
          </li>
        ))}
      </ol>
      <p className="t-14 mt-4"><Link href="/method" className="underline">Method</Link> · <Link href="/glossary" className="underline">Glossary</Link></p>
    </details>
  );
}

function OverviewSkeleton({ phase }) {
  return (
    <AppShell title="Overview" subtitle="How domestic airfares compare with the base week, 1–7 July 2026." stamp=" ">
      <PageSkeleton phase={phase}>
        <div className="space-y-6">
          <div className="card"><Skeleton height={20} width={120} /><Skeleton height={56} width={200} className="mt-2" /><Skeleton height={28} width="60%" className="mt-4" /></div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {[0, 1, 2, 3].map((i) => <div key={i} className="card"><Skeleton height={20} width="50%" /><Skeleton height={32} width="40%" className="mt-2" /></div>)}
          </div>
          <SkeletonCard height={CHART_HEIGHT} />
          <SkeletonCard height={320} />
        </div>
      </PageSkeleton>
    </AppShell>
  );
}
