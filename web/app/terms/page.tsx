import type { Metadata } from "next";
import Link from "next/link";
import { Contact, LegalPage } from "@/components/LegalPage";
import { repository } from "@/lib/site";

export const metadata: Metadata = { title: "Terms of service" };

export default function Terms() {
  return (
    <LegalPage title="Terms of service">
      <h2>What this site is</h2>
      <p>DissentGate is a free research project about combining fraud detection models. By using the site you agree to these terms. If you don&rsquo;t agree, please don&rsquo;t use it.</p>
      <h2>What it is not</h2>
      <p>It is not a fraud prevention service, and nothing here is financial, legal or security advice. Do not use its output to approve, block or judge real payments or real people.</p>
      <h2>Using the site fairly</h2>
      <ul>
        <li>Do not enter personal, payment or confidential information anywhere on the site.</li>
        <li>Do not try to break in, overload the site or get around its limits. To report a weakness, contact us privately and give us time to fix it.</li>
        <li>Automated access is fine within the published limits.</li>
      </ul>
      <h2>Code, report and data</h2>
      <p>The code is open source under the <a href={`${repository}/blob/main/LICENSE`}>Apache License 2.0</a>, and that licence governs its use. Datasets belong to their authors and have their own licences, some of which forbid commercial use. See <Link href="/data-credits">Data credits</Link>.</p>
      <h2>No guarantee</h2>
      <p>We try to be accurate and we publish known problems, but the site is provided as it is. It may contain errors, change or go offline. As far as the law allows, we are not responsible for losses that come from using it. Nothing here removes rights that the law gives you.</p>
      <h2>Changes</h2>
      <p>If these terms change, the date above changes too, and earlier versions stay visible in the public code history.</p>
      <h2>Contact</h2>
      <Contact />
    </LegalPage>
  );
}
