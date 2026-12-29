import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { fontVariables } from "@/lib/fonts";
import { accounts, author } from "@/lib/author";
import { legalPages, operator, repository } from "@/lib/site";
import "./globals.css";
import styles from "./layout.module.css";

export const metadata: Metadata = {
  authors: [{ name: author.name, url: author.portfolio }],
  openGraph: { siteName: "DissentGate", type: "website" },
  title: { default: "DissentGate", template: "%s | DissentGate" },
  description:
    "A research model that approves a card payment, blocks it or asks a person, by looking at what the card did before.",
  // Kept out of search results until launch.
  robots: operator ? undefined : { index: false },
};
export const viewport: Viewport = { themeColor: "#0b2327" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={fontVariables}>
      <body>
        <a className="skip" href="#content">Skip to content</a>
        <header className={styles.header}>
          <div className={`page ${styles.bar}`}>
            <Link href="/" className={styles.name}><Logo /> DissentGate</Link>
            <nav aria-label="Main">
              <Link href="/demo">Demo</Link>
              <Link href="/research">Research</Link>
              <Link href="/about">About</Link>
              <a href={repository}>Code</a>
            </nav>
          </div>
        </header>
        <main id="content">{children}</main>
        <footer className={styles.footer}>
          <div className="page">
            <div>
              <p>Made by <Link href="/about">{author.name}</Link></p>
              <p>A research project on simulated payments. Not a fraud prevention service.</p>
            </div>
            <nav aria-label="The author's accounts">
              {accounts.map((account) => <a key={account.name} href={account.href} rel="me">{account.name}</a>)}
            </nav>
            <nav aria-label="Legal">
              {legalPages.map((page) => <Link key={page.href} href={page.href}>{page.label}</Link>)}
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
