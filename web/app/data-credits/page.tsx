import type { Metadata } from "next";
import Link from "next/link";
import { DataTable } from "@/components/DataTable";
import { Contact, LegalPage } from "@/components/LegalPage";
import { repository } from "@/lib/site";

export const metadata: Metadata = { title: "Data credits" };

const datasets = [
  {
    name: "CardHistory-Fraud, Toloka",
    url: "https://huggingface.co/datasets/toloka/CardHistory-Fraud",
    use: "Trained and tested the released model; source of the demo cards. Simulated",
    terms: "Apache-2.0",
  },
  {
    name: "TabFormer card transactions, IBM",
    url: "https://github.com/IBM/TabFormer",
    use: "The simulated payments that CardHistory-Fraud builds on",
    terms: "Apache-2.0",
  },
  { name: "GeoNames", url: "https://www.geonames.org", use: "City positions", terms: "CC BY 4.0" },
  {
    name: "IEEE-CIS Fraud Detection",
    url: "https://www.kaggle.com/competitions/ieee-fraud-detection",
    use: "Development tests and a late Kaggle entry",
    terms: "Kaggle competition rules: non-commercial and academic research use, no redistribution",
  },
  {
    name: "Bank Account Fraud (BAF), Feedzai",
    url: "https://www.kaggle.com/datasets/sgpjesus/bank-account-fraud-dataset-neurips-2022",
    use: "Development tests",
    terms: "CC BY-NC-SA 4.0, non-commercial",
  },
  {
    name: "Elliptic Bitcoin transactions",
    url: "https://www.kaggle.com/datasets/ellipticco/elliptic-data-set",
    use: "Chosen for a last test, not used so far",
    terms: "CC BY-NC-ND 4.0, non-commercial",
  },
];

export default function DataCredits() {
  return (
    <LegalPage title="Data credits">
      <p>
        These are the datasets behind the project. The demo and the released files contain six simulated cards from
        CardHistory-Fraud. We republish nothing from the others; follow the links to get them from their authors.
      </p>
      <p>
        DissentGate is not connected to any of these authors or companies, and none of them has checked or approved it.
      </p>
      <DataTable
        caption="Datasets"
        head={["Dataset", "Use", "Licence"]}
        rows={datasets.map((data) => [
          <a key={data.url} href={data.url}>
            {data.name}
          </a>,
          data.use,
          data.terms,
        ])}
      />
      <h2>Ideas and methods</h2>
      <p>
        The papers we built on are listed in the <Link href="/docs/report#references">report</Link>. What is ours and
        what is borrowed is on the <Link href="/findings">findings page</Link>.
      </p>
      <h2>Fonts and software</h2>
      <p>
        The fonts are Familjen Grotesk and Instrument Sans, both under the SIL Open Font License. The site is built with
        Next.js and React, and the model with scikit-learn and NumPy. Every other package is named in the{" "}
        <a href={repository}>public code</a>.
      </p>
      <h2>Is something wrong?</h2>
      <p>If you own something named here and a credit or licence is wrong, email us and we will correct it.</p>
      <Contact />
    </LegalPage>
  );
}
