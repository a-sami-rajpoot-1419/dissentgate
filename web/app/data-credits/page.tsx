import type { Metadata } from "next";
import { DataTable } from "@/components/DataTable";
import { LegalPage } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Data credits" };

const datasets = [
  { name: "CardHistory-Fraud, Toloka", url: "https://huggingface.co/datasets/toloka/CardHistory-Fraud", use: "Trained and tested the released model; source of the demo cards. Simulated", terms: "Apache-2.0" },
  { name: "TabFormer card transactions, IBM", url: "https://github.com/IBM/TabFormer", use: "The simulated payments that CardHistory-Fraud builds on", terms: "Apache-2.0" },
  { name: "GeoNames", url: "https://www.geonames.org", use: "City positions", terms: "CC BY 4.0" },
  { name: "IEEE-CIS Fraud Detection", url: "https://www.kaggle.com/competitions/ieee-fraud-detection", use: "Development tests and a late Kaggle entry", terms: "Kaggle competition rules: non-commercial and academic research use, no redistribution" },
  { name: "Bank Account Fraud (BAF), Feedzai", url: "https://www.kaggle.com/datasets/sgpjesus/bank-account-fraud-dataset-neurips-2022", use: "Development tests", terms: "CC BY-NC-SA 4.0, non-commercial" },
  { name: "Elliptic Bitcoin transactions", url: "https://www.kaggle.com/datasets/ellipticco/elliptic-data-set", use: "Chosen for a last test, not used so far", terms: "CC BY-NC-ND 4.0, non-commercial" },
];

export default function DataCredits() {
  return (
    <LegalPage title="Data credits">
      <p>These are the datasets behind the project. The demo and the released files contain six simulated cards from CardHistory-Fraud. We republish nothing from the others; follow the links to get them from their authors.</p>
      <DataTable
        caption="Datasets"
        head={["Dataset", "Use", "Licence"]}
        rows={datasets.map((data) => [<a key={data.url} href={data.url}>{data.name}</a>, data.use, data.terms])}
      />
    </LegalPage>
  );
}
