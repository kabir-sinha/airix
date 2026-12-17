"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { fetchMetadata, onSnapshotChange } from "@/lib/api";
import { longDate } from "@/lib/format";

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

/** The data stamp (method version, last day of data), loaded once for the info line and the footer. */
function useStamp() {
  const [fromSnapshot, setFromSnapshot] = useState(false);
  const [stamp, setStamp] = useState(null);
  useEffect(() => onSnapshotChange(setFromSnapshot), []);
  useEffect(() => {
    fetchMetadata().then((m) => setStamp(m.data_version), () => {});
  }, []);
  return { fromSnapshot, stamp };
}

const FOOTER_LINKS = [
  { href: "/method", label: "Method" },
  { href: "/data", label: "Data" },
  { href: "/glossary", label: "Glossary" },
  { href: "/about", label: "About" },
  { href: "/privacy", label: "Privacy" },
];

/**
 * Page frame: sidebar navigation; a header with one muted info line, the page
 * title, a sub-line and a period stamp; the page content; a one-line footer.
 */
export default function AppShell({ title, subtitle, stamp: pageStamp, children }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const isActive = (href) => pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));
  const { fromSnapshot, stamp } = useStamp();
  const dataTo = stamp ? longDate(stamp.data_as_of) : null;

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[232px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 btn">
        Skip to content
      </a>

      <aside className="border-b lg:border-b-0 lg:border-r hairline lg:min-h-screen" style={{ background: "var(--surface)" }}>
        <div className="flex items-center justify-between px-6 py-4 lg:py-6">
          <Link href="/" className="no-underline">
            <span className="t-20 font-semibold tracking-tight" style={{ color: "var(--accent)" }}>AIRIX</span>
            <span className="block t-12 muted">Airfare price index</span>
          </Link>
          <div className="flex items-center gap-2 lg:hidden">
            <ThemeToggle />
            <button
              type="button"
              className="btn"
              aria-expanded={menuOpen}
              aria-controls="main-nav"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              Menu
            </button>
          </div>
        </div>
        <nav id="main-nav" aria-label="Main" className={`${menuOpen ? "block" : "hidden"} lg:block pb-4`}>
          <ul>
            {NAV.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={isActive(item.href) ? "page" : undefined}
                  className="block px-6 py-2 t-14 no-underline hover:bg-[var(--band)]"
                  style={isActive(item.href)
                    ? { background: "var(--band)", fontWeight: 600, borderLeft: "3px solid var(--accent)", paddingLeft: 21 }
                    : { borderLeft: "3px solid transparent", paddingLeft: 21 }}
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </aside>

      <div className="min-w-0 max-w-[1200px] w-full">
        <header className="flex items-start justify-between gap-4 px-4 sm:px-8 pt-8 pb-4">
          <div className="min-w-0">
            <p className="t-12 muted mb-2">
              Demonstration dataset, not an official statistic
              {fromSnapshot && dataTo ? ` · Published snapshot, data to ${dataTo}` : ""}
            </p>
            <h1 className="t-32 font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="t-16 muted mt-1">{subtitle}</p>}
            {pageStamp && <p className="t-14 muted mt-1">{pageStamp}</p>}
          </div>
          <div className="hidden lg:flex items-center">
            <ThemeToggle />
          </div>
        </header>
        <main id="main" className="px-4 sm:px-8 pb-16 space-y-6">
          {children}
        </main>
        <footer className="mx-4 sm:mx-8 mb-8 pt-4 border-t hairline t-12 muted flex flex-wrap items-center gap-x-4 gap-y-2">
          <span>{stamp ? `Method version ${stamp.method_version} · data to ${dataTo}` : "\u00a0"}</span>
          <nav aria-label="Footer" className="flex flex-wrap gap-x-4 gap-y-2">
            {FOOTER_LINKS.map((l) => <Link key={l.href} href={l.href} className="underline underline-offset-2">{l.label}</Link>)}
          </nav>
        </footer>
      </div>
    </div>
  );
}
