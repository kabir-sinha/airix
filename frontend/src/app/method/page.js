"use client";

import Link from "next/link";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import AppShell from "@/components/AppShell";
import { axisStyle, Card, lastPointDot, LoadError, Metric, PageSkeleton, Skeleton, SkeletonCard, tooltipStyle } from "@/components/ui";
import { fetchJson, fetchSummary } from "@/lib/api";
import { fixed, indexValue, longDate, monthName, regularTicks, score, shortDate, signedPct } from "@/lib/format";
import { MODEL, withWeights } from "@/lib/sources";
import { useAnimateOnce, useLoad } from "@/lib/useLoad";

const SUBTITLE = "How well the method works, and how much the headline depends on its choices.";
const optional = (p) => p.catch(() => null);

export default function Method() {
  const { data, error, phase } = useLoad(() => Promise.all([
    fetchSummary(),
    fetchJson("/api/backtest"),
    fetchJson("/api/index/history?freq=daily"),
    optional(fetchJson("/api/sensitivity")),
    optional(fetchJson("/api/cpi-comparison")),
  ]));
  const animate = useAnimateOnce();

  if (error) return <AppShell title="Method"><LoadError what="the method results" /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title="Method" subtitle={SUBTITLE} stamp=" ">
        <PageSkeleton phase={phase}>
          <div className="space-y-6">
            <div className="grid gap-6 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="card"><Skeleton height={64} /></div>)}</div>
            <SkeletonCard height={300} /><SkeletonCard height={240} />
          </div>
        </PageSkeleton>
      </AppShell>
    );
  }

  const [summary, backtest, daily, sensitivity, cpi] = data;
  const s = backtest.summary;
  const dates = daily.map((d) => d.date);
  const series = backtest.series.map((r) => ({ ...r, date: dates[r.collection_round - 1] ?? String(r.collection_round) }));
  const values = series.flatMap((r) => [r.computed_airix, r.reference_airix]);
  const ticks = regularTicks(Math.floor(Math.min(...values)), Math.ceil(Math.max(...values)));
  const xTicks = series.filter((_, i) => i % 7 === 0).map((r) => r.date);
  const latest = longDate(summary.latest_date);

  return (
    <AppShell title="Method" subtitle={SUBTITLE} stamp={`Latest day, ${latest}`}>
      <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4 items-stretch">
        <Metric label="Mean absolute error" term="recovery-test" value={score(s.mae)} note="Composite, recovery test, index points" />
        <Metric label="Root mean squared error" value={score(s.rmse)} note="Composite, index points" />
        <Metric label="Bias" value={score(s.bias)} note="Composite, mean error, index points" />
        <Metric label="Days compared" value={s.periods_compared} note={`1 Jul to ${latest}`} />
      </div>

      <Card title="Chart 1. Recovery test" term="recovery-test" stamp={`1 Jul 2026 to ${latest}`} source={MODEL}
        subtitle="Daily AIRIX composite against the simulated true index of the demonstration data, same base (1–7 July = 100).">
        <div style={{ height: 300 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
              <CartesianGrid stroke="var(--hairline)" vertical={false} />
              <XAxis dataKey="date" {...axisStyle} ticks={xTicks} tickFormatter={shortDate}
                label={{ value: "Date", position: "insideBottom", offset: -16, fill: "var(--muted)", fontSize: 12 }} />
              <YAxis {...axisStyle} ticks={ticks} domain={[ticks[0], ticks[ticks.length - 1]]} width={56}
                label={{ value: "Index (base week = 100)", angle: -90, position: "insideLeft", offset: 8, fill: "var(--muted)", fontSize: 12, style: { textAnchor: "middle" } }} />
              <Tooltip {...tooltipStyle} labelFormatter={longDate} formatter={(v, name) => [indexValue(v), name]} />
              <Legend verticalAlign="top" height={28} iconType="plainline" wrapperStyle={{ fontSize: 14, color: "var(--text)" }} />
              <Line name="AIRIX composite" type="linear" dataKey="computed_airix" stroke="var(--accent)" strokeWidth={2} dot={lastPointDot(series.length)} activeDot={{ r: 3.5 }} isAnimationActive={animate} animationDuration={250} />
              <Line name="True index" type="linear" dataKey="reference_airix" stroke="var(--muted)" strokeWidth={1.5} strokeDasharray="5 4" dot={false} isAnimationActive={animate} animationDuration={250} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        {s.airix_21 && <RecoveryErrors composite={s} headline={s.airix_21} />}
      </Card>

      {sensitivity && <Sensitivity data={sensitivity} />}
      {sensitivity?.method_comparison && <Comparison data={sensitivity.method_comparison} />}
      {cpi?.available && cpi.rows?.length > 0 && <CpiComparison data={cpi} />}
      <Basket />
      <Limitations />

      <p className="t-14 muted">
        Full method with formulas: <code className="code">docs/methodology.md</code> in the repository. Terms: <Link href="/glossary" className="underline">Glossary</Link>.
      </p>
    </AppShell>
  );
}

function RecoveryErrors({ composite, headline }) {
  const rows = [["AIRIX-21, headline", "T+21 quotes, 120 matched items", headline], ["AIRIX composite", "All six booking windows, 720 matched items", composite]];
  return (
    <>
      <div className="overflow-x-auto mt-4">
        <table className="data-table">
          <caption className="sr-only">Recovery test errors of AIRIX-21 and the composite, in index points</caption>
          <thead>
            <tr>
              <th scope="col">Error, index points</th><th scope="col">Quotes used</th><th scope="col" className="r">Mean absolute</th>
              <th scope="col" className="r">RMSE</th><th scope="col" className="r">Largest</th><th scope="col" className="r">Bias</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, quotes, m]) => (
              <tr key={name}>
                <th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{name}</th>
                <td style={{ whiteSpace: "normal", minWidth: "9rem" }}>{quotes}</td>
                {["mae", "rmse", "max_error", "bias"].map((k) => <td key={k} className="r num">{score(m[k])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="t-14 muted mt-3">
        The headline uses the T+21 quotes only (120 matched items, the advance-purchase window of CPI 2024, section 3.9) for
        comparability; the composite uses all 720 for precision. The recovery test compares against the demonstration
        model&apos;s own true index.
      </p>
    </>
  );
}

function Basket() {
  return (
    <Card title="Basket and weights">
      <div className="space-y-3 t-14">
        <p>
          Ten city pairs among the six metro hubs: Delhi, Mumbai, Bengaluru, Hyderabad, Chennai and Kolkata. They carry
          19.77% of passenger traffic in the bundled DGCA file for November 2025 to October 2026 (32,639,833 of
          165,131,036 passengers), the window the weights come from.
        </p>
        <p>
          Those weights are retrospective for a July–August 2026 demonstration. A live deployment fixes the basket before the
          reference period. Any basket replaces this one with one command: <code className="code">python pipeline.py --basket FILE</code>.
        </p>
      </div>
    </Card>
  );
}

function Limitations() {
  return (
    <Card title="Limitations">
      <ul className="list-disc pl-5 space-y-2 t-14">
        <li>The fares are demonstration data, not market prices.</li>
        <li>The collector reads the same simulated prices as the panel, so it is not an independent source.</li>
        <li>The recovery test is against the demonstration model&apos;s own true index, not an outside measure of airfares.</li>
        <li>The weights are retrospective: their window ends after the period the index covers.</li>
      </ul>
    </Card>
  );
}

// [formula, weights, channels, label], as in backend/sensitivity.json.
const VARIANTS = [
  ["Jevons", "basket", "all", "Jevons, DGCA weights (published)"],
  ["Dutot", "basket", "all", "Dutot, DGCA weights"],
  ["Carli", "basket", "all", "Carli, DGCA weights"],
  ["Jevons", "equal", "all", "Jevons, equal weights"],
  ["Jevons", "DGCA, July 2025 to June 2026", "all", "Jevons, weights from Jul 2025–Jun 2026 (available before the base week)"],
  ["Jevons", "basket", "without collector", "Jevons, basket weights, without the collector channel"],
];

function Sensitivity({ data }) {
  const value = (index, formula, weights, channels) => data.latest.find((r) => (
    r.index === index && r.formula === formula && r.weights === weights && (r.channels ?? "all") === channels))?.value;
  const variants = VARIANTS.filter(([formula, weights, channels]) => value("AIRIX", formula, weights, channels) != null);
  return (
    <Card title="Table 1. Sensitivity" term="sensitivity" stamp={`Latest day, ${longDate(data.date)}`} source={withWeights()}
      subtitle="The latest value under other elementary formulas and weights, and without the collector's quotes.">
      <div className="overflow-x-auto">
        <table className="data-table">
          <caption className="sr-only">Latest values by formula, weights and channels</caption>
          <thead><tr><th scope="col">Variant</th><th scope="col" className="r">AIRIX-21</th><th scope="col" className="r">AIRIX composite</th></tr></thead>
          <tbody>
            {variants.map(([formula, weights, channels, label]) => (
              <tr key={label}>
                <th scope="row" style={{ color: "var(--text)", fontWeight: 400, whiteSpace: "normal", minWidth: "9rem" }}>{label}</th>
                <td className="r num">{indexValue(value("AIRIX-21", formula, weights, channels))}</td>
                <td className="r num">{indexValue(value("AIRIX", formula, weights, channels))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

const METRICS = [["mae", "Mean absolute error"], ["rmse", "RMSE"], ["bias", "Bias"], ["day_to_day_noise", "Day-to-day noise"]];

function Comparison({ data }) {
  return (
    <Card title="Table 2. Method comparison" stamp={`${data.runs_per_scenario} simulated runs per scenario`}
      source="Simulated runs of the demonstration-data model."
      subtitle="Error against the true index, in index points: version 1.0 method → current method.">
      <div className="overflow-x-auto">
        <table className="data-table">
          <caption className="sr-only">Method comparison by scenario</caption>
          <thead>
            <tr><th scope="col">Scenario</th>{METRICS.map(([k, label]) => <th key={k} scope="col" className="r">{label}</th>)}</tr>
          </thead>
          <tbody>
            {data.scenarios.map((sc) => (
              <tr key={sc.scenario}>
                <th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{sc.description[0].toUpperCase() + sc.description.slice(1)}</th>
                {METRICS.map(([k]) => <td key={k} className="r num">{score(sc["v1.0"][k])} → {score(sc.current[k])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

const ESANKHYIKI = "https://esankhyiki.mospi.gov.in";

function CpiComparison({ data }) {
  const rows = data.rows;
  return (
    <Card title="Table 3. Official CPI Airfare index, All India (Base 2024 = 100)"
      stamp={`${monthName(rows[0].month)} to ${monthName(rows[rows.length - 1].month)}`}
      subtitle={`Consumer Price Index, item Airfare (COICOP 2018 ${data.item_code}), as published, with the Combined change on the previous month computed by AIRIX.`}
      source={<>Ministry of Statistics and Programme Implementation (MoSPI), Government of India, via <a href={ESANKHYIKI} rel="noopener noreferrer" className="underline">eSankhyiki</a>, accessed 17 December 2026; latest month provisional. Month-on-month change computed by AIRIX from the published index.</>}>
      <div className="overflow-x-auto">
        <table className="data-table">
          <caption className="sr-only">Official CPI Airfare index, All India, by sector</caption>
          <thead>
            <tr>
              <th scope="col">Month</th><th scope="col" className="r">Rural</th><th scope="col" className="r">Urban</th>
              <th scope="col" className="r">Combined</th><th scope="col" className="r" style={{ whiteSpace: "normal", minWidth: "7.5rem" }}>Combined, change on previous month (computed by AIRIX)</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.month}>
                <th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{monthName(r.month)}</th>
                <td className="r num">{fixed(r.rural, 2)}</td>
                <td className="r num">{fixed(r.urban, 2)}</td>
                <td className="r num">{fixed(r.combined, 2)}</td>
                <td className="r num">{signedPct(r.combined_change_pct, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="t-14 muted mt-3">The CPI measures airfares once a month; AIRIX is designed to measure the same item daily, by route and booking window. AIRIX&apos;s figures here are demonstration data, so the two are not compared as levels.</p>
    </Card>
  );
}
