import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { DataTable } from "@/components/DataTable";
import { DotChart } from "@/components/DotChart";
import numbers from "@/data/benchmarks.json";
import { results } from "@/lib/results";
import { resultPage } from "@/lib/site";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "Benchmarks",
  description: "Our fraud model beside other people's results on three public datasets, including where we lost.",
};

const { cardHistory, kaggle, ownSplit, applications, copiedOn } = numbers;
const { exam, copiedByHand } = results;
const share = (value: number) => `${value.toFixed(1)}%`;
const cost = (item: { name: string; values: number[] }, column: number, best: number) => {
  const value = item.values[column] ?? 0;
  return { name: item.name, value, shown: value.toFixed(1), ours: value === best };
};
const costs = (rows: { name: string; values: number[] }[], column: number) => {
  const best = Math.min(...rows.map((item) => item.values[column] ?? Infinity));
  return rows.map((item) => cost(item, column, best));
};

export default function Benchmarks() {
  return (
    <>
      <section className={`page ${styles.intro}`}>
        <h1>How we compare</h1>
        <p className="lead">
          Our results beside other people&rsquo;s, on three public datasets. We won one, came in the middle or lower on
          another, and on the third nothing we tried beat plain boosted trees.
        </p>
        <p className="muted small">
          Published scores were copied by hand on {copiedOn}. We did not run those models.{" "}
          <Link href="/docs/benchmarks">All tables and notes</Link>
        </p>
      </section>

      <Part
        title="Simulated card histories"
        name="CardHistory-Fraud, by Toloka"
        verdict="We won, on simulated payments"
        proof={
          <>
            <Link href={resultPage("final-exam")}>Final exam</Link>, run <code>{exam.run}</code>. Published:{" "}
            <a href={copiedByHand.published.source}>the benchmark&rsquo;s page</a>.
          </>
        }
      >
        <DotChart
          title="Fraud caught when at most five honest payments are stopped for each fraud. The bar is the 95% range. The scale does not start at zero."
          from={70}
          to={100}
          unit="%"
          better="right"
          dots={cardHistory.rows.map((item) => ({
            name: item.name,
            value: item.values[0] ?? 0,
            shown: share(item.values[0] ?? 0),
            ours: item.ours,
            range: item.range,
            note: item.range ? `${item.range.map(share).join(" to ")}` : "no range published",
          }))}
        />
        <ul className={styles.notes}>
          <li>
            <strong>Only our first row is a fair comparison.</strong> The published models get no fraud answers from the
            test years. Our second row does.
          </li>
          <li>
            <strong>Our model sees slightly more:</strong> three counts about the shop, and training cards that the
            benchmark keeps for validation.
          </li>
          <li>
            <strong>The lead over the network is about two points.</strong> The luck of training is not in our range.
          </li>
        </ul>
        <DataTable
          caption="The same models, counted in other ways"
          head={["Model", "Two false alarms per catch", "With blocked cards", "Without test payments"]}
          highlight={0}
          rows={cardHistory.rows.map((item) => [item.name, ...item.values.slice(1).map(share)])}
        />
      </Part>

      <Part
        band
        title="Real card payments"
        name="IEEE-CIS on Kaggle"
        verdict="We missed our goal, the top 20%"
        proof={
          <>
            <Link href={resultPage("kaggle-entry")}>Kaggle entry</Link>. Published:{" "}
            <a href={copiedByHand.kaggle.source}>Kaggle&rsquo;s leaderboard</a>.
          </>
        }
      >
        <DotChart
          title="ROC AUC on payments whose answers we have never seen. 1 is perfect and 0.5 is chance. The scale does not start at zero."
          from={0.88}
          to={0.96}
          better="right"
          dots={kaggle.map((item) => ({
            name: item.name,
            value: item.score,
            shown: item.score.toFixed(4),
            ours: item.ours,
            note: item.place
              ? `place ${item.place.toLocaleString("en-US")} of ${copiedByHand.kaggle.teams.toLocaleString("en-US")}`
              : undefined,
          }))}
        />
        <ul className={styles.notes}>
          <li>
            <strong>Late entries get no official place.</strong> The places show where each score would have stood.
          </li>
          <li>
            <strong>Card memory made it worse here.</strong>{" "}
            <Link href={resultPage("memory-cause")}>We tested why</Link>: it had no recent confirmed frauds to remember.
          </li>
          <li>
            <strong>The teams of 2019 saw a score after each try.</strong> We sent two files, but years later, when more
            was known.
          </li>
        </ul>
      </Part>

      <Part
        title="Real card payments, our own split"
        name="IEEE-CIS, two later periods"
        verdict="Memory saved the most"
        proof={
          <>
            <Link href={resultPage("card-memory")}>Card memory</Link> and{" "}
            <Link href={resultPage("stage-3-last-round")}>one more round</Link>. The runs are named there.
          </>
        }
      >
        <div className={styles.pair}>
          {ownSplit.columns.map((column, i) => (
            <DotChart
              key={column}
              title={`${column}: cost per 1,000 payments. The scale does not start at zero.`}
              from={1150}
              to={1650}
              better="left"
              dots={costs(ownSplit.rows, i)}
            />
          ))}
        </div>
        <ul className={styles.notes}>
          <li>
            <strong>How cost is counted:</strong> a missed fraud 100, a wrong block 10, a review 2. These prices are our
            assumption.
          </li>
          <li>
            <strong>5% of the payments go to a person</strong> who is always right. That person is simulated.
          </li>
          <li>
            <strong>We used these periods more than once,</strong> so every number here is a little flattering.
          </li>
        </ul>
      </Part>

      <Part
        band
        title="Bank account applications"
        name="BAF, by Feedzai"
        verdict="Nothing beat one model"
        proof={
          <>
            <Link href={resultPage("stage-3")}>Letting models vote</Link>. The runs are named there.
          </>
        }
      >
        <DotChart
          title="Average cost per 1,000 cases. The scale is zoomed in: all five are within 2% of each other."
          from={535}
          to={550}
          better="left"
          dots={costs(applications.rows, 2)}
        />
        <p className="muted">
          We found no published result with the same split and cost, so there is nothing fair to put beside these.
        </p>
      </Part>

      <section className={`page section ${styles.stack}`}>
        <h2>What we leave out</h2>
        <ul>
          <li>
            <strong>Scores from random splits.</strong> The same card is then in training and test, which flatters every
            model.
          </li>
          <li>
            <strong>Papers that measure something else.</strong> A different split or measure cannot share a chart.
          </li>
          <li>
            <strong>A speed race.</strong> Our model takes about {exam.typicalMs.toFixed(0)} ms for one payment on a
            laptop. Others measured on other computers.
          </li>
        </ul>
        <p>
          <Link href="/docs/reproduce#judge-your-own-model-on-the-same-payments">
            Judge your own model on the same payments
          </Link>
        </p>
      </section>
    </>
  );
}

function Part({
  title,
  name,
  verdict,
  proof,
  band = false,
  children,
}: {
  title: string;
  name: string;
  verdict: string;
  proof: ReactNode;
  band?: boolean;
  children: ReactNode;
}) {
  return (
    <section className={band ? styles.band : undefined}>
      <div className={`page section ${styles.stack}`}>
        <header className={styles.head}>
          <h2>{title}</h2>
          <p className="muted">{name}</p>
          <p className={styles.verdict}>{verdict}</p>
        </header>
        {children}
        <p className={`muted small ${styles.proof}`}>Source: {proof}</p>
      </div>
    </section>
  );
}
