import AppShell from "@/components/AppShell";

export const metadata = { title: "Privacy" };

const POINTS = [
  ["No accounts", "There is nothing to sign up for or sign in to."],
  ["No cookies", "The site sets no cookies."],
  ["No analytics or trackers", "No visit is measured, logged for profiling or shared."],
  ["No downloaded fonts or third-party scripts", "The site uses your device's own fonts and downloads none; its scripts are served with the site, and the pages make no requests to other services."],
  ["No forms", "The site collects nothing you type."],
  ["No personal data", "The fare data contain flights and prices only, never passengers."],
  ["One setting on your device", "Your theme choice is kept in your browser's local storage under one key, airix-theme. Clearing site data removes it."],
];

export default function Privacy() {
  return (
    <AppShell title="Privacy" subtitle="What this site does with your data: nothing.">
      <section className="card">
        <dl className="grid gap-4 sm:grid-cols-[260px_1fr]">
          {POINTS.map(([term, text]) => (
            <div key={term} className="contents">
              <dt className="t-16 font-semibold">{term}</dt>
              <dd className="t-16">{text}</dd>
            </div>
          ))}
        </dl>
        <p className="t-16 mt-6">
          The published site is hosted on GitHub Pages, and GitHub may log visitors&apos; IP addresses for security
          purposes, which AIRIX cannot see. See{" "}
          <a href="https://docs.github.com/en/pages/getting-started-with-github-pages/about-github-pages" className="underline" rel="noopener noreferrer">GitHub&apos;s Pages documentation</a>
          {" "}and the{" "}
          <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement" className="underline" rel="noopener noreferrer">GitHub General Privacy Statement</a>.
        </p>
      </section>
      <section className="card">
        <h2 className="t-20 font-semibold">Contact</h2>
        <p className="t-16 mt-2">
          To report a privacy or security concern, use the repository&apos;s private security reporting on GitHub.
        </p>
      </section>
    </AppShell>
  );
}
