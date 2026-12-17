"use client";

import AppShell from "@/components/AppShell";
import { Card, InfoTip, LoadError, PageSkeleton, SkeletonCard } from "@/components/ui";
import { fetchJson, fetchSummary } from "@/lib/api";
import { count, fixed, longDate } from "@/lib/format";
import { COLLECTION } from "@/lib/sources";
import { useLoad } from "@/lib/useLoad";

const SUBTITLE = "What happened to every quote collected, and why.";

/** Statuses in plain words, with neutral colours (no direction meaning). */
const GROUPS = [
  { status: "Valid", label: "Used as collected", colour: "var(--bar-1)", note: "Entered the index as quoted." },
  { status: "Imputed", label: "Filled in", colour: "var(--bar-2)", term: "imputed-quote", note: "Sold out or missing; estimated from comparable fares." },
  { status: "Flagged", label: "Replaced", colour: "var(--bar-3)", term: "flagged-quote", note: "Implausible next to similar fares; kept on record, estimated in the index." },
  { status: "Excluded", label: "Removed", colour: "var(--bar-4)", note: "Duplicates; only the first quote counts." },
];

export default function DataQuality() {
  const { data, error, phase } = useLoad(() => Promise.all([fetchSummary(), fetchJson("/api/data-quality")]));

  if (error) return <AppShell title="Data quality"><LoadError what="data quality" /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title="Data quality" subtitle={SUBTITLE} stamp=" ">
        <PageSkeleton phase={phase}><div className="space-y-6"><SkeletonCard height={120} /><SkeletonCard height={400} /></div></PageSkeleton>
      </AppShell>
    );
  }

  const [summary, q] = data;
  const total = q.total_observations;
  const stamp = `All collection days to ${longDate(summary.latest_date)}`;
  const reasons = Object.entries(q.by_reason).sort((a, b) => b[1] - a[1]);

  return (
    <AppShell title="Data quality" subtitle={SUBTITLE} stamp={stamp}>
      <Card title="Chart 1. Every quote" subtitle={`${count(total)} quotes, by what the index did with them.`} stamp={stamp} source={COLLECTION}>
        <div className="flex h-8 w-full overflow-hidden rounded-md gap-0.5" role="img"
          aria-label={GROUPS.map((g) => `${g.label} ${count(q.by_status[g.status] || 0)}`).join(", ")}>
          {GROUPS.map((g) => {
            const n = q.by_status[g.status] || 0;
            return n ? <div key={g.status} style={{ width: `${(n / total) * 100}%`, background: g.colour, minWidth: 4 }} /> : null;
          })}
        </div>
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 mt-6">
          {GROUPS.map((g) => {
            const n = q.by_status[g.status] || 0;
            return (
              <li key={g.status} className="flex gap-3">
                <span aria-hidden="true" className="mt-1 inline-block w-3 h-3 rounded-sm shrink-0 border hairline" style={{ background: g.colour }} />
                <div>
                  <p className="t-14 font-semibold flex items-center gap-2">{g.label}{g.term && <InfoTip term={g.term} />}</p>
                  <p className="t-20 num">{count(n)} <span className="t-14 muted">{fixed((n / total) * 100, 1)}%</span></p>
                  <p className="t-12 muted">{g.note}</p>
                </div>
              </li>
            );
          })}
        </ul>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_2fr] items-stretch">
        <Card title="Table 1. Reasons" subtitle="Why quotes were filled in or replaced." stamp={stamp} source={COLLECTION}>
          <div className="overflow-x-auto">
          <table className="data-table">
            <caption className="sr-only">Reasons</caption>
            <tbody>
              {reasons.map(([reason, n]) => (
                <tr key={reason}>
                  <td style={{ whiteSpace: "normal" }}>{reason}</td>
                  <td className="r num">{count(n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </Card>

        <Card title="Table 2. By route" subtitle="Quotes per route by what the index did with them." stamp={stamp} source={COLLECTION}>
          <div className="overflow-x-auto">
            <table className="data-table">
              <caption className="sr-only">Quotes by route and status</caption>
              <thead>
                <tr>
                  <th scope="col">Route</th>
                  {GROUPS.map((g) => <th key={g.status} scope="col" className="r">{g.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {Object.keys(q.by_route).sort().map((route) => (
                  <tr key={route}>
                    <th scope="row" className="num" style={{ color: "var(--text)" }}>{route}</th>
                    {GROUPS.map((g) => <td key={g.status} className="r num">{count(q.by_route[route][g.status] || 0)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
