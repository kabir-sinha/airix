"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { DEFINITION } from "@/lib/glossary";
import { change as changeOf } from "@/lib/format";

/**
 * A block: title (with an optional glossary term beside it), one muted
 * sub-line, a period stamp, content and an optional source line.
 */
export function Card({ title, term, subtitle, stamp, actions, source, children, className = "" }) {
  return (
    <section className={`card flex flex-col ${className}`} aria-label={typeof title === "string" ? title : undefined}>
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div className="min-w-0">
            {title && (
              <div className="flex items-center gap-1">
                <h2 className="t-16 font-semibold">{title}</h2>
                {term && <InfoTip term={term} />}
              </div>
            )}
            {subtitle && <p className="t-14 muted mt-1">{subtitle}</p>}
            {stamp && <p className="t-12 muted mt-1">{stamp}</p>}
          </div>
          {actions}
        </div>
      )}
      <div className="flex-1 min-w-0">{children}</div>
      {source && <p className="t-13 muted mt-3">Source: {source}</p>}
    </section>
  );
}

// Info box timing and placement (disclosure pattern).
const OPEN_MS = 600; // a mouse resting on the button this long opens the box
const CLOSE_MS = 300; // leaving a hover-opened box closes it after this long
const GAP = 8; // between the button and the box
const EDGE = 8; // the box keeps this far from the viewport edges

/** Closes whichever box is open, so only one is open at a time; openId names its owner. */
let closeCurrent = null;
let openId = null;

const isPointer = (e) => e.pointerType === "mouse" || e.pointerType === "pen";

/**
 * "i" button with a short definition and a link to the Glossary.
 * Closed, hover (opened by a resting mouse) or pinned (opened by a click).
 */
export function InfoTip({ term }) {
  const entry = DEFINITION[term];
  const [mode, setMode] = useState("closed");
  const id = useId();
  const wrap = useRef(null);
  const button = useRef(null);
  const box = useRef(null);
  const openTimer = useRef(null);
  const closeTimer = useRef(null);
  const modeNow = useRef("closed");
  const hovering = useRef(false);
  const restAfterEsc = useRef(false);
  const open = mode !== "closed";

  useEffect(() => {
    modeNow.current = mode;
  }, [mode]);

  const clearTimers = useCallback(() => {
    clearTimeout(openTimer.current);
    clearTimeout(closeTimer.current);
  }, []);

  const close = useCallback(() => {
    clearTimers();
    setMode("closed");
    if (openId === id) {
      closeCurrent = null;
      openId = null;
    }
  }, [clearTimers, id]);

  const show = useCallback((next) => {
    clearTimers();
    if (closeCurrent && openId !== id) closeCurrent();
    closeCurrent = close;
    openId = id;
    setMode(next);
  }, [clearTimers, close, id]);

  useEffect(() => () => {
    clearTimers();
    if (openId === id) {
      closeCurrent = null;
      openId = null;
    }
  }, [clearTimers, id]);

  // Place the box below the button (above if there is no room), clamped to the viewport.
  const place = useCallback(() => {
    const b = button.current;
    const el = box.current;
    if (!b || !el) return;
    const r = b.getBoundingClientRect();
    const vw = document.documentElement.clientWidth;
    const vh = window.innerHeight;
    if (r.bottom < 0 || r.top > vh) {
      close();
      return;
    }
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    const below = r.bottom + GAP + h <= vh - EDGE || r.top - GAP - h < EDGE;
    el.style.left = `${Math.max(EDGE, Math.min(r.left, vw - EDGE - w))}px`;
    el.style.top = `${below ? r.bottom + GAP : r.top - GAP - h}px`;
    el.dataset.side = below ? "below" : "above";
    el.style.visibility = "visible";
  }, [close]);

  useLayoutEffect(() => {
    if (open) place();
  }, [open, place]);

  useEffect(() => {
    if (!open) return undefined;
    let frame = 0;
    const reposition = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };
    const onScroll = (e) => {
      if (e.target === document || e.target === document.documentElement) reposition();
      else if (!(box.current && box.current.contains(e.target))) close();
    };
    const onKey = (e) => {
      if (e.key !== "Escape") return;
      const focusInside = wrap.current && wrap.current.contains(document.activeElement);
      restAfterEsc.current = hovering.current;
      close();
      if (focusInside) button.current?.focus();
    };
    const onPointerDown = (e) => {
      if (wrap.current && !wrap.current.contains(e.target)) close();
    };
    const onBlur = () => {
      if (modeNow.current === "hover") close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointerDown, true);
    document.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", reposition);
    window.addEventListener("blur", onBlur);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointerDown, true);
      document.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", reposition);
      window.removeEventListener("blur", onBlur);
    };
  }, [open, place, close]);

  if (!entry) return null;

  const onPointerEnter = (e) => {
    if (!isPointer(e)) return;
    hovering.current = true;
    if (restAfterEsc.current) return;
    if (modeNow.current === "closed") {
      clearTimeout(openTimer.current);
      openTimer.current = setTimeout(() => show("hover"), OPEN_MS);
    } else {
      clearTimeout(closeTimer.current);
    }
  };
  const onPointerLeave = (e) => {
    if (!isPointer(e)) return;
    hovering.current = false;
    restAfterEsc.current = false;
    clearTimeout(openTimer.current);
    if (modeNow.current === "hover" && !(wrap.current && wrap.current.contains(document.activeElement))) {
      clearTimeout(closeTimer.current);
      closeTimer.current = setTimeout(close, CLOSE_MS);
    }
  };
  const onBlurWithin = (e) => {
    if (e.relatedTarget && wrap.current && !wrap.current.contains(e.relatedTarget)) close();
  };

  return (
    <span ref={wrap} className="info-tip" onPointerEnter={onPointerEnter} onPointerLeave={onPointerLeave} onBlur={onBlurWithin}>
      <button
        ref={button}
        type="button"
        className="info-btn"
        aria-label={`What is ${entry.term}?`}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        data-open={open ? "true" : undefined}
        onClick={() => (modeNow.current === "pinned" ? close() : show("pinned"))}
      >
        <span aria-hidden="true" className="info-glyph">i</span>
      </button>
      {open && (
        <span ref={box} id={id} className="popover" data-side="below" style={{ visibility: "hidden" }}>
          <strong className="popover-term">{entry.term}</strong>
          {entry.text}{" "}
          <Link href={`/glossary#${entry.id}`} className="underline" onClick={close}>Glossary</Link>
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

/** Line-chart dot renderer: a 3.5 px marker on the last point only. */
export function lastPointDot(count, colour = "var(--accent)") {
  return function LastPointDot({ cx, cy, index }) {
    if (index !== count - 1 || cx == null || cy == null) return <g key={`dot-${index}`} />;
    return <circle key={`dot-${index}`} cx={cx} cy={cy} r={3.5} fill={colour} stroke="none" />;
  };
}

/** Shared chart styling. */
export const axisStyle = { stroke: "var(--muted)", fontSize: 12, tickLine: false };
export const tooltipStyle = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--input-border)", borderRadius: 2, fontSize: 14, color: "var(--text)" },
  labelStyle: { color: "var(--muted)" },
};
