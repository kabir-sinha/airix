"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { DEFINITION } from "@/lib/glossary";
import { change as changeOf } from "@/lib/format";

/** A block: title (with an optional glossary term), one muted sub-line, a period stamp, content. */
export function Card({ title, term, subtitle, stamp, actions, children, className = "" }) {
  return (
    <section className={`card flex flex-col ${className}`} aria-label={typeof title === "string" ? title : undefined}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div className="min-w-0">
            {title && (
              <h2 className="t-20 font-semibold flex items-center gap-2">
                {title}
                {term && <InfoTip term={term} />}
              </h2>
            )}
            {subtitle && <p className="t-14 muted mt-1">{subtitle}</p>}
            {stamp && <p className="t-12 muted mt-1">{stamp}</p>}
          </div>
          {actions}
        </div>
      )}
      <div className="flex-1 min-w-0">{children}</div>
    </section>
  );
}

/** "i" button with a short definition and a link to the Glossary. Esc or a click outside closes it. */
export function InfoTip({ term }) {
  const entry = DEFINITION[term];
  const [open, setOpen] = useState(false);
  const id = useId();
  const box = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    const onClick = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  if (!entry) return null;
  return (
    <span ref={box} className="relative inline-flex">
      <button
        type="button"
        aria-label={`What is ${entry.term}?`}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center justify-center w-6 h-6 rounded-full border t-12 font-semibold"
        style={{ borderColor: "var(--input-border)", color: "var(--muted)", background: "var(--surface)" }}
      >
        i
      </button>
      {open && (
        <span id={id} role="dialog" aria-label={entry.term} className="popover left-0 top-8">
          <strong className="block mb-1">{entry.term}</strong>
          {entry.text}{" "}
          <Link href={`/glossary#${entry.id}`} className="underline">Glossary</Link>
        </span>
      )}
    </span>
  );
}

/** A labelled metric: name (with popover), value, optional change and note. */
export function Metric({ label, term, value, delta, note, size = "t-24" }) {
  return (
    <div className="card metric">
      <p className="t-14 muted flex items-center gap-2">
        {label}
        {term && <InfoTip term={term} />}
      </p>
      <p className={`${size} font-semibold num mt-2`}>{value}</p>
      {delta !== undefined && <Change value={delta} className="t-14 mt-1" unit=" points" />}
      {note && <p className="t-12 muted mt-1">{note}</p>}
    </div>
  );
}

/** A signed change with an arrow; rise and fall colours mark direction only. */
export function Change({ value, digits = 1, unit = "", className = "" }) {
  const c = changeOf(value, digits, unit);
  return (
    <span className={`num ${c.tone === "flat" ? "muted" : c.tone} ${className}`}>
      {c.arrow && <span aria-hidden="true">{c.arrow} </span>}
      {c.text}
      {c.tone !== "flat" && <span className="sr-only">{c.tone === "rise" ? " (up)" : " (down)"}</span>}
    </span>
  );
}

/** A skeleton block of fixed height, so the final layout does not move. */
export function Skeleton({ height = 16, width = "100%", className = "" }) {
  return <div className={`skeleton ${className}`} style={{ height, width }} aria-hidden="true" />;
}

/** Placeholder for a whole page: renders nothing visible while waiting, a skeleton after 150 ms. */
export function PageSkeleton({ phase, children }) {
  return (
    <div aria-busy="true" aria-live="polite" style={{ visibility: phase === "wait" ? "hidden" : "visible" }}>
      <span className="sr-only">Loading</span>
      {children}
    </div>
  );
}

/** Skeleton card with a title line and a block of the given height. */
export function SkeletonCard({ height = 240 }) {
  return (
    <div className="card">
      <Skeleton height={24} width="40%" />
      <Skeleton height={16} width="60%" className="mt-2" />
      <Skeleton height={height} className="mt-4" />
    </div>
  );
}

/** Message for a page whose data could not be loaded. */
export function LoadError({ what = "this page" }) {
  return (
    <div className="card" role="alert">
      <h2 className="t-20 font-semibold">Could not load {what}</h2>
      <p className="t-14 muted mt-2">The API and the published snapshot are both unavailable.</p>
      <button type="button" className="btn mt-4" onClick={() => window.location.reload()}>Retry</button>
    </div>
  );
}

/** Column header that sorts the table: a button inside the header cell, with aria-sort. */
export function SortableHeader({ label, sortKey, currentKey, dir, onClick, align = "left" }) {
  const active = currentKey === sortKey;
  return (
    <th scope="col" aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"} className={align === "right" ? "r" : ""}>
      <button type="button" onClick={() => onClick(sortKey)} className="hover:underline">
        {label}
        <span aria-hidden="true">{active ? (dir === "asc" ? " ↑" : " ↓") : ""}</span>
      </button>
    </th>
  );
}

/** Shared chart styling. */
export const axisStyle = { stroke: "var(--muted)", fontSize: 12, tickLine: false };
export const tooltipStyle = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--input-border)", borderRadius: 8, fontSize: 14, color: "var(--text)" },
  labelStyle: { color: "var(--muted)" },
};
