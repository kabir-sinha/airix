"use client";

import Link from "next/link";

/** Shown when a page fails to render; the rest of the site keeps working. */
export default function Error({ reset }) {
  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <section className="card max-w-xl" role="alert">
        <h1 className="t-24 font-semibold">This page could not be shown</h1>
        <p className="t-16 muted mt-2">Something went wrong while building the page. Trying again usually works.</p>
        <p className="mt-6 flex flex-wrap gap-4">
          <button type="button" className="btn" onClick={() => reset()}>Retry</button>
          <Link href="/" className="btn">Go to the overview</Link>
        </p>
      </section>
    </main>
  );
}
