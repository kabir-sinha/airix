import Script from "next/script";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import "./globals.css";
import { PAGES } from "@/lib/site";

export const metadata = {
  title: { default: "AIRIX — airfare price index", template: "%s · AIRIX" },
  description: "AIRIX, a price index for Indian domestic airfares: AIRIX-21 headline and all-horizon composite.",
};

// Content-Security-Policy for the static GitHub Pages site. script-src needs
// 'unsafe-inline': the export writes per-page inline scripts (the page data and
// the theme setting) whose hashes change with every build and page.
const CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'none'",
].join("; ");

export default function RootLayout({ children }) {
  return (
    <html lang="en-IN" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head>
        {PAGES && <meta httpEquiv="Content-Security-Policy" content={CSP} />}
        <meta name="referrer" content="no-referrer" />
        <Script id="theme-init" strategy="beforeInteractive">
          {`
            try {
              const saved = localStorage.getItem('airix-theme');
              const theme = saved || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
              if (theme === 'dark') document.documentElement.classList.add('dark');
            } catch (e) {}
          `}
        </Script>
      </head>
      <body className="antialiased">{children}</body>
    </html>
  );
}
