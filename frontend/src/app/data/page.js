"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { Card, InfoTip, LoadError, PageSkeleton, SkeletonCard } from "@/components/ui";
import { downloadHref, fetchJson, fetchSummary, onSnapshotChange } from "@/lib/api";
import { indexValue, longDate, monthName } from "@/lib/format";
import { COLLECTION } from "@/lib/sources";
import { useLoad } from "@/lib/useLoad";

const SUBTITLE = "Download the series, see the monthly values and check which build of the data you have.";
const DATASETS = [["series", "All-India series"], ["routes", "Route indices"]];
const FREQS = [["daily", "Daily"], ["weekly", "Weekly"], ["monthly", "Monthly"]];

export default function DataPage() {
  const { data, error, phase } = useLoad(() => Promise.all([
    fetchSummary(), fetchJson("/api/index/history?freq=monthly"), fetchJson("/api/metadata"),
  ]));
  const [fromSnapshot, setFromSnapshot] = useState(false);
  useEffect(() => onSnapshotChange(setFromSnapshot), []);

  if (error) return <AppShell title="Data"><LoadError what="the data page" /></AppShell>;
  if (phase !== "ready") {
    return (
      <AppShell title="Data" subtitle={SUBTITLE} stamp=" ">
        <PageSkeleton phase={phase}><div className="space-y-6"><SkeletonCard height={200} /><SkeletonCard height={160} /></div></PageSkeleton>
      </AppShell>
    );
  }

  const [summary, monthly, meta] = data;
  const v = meta.data_version;
  const latest = longDate(summary.latest_date);

  return (
    <AppShell title="Data" subtitle={SUBTITLE} stamp={`Data to ${latest}`}>
      <div className="grid gap-6 lg:grid-cols-2 items-stretch">
        <Card title="Table 1. Downloads" stamp={`Data to ${latest}`} source={COLLECTION}
          subtitle="AIRIX-21 and the composite, direct and short index, in long form with the data stamp.">
          <div className="overflow-x-auto">
          <table className="data-table">
            <caption className="sr-only">Downloads</caption>
            <thead><tr><th scope="col">Dataset</th><th scope="col">Frequency</th><th scope="col" className="r">Files</th></tr></thead>
            <tbody>
              {DATASETS.flatMap(([dataset, label]) => FREQS.map(([freq, freqLabel]) => (
                <tr key={`${dataset}-${freq}`}>
                  <th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{label}</th>
                  <td>{freqLabel}</td>
                  <td className="r">
                    {["csv", "json"].map((format) => (
                      <a key={format} href={downloadHref(dataset, freq, format, fromSnapshot)} download
                        className="underline underline-offset-2 ml-3" aria-label={`${label}, ${freqLabel.toLowerCase()}, ${format.toUpperCase()}`}>
                        {format.toUpperCase()}
                      </a>
                    ))}
                  </td>
                </tr>
              )))}
            </tbody>
          </table>
          </div>
        </Card>

        <Card title="Table 2. Monthly values" term="short-index" stamp={`Complete months to ${latest}`} source={COLLECTION}
          subtitle="Direct: each month against the base week. Short index: month on month, chained.">
          <div className="overflow-x-auto">
            <table className="data-table">
              <caption className="sr-only">Monthly values</caption>
              <thead>
                <tr><th scope="col">Month</th><th scope="col" className="r">AIRIX-21</th><th scope="col" className="r">AIRIX-21 short</th>
                  <th scope="col" className="r">Composite</th><th scope="col" className="r">Composite short</th></tr>
              </thead>
              <tbody>
                {monthly.map((m) => (
                  <tr key={m.period_start}>
                    <th scope="row" style={{ color: "var(--text)", fontWeight: 400 }}>{monthName(m.period_start)}</th>
                    <td className="r num">{indexValue(m.airix_21)}</td>
                    <td className="r num">{indexValue(m.airix_21_short_index)}</td>
                    <td className="r num">{indexValue(m.airix)}</td>
                    <td className="r num">{indexValue(m.airix_short_index)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="t-12 muted mt-4">Published values are not revised as later data arrive, under a fixed method version and basket.</p>
        </Card>
      </div>

      <Card title="Which data you have" subtitle="Every download carries this stamp; the same quotes and basket always give the same stamp.">
        <dl className="grid gap-4 sm:grid-cols-[200px_1fr] t-14">
          <dt className="muted">Data up to</dt><dd>{longDate(v.data_as_of)}</dd>
          <dt className="muted">Method version</dt><dd>{v.method_version}</dd>
          <dt className="muted">Fingerprint of the cleaned quotes</dt>
          <dd><span className="code">{v.fares_cleaned_sha256}</span><span className="block t-12 muted">SHA-256 of fares_cleaned.csv</span></dd>
          <dt className="muted">Fingerprint of the basket</dt>
          <dd><span className="code">{v.basket_sha256 ?? "Not recorded"}</span><span className="block t-12 muted">SHA-256 of basket.csv, the routes and weights</span></dd>
          <dt className="muted">Classification</dt>
          <dd>COICOP 2018 {meta.classification.item_code} {meta.classification.item}, under {meta.classification.class_code} {meta.classification.class}</dd>
          <dt className="muted flex items-center gap-2">Base period <InfoTip term="base-period" /></dt><dd>1–7 July 2026 = 100</dd>
        </dl>
      </Card>

      <Card title="Licences">
        <ul className="space-y-2 t-14">
          <li>Code: Apache License 2.0.</li>
          <li>Documentation: Apache License 2.0, and Creative Commons Attribution 4.0.</li>
          <li>DGCA traffic data, the route weights and the basket file: Open Database License 1.0, from the india-aviation-traffic dataset (original data: DGCA and the Ministry of Civil Aviation).</li>
          <li>Official CPI Airfare series: Ministry of Statistics and Programme Implementation (MoSPI), via eSankhyiki; reused with attribution under MoSPI&apos;s data dissemination guidelines; AIRIX is not endorsed by MoSPI.</li>
          <li>Fonts: the site uses your device&apos;s own fonts and downloads none.</li>
          <li>Fares are a demonstration dataset; airline names are trademarks of their owners.</li>
        </ul>
      </Card>
    </AppShell>
  );
}
