import Link from "next/link";
import AppShell from "@/components/AppShell";

export const metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <AppShell title="Page not found" subtitle="There is no page at this address.">
      <section className="card max-w-xl">
        <p className="t-16">The link may be out of date, or a route code may be mistyped (routes look like DEL-BOM).</p>
        <p className="t-16 mt-4 flex flex-wrap gap-4">
          <Link href="/" className="btn">Go to the overview</Link>
          <Link href="/routes" className="btn">All routes</Link>
        </p>
      </section>
    </AppShell>
  );
}
