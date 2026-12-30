import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { MainMenu } from "@/components/MainMenu";
import { fontVariables } from "@/lib/fonts";
import { accounts, author } from "@/lib/author";
import { commit, legalPages, repository, siteUrl } from "@/lib/site";
import "./globals.css";
import styles from "./layout.module.css";

export const metadata: Metadata = {
  authors: [{ name: author.name, url: author.portfolio }],
  openGraph: { siteName: "DissentGate", type: "website" },
  title: { default: "DissentGate", template: "%s | DissentGate" },
  description:
    "A research model that approves a card payment, blocks it or asks a person, by looking at what the card did before.",
  metadataBase: siteUrl,
  alternates: siteUrl ? { canonical: "./" } : undefined,
  // Kept out of search results until launch.
  robots: siteUrl ? undefined : { index: false },
};
export const viewport: Viewport = { themeColor: "#0b2327" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={fontVariables}>
      <body>
        <a className="skip" href="#content">
          Skip to content
        </a>
        <header className={styles.header}>
          <div className={`page ${styles.bar}`}>
            <Link href="/" className={styles.name}>
              <Logo /> DissentGate
            </Link>
            <MainMenu />
          </div>
        </header>
        <main id="content">{children}</main>
        <footer className={styles.footer}>
          <div className="page">
            <div>
              <p>
                Made by <Link href="/about">{author.name}</Link>
              </p>
              <p>A research project on simulated payments. Not a fraud prevention service.</p>
            </div>
            <nav aria-label="The author's accounts">
              {accounts.map((account) => (
                <a key={account.name} href={account.href} rel="me">
                  {account.name}
                </a>
              ))}
            </nav>
            <nav aria-label="Project">
              <a href={repository}>Code on GitHub</a>
              <a href={`${repository}/issues`}>Report a problem</a>
              {commit ? <a href={`${repository}/tree/${commit}`}>Version {commit.slice(0, 7)}</a> : null}
            </nav>
            <nav aria-label="Legal">
              {legalPages.map((page) => (
                <Link key={page.href} href={page.href}>
                  {page.label}
                </Link>
              ))}
            </nav>
          </div>
        </footer>
      </body>
    </html>
  );
}
