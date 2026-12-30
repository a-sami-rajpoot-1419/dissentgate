import type { Metadata } from "next";
import Link from "next/link";
import { Contact, LegalPage } from "@/components/LegalPage";
import { operator, repository } from "@/lib/site";

export const metadata: Metadata = {
  title: "Terms of service",
  description: "The rules for using the DissentGate website, demo, code and documents.",
};

export default function Terms() {
  return (
    <LegalPage title="Terms of service">
      <h2>What this site is</h2>
      <p>
        DissentGate is a free research project about finding card fraud. {operator.name} runs it as a private person,
        not as a company. By using the site you agree to these terms. If you don&rsquo;t agree, please don&rsquo;t use
        it.
      </p>
      <h2>Not for real decisions</h2>
      <p>
        The model learned from simulated payments and no bank has tested it. Do not use its answers to approve, block,
        investigate or judge real payments, accounts or people. Nothing here is financial, legal or security advice.
      </p>
      <h2>Using the site fairly</h2>
      <ul>
        <li>Do not enter personal, payment or confidential information anywhere on the site. No field asks for it.</li>
        <li>Do not try to break in, overload the site or get around its limits.</li>
        <li>
          Programs may read the site at a normal pace. To ask the model many questions,{" "}
          <Link href="/docs/reproduce">run it on your own computer</Link>.
        </li>
        <li>
          If you find a weakness, report it privately and give us time to fix it. The{" "}
          <a href={`${repository}/blob/main/SECURITY.md`}>security page</a> says how.
        </li>
      </ul>
      <h2>What you may reuse</h2>
      <ul>
        <li>
          <strong>Code and released model:</strong> under the{" "}
          <a href={`${repository}/blob/main/LICENSE`}>Apache License 2.0</a>.
        </li>
        <li>
          <strong>The research report:</strong> under{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. You may share and adapt it if you give
          credit.
        </li>
        <li>
          <strong>Datasets:</strong> they belong to their authors, and some may not be used commercially. See{" "}
          <Link href="/data-credits">data credits</Link>.
        </li>
      </ul>
      <p>These licences decide how you may use that material. If they differ from this page, the licence counts.</p>
      <h2>No guarantee</h2>
      <p>
        We try to be accurate and we publish known problems, but the site is provided as it is. It may contain errors,
        change or go offline. As far as the law allows, we are not responsible for losses that come from using it.
        Nothing here removes rights that the law gives you.
      </p>
      <h2>Links to other sites</h2>
      <p>We link to datasets, papers and code run by others. Their own terms apply there.</p>
      <h2>Changes</h2>
      <p>
        If these terms change, the date above changes too. Earlier versions stay visible in the public code history.
      </p>
      <h2>Contact</h2>
      <Contact />
    </LegalPage>
  );
}
