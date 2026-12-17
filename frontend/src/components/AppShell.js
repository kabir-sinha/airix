"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { fetchSummary, onSnapshotChange } from "@/lib/api";
import { longDate, shortDate } from "@/lib/format";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/routes", label: "Routes" },
  { href: "/booking-window", label: "Booking window" },
  { href: "/data-quality", label: "Data quality" },
  { href: "/method", label: "Method" },
  { href: "/data", label: "Data" },
  { href: "/glossary", label: "Glossary" },
  { href: "/about", label: "About" },
  { href: "/privacy", label: "Privacy" },
];

function SunIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  );
}

function subscribeTheme(callback) {
  const observer = new MutationObserver(callback);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}
const isDark = () => document.documentElement.classList.contains("dark");

/** Icon button; switches theme instantly (no colour transition) and remembers it in one localStorage key. */
export function ThemeToggle() {
  const dark = useSyncExternalStore(subscribeTheme, isDark, () => false);
  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("airix-theme", next ? "dark" : "light");
    } catch {
      // storage unavailable: the choice lasts for this page only
    }
  }
  return (
    <button type="button" className="icon-btn" onClick={toggle} aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}>
      {dark ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}

function SnapshotBadge() {
  const [fromSnapshot, setFromSnapshot] = useState(false);
  const [date, setDate] = useState(null);
  useEffect(() => onSnapshotChange(setFromSnapshot), []);
  useEffect(() => {
    if (fromSnapshot) fetchSummary().then((s) => setDate(s.latest_date), () => {});
  }, [fromSnapshot]);
  if (!fromSnapshot) return null;
  return (
    <span role="status" className="t-12 muted inline-flex items-center gap-2 border hairline rounded-full px-2 py-0.5 sm:px-3 sm:py-1 whitespace-nowrap">
      <span aria-hidden="true" className="inline-block w-2 h-2 rounded-full" style={{ background: "var(--muted)" }} />
      <span className="sm:hidden">Snapshot{date ? ` · ${shortDate(date)}` : ""}</span>
      <span className="hidden sm:inline">Published snapshot{date ? ` · data to ${longDate(date)}` : ""}</span>
    </span>
  );
}

/**
 * Page frame: sidebar navigation, a header with the page title, one muted
 * sub-line and a period stamp, and the page content.
 */
export default function AppShell({ title, subtitle, stamp, children }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const isActive = (href) => pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 btn">
        Skip to content
      </a>

      <aside className="border-b lg:border-b-0 lg:border-r hairline lg:min-h-screen" style={{ background: "var(--surface)" }}>
        <div className="flex items-center justify-between px-6 py-4 lg:py-6">
          <Link href="/" className="no-underline">
            <span className="t-20 font-semibold tracking-tight">AIRIX</span>
            <span className="block t-12 muted">Airfare price index</span>
          </Link>
          <button
            type="button"
            className="btn lg:hidden"
            aria-expanded={menuOpen}
            aria-controls="main-nav"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            Menu
          </button>
        </div>
        <nav id="main-nav" aria-label="Main" className={`${menuOpen ? "block" : "hidden"} lg:block px-3 pb-4`}>
          <ul className="space-y-1">
            {NAV.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={isActive(item.href) ? "page" : undefined}
                  className="block rounded-md px-3 py-2 t-14 no-underline hover:bg-[var(--bg)]"
                  style={isActive(item.href) ? { background: "var(--bg)", fontWeight: 600 } : undefined}
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </aside>

      <div className="min-w-0">
        <header className="flex flex-wrap items-start justify-between gap-4 px-4 sm:px-8 pt-8 pb-4">
          <div className="min-w-0">
            <h1 className="t-32 font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="t-16 muted mt-1">{subtitle}</p>}
            {stamp && <p className="t-14 muted mt-1">{stamp}</p>}
          </div>
          <div className="flex items-center gap-2 sm:gap-3">
            <SnapshotBadge />
            <span className="t-12 muted border hairline rounded-full px-2 py-0.5 sm:px-3 sm:py-1 whitespace-nowrap">
              <span className="sm:hidden">Demo data</span>
              <span className="hidden sm:inline">Demonstration dataset</span>
            </span>
            <ThemeToggle />
          </div>
        </header>
        <main id="main" className="px-4 sm:px-8 pb-16 space-y-6">
          {children}
        </main>
      </div>
    </div>
  );
}
