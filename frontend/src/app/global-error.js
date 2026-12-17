"use client";

import "./globals.css";
import { BASE_PATH } from "@/lib/site";

/** Shown when the whole site fails to load; replaces the root layout. */
export default function GlobalError({ reset }) {
  return (
    <html lang="en-IN">
      <body>
        <main className="min-h-screen flex items-center justify-center p-6">
          <section className="card max-w-xl" role="alert">
            <h1 className="t-24 font-semibold">AIRIX could not be loaded</h1>
            <p className="t-16 muted mt-2">Something went wrong while loading the site. Trying again usually works.</p>
            <p className="mt-6 flex flex-wrap gap-4">
              <button type="button" className="btn" onClick={() => reset()}>Retry</button>
              <a href={`${BASE_PATH}/`} className="btn">Go to the overview</a>
            </p>
          </section>
        </main>
      </body>
    </html>
  );
}
