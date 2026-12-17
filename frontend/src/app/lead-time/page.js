import Link from "next/link";
import AppShell from "@/components/AppShell";

// Renamed in version 1.2. The local server redirects this path; the static
// site, which cannot redirect, shows this page instead.
export const metadata = { title: "Page moved" };

export default function Moved() {
  return (
    <AppShell title="This page has moved">
      <section className="card">
        <p className="t-16">
          It is now <Link href="/booking-window" className="underline">Booking window</Link>.
        </p>
      </section>
    </AppShell>
  );
}
