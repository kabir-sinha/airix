"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import AppShell from "@/components/AppShell";
import { Card, Change, InfoTip, LoadError, PageSkeleton, SkeletonCard, SortableHeader } from "@/components/ui";
import { fetchAllRouteDetails, fetchSummary } from "@/lib/api";
import { compareRows, fixed, indexValue, longDate, rupees, signedPct } from "@/lib/format";
import { withWeights } from "@/lib/sources";
import { useLoad } from "@/lib/useLoad";

const SUBTITLE = "Each route's index against its base week, and what moved it on the latest day.";

export default function RoutesPage() {
  const { data, error, phase } = useLoad(() => Promise.all([fetchSummary(), fetchAllRouteDetails()]));
  const [sortKey, setSortKey] = useState("contribution_pp");
  const [dir, setDir] = useState("desc");
  const [more, setMore] = useState(false);

  const rows = useMemo(() => (data ? [...data[1]].sort((a, b) => compareRows(a, b, sortKey, dir)) : []), [data, sortKey, dir]);

  if (error) return <AppShell title="Routes"><LoadError what="the routes" /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title="Routes" subtitle={SUBTITLE} stamp=" ">
        <PageSkeleton phase={phase}><SkeletonCard height={440} /></PageSkeleton>
      </AppShell>
    );
  }

  const sortBy = (key) => {
    if (key === sortKey) setDir(dir === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDir(key === "route" ? "asc" : "desc"); }
  };
  const header = (label, key, right = true) => (
    <SortableHeader label={label} sortKey={key} currentKey={sortKey} dir={dir} onClick={sortBy} align={right ? "right" : "left"} />
  );

  return (
    <AppShell title="Routes" subtitle={SUBTITLE} stamp={`Latest day, ${longDate(data[0].latest_date)}`}>
      <Card title="Table 1. Route indices" subtitle="Base week = 100. Select a route for its detail."
        source={withWeights(data[1][0]?.weight_source)}
        actions={<button type="button" className="btn" aria-pressed={more} onClick={() => setMore(!more)}>{more ? "Fewer columns" : "More columns"}</button>}>
        <div className="overflow-x-auto">
          <table className="data-table">
            <caption className="sr-only">Route indices on the latest day</caption>
            <thead>
              <tr>
                {header("Route", "route", false)}
                {header("Index", "current_index")}
                {header("Day change", "own_index_change")}
                {header("Contribution (points)", "contribution_pp")}
                {header("Weight", "basket_weight_pct")}
                {more && header("T+21 fare", "latest_geomean_fare_t21")}
                {more && header("T+1 premium", "premium_t1_pct")}
                {more && header("Elasticity", "lead_time_elasticity")}
                {more && header("Sold out", "sold_out_rate_pct")}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.route}>
                  <th scope="row" className="num" style={{ color: "var(--text)" }}>
                    <Link href={`/routes/${r.route}`} className="underline underline-offset-2">{r.route}</Link>
                  </th>
                  <td className="r num">{indexValue(r.current_index)}</td>
                  <td className="r"><Change value={r.own_index_change} digits={2} /></td>
                  <td className="r"><Change value={r.contribution_pp} digits={2} /></td>
                  <td className="r num">{fixed(r.basket_weight_pct, 1)}%</td>
                  {more && <td className="r num">{rupees(r.latest_geomean_fare_t21)}</td>}
                  {more && <td className="r num">{signedPct(r.premium_t1_pct)}</td>}
                  {more && <td className="r num">{fixed(r.lead_time_elasticity, 3)}</td>}
                  {more && <td className="r num">{fixed(r.sold_out_rate_pct, 1)}%</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="t-12 muted mt-4 flex flex-wrap items-center gap-2">
          Contribution: the route&apos;s share of the day&apos;s change in the composite. Weight: <InfoTip term="dgca-weights" />
        </p>
      </Card>
    </AppShell>
  );
}
