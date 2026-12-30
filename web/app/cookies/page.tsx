import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage } from "@/components/LegalPage";

export const metadata: Metadata = {
  title: "Cookie policy",
  description: "DissentGate sets no cookies and stores nothing on your device.",
};

export default function Cookies() {
  return (
    <LegalPage title="Cookie policy">
      <h2>Cookies we use</h2>
      <p>
        None. The site does not store cookies or similar records on your device, which is why there is no cookie banner.
        Your score in the demo lives only in the open page and is gone when you leave it.
      </p>
      <p>
        Like any site, it lets your browser keep copies of pages, fonts and images, so that they load faster next time.
        They hold nothing about you.
      </p>
      <h2>If that changes</h2>
      <ul>
        <li>
          <strong>Cookies the site needs to work</strong> would be listed here with their name, purpose and lifetime.
        </li>
        <li>
          <strong>Optional ones, such as for analytics,</strong> would stay off until you agree. Refusing would be as
          easy as accepting, and you could change your mind at any time.
        </li>
      </ul>
      <h2>Other sites</h2>
      <p>
        If you follow a link to another site, such as GitHub or Kaggle, its own cookie rules apply. What we do process
        is in the <Link href="/privacy">privacy policy</Link>.
      </p>
    </LegalPage>
  );
}
