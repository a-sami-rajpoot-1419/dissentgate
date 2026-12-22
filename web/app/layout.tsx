import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { legalPages, operator, repository } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "DissentGate", template: "%s | DissentGate" },
  description: "Research into when agreement between fraud models is enough to act without a person.",
  // Kept out of search results until the owner's details are in place.
  robots: operator ? undefined : { index: false },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#content">Skip to content</a>
        <header>
          <Link href="/" className="name">DissentGate</Link>
          <a href={repository}>Source code</a>
        </header>
        <main id="content">{children}</main>
        <footer>
          <nav aria-label="Legal">
            {legalPages.map((page) => (
              <Link key={page.href} href={page.href}>{page.label}</Link>
            ))}
          </nav>
          <p>Research project. Not a fraud prevention service.</p>
        </footer>
      </body>
    </html>
  );
}
