import AppShell from "@/components/AppShell";
import { GLOSSARY } from "@/lib/glossary";

export const metadata = { title: "Glossary" };

export default function Glossary() {
  return (
    <AppShell title="Glossary" subtitle="The terms used on this site, in one line each.">
      <section className="card">
        <dl className="divide-y" style={{ borderColor: "var(--hairline)" }}>
          {GLOSSARY.map((g) => (
            <div key={g.id} id={g.id} className="grid gap-1 sm:grid-cols-[220px_1fr] py-4 scroll-mt-8 target:bg-[var(--bg)] border-b hairline last:border-b-0">
              <dt className="t-16 font-semibold">{g.term}</dt>
              <dd className="t-16">{g.text}</dd>
            </div>
          ))}
        </dl>
      </section>
    </AppShell>
  );
}
