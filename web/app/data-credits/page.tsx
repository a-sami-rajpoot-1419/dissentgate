import type { Metadata } from "next";
import { LegalPage } from "@/components/LegalPage";

export const metadata: Metadata = { title: "Data credits" };

const datasets = [
  { name: "IEEE-CIS Fraud Detection", url: "https://www.kaggle.com/competitions/ieee-fraud-detection", use: "Planned: second check", terms: "Kaggle competition rules: non-commercial and academic research use, no redistribution" },
  { name: "Bank Account Fraud (BAF), Feedzai", url: "https://www.kaggle.com/datasets/sgpjesus/bank-account-fraud-dataset-neurips-2022", use: "Development, in use", terms: "CC BY-NC-SA 4.0, non-commercial" },
  { name: "Elliptic Bitcoin transactions", url: "https://www.kaggle.com/datasets/ellipticco/elliptic-data-set", use: "Planned: final test", terms: "CC BY-NC-ND 4.0, non-commercial" },
];

export default function DataCredits() {
  return (
    <LegalPage title="Data credits">
      <p>These are the datasets we use or plan to use. We do not republish them; follow the links to get them from their authors.</p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Datasets">
        <table>
          <thead><tr><th>Dataset</th><th>Use</th><th>Licence</th></tr></thead>
          <tbody>
            {datasets.map((dataset) => (
              <tr key={dataset.name}>
                <td><a href={dataset.url}>{dataset.name}</a></td><td>{dataset.use}</td><td>{dataset.terms}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </LegalPage>
  );
}
