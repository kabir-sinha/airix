import AppShell from "@/components/AppShell";
import { LIVE_SITE } from "@/lib/site";

export const metadata = { title: "About" };

export default function About() {
  return (
    <AppShell title="About" subtitle="What AIRIX is, who built it and how it may be used.">
      <div className="grid gap-6 lg:grid-cols-2 items-stretch">
        <section className="card" aria-labelledby="problem">
          <h2 id="problem" className="t-20 font-semibold">Problem statement</h2>
          <p className="t-16 mt-2">
            Smart India Hackathon 2026, problem SIH26056, set by the Ministry of Statistics and Programme
            Implementation: a price index for Indian domestic airfares, built from fares quoted for sale,
            weighted by passenger traffic, published daily, weekly and monthly, with an interface for data users.
          </p>
          <p className="t-16 mt-4">
            AIRIX answers it with a matched-item index: the same flights are priced every day at six booking
            windows and compared with their own base-week fares. The headline, AIRIX-21, follows the 21-day
            advance-purchase window used for airfares in the CPI 2024 series.
          </p>
          <p className="t-16 mt-4">
            Live demonstration:{" "}
            <a href={LIVE_SITE} className="underline" rel="noopener noreferrer">{LIVE_SITE}</a>
          </p>
        </section>
        <section className="card" aria-labelledby="team">
          <h2 id="team" className="t-20 font-semibold">Team</h2>
          <p className="t-16 mt-2">Team AIRIX, Bennett University. Team lead: Kabir Sinha.</p>
          <h2 className="t-20 font-semibold mt-6">Licence</h2>
          <p className="t-16 mt-2">
            Code under the Apache License 2.0. DGCA traffic data and the weights derived from it under the Open
            Database License 1.0. Not affiliated with or endorsed by MoSPI, DGCA or any airline.
          </p>
        </section>
      </div>
      <section className="card" aria-labelledby="a11y">
        <h2 id="a11y" className="t-20 font-semibold">Accessibility</h2>
        <p className="t-16 mt-2">
          This site aims to meet WCAG 2.2 level AA in both its light and dark themes. Every page works with a keyboard
          and shows a visible focus ring; colour is never the only signal, as every change carries a sign and an arrow;
          charts have text equivalents in tables; the layout works down to 360 px wide; and motion is reduced when your
          system asks for it.
        </p>
        <p className="t-16 mt-4">
          If something does not work for you, report it privately on GitHub through the repository&apos;s Security tab (Report a vulnerability). The repository does not take public issues.
        </p>
      </section>
    </AppShell>
  );
}
