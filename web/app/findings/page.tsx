import type { Metadata } from "next";
import Link from "next/link";
import { ButtonLink } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { Evidence } from "@/components/Evidence";
import { story } from "@/lib/research";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "Findings",
  description: "Four questions about fraud models, the answers our tests gave, and what is still not proven.",
};
const { questions, ours, borrowed } = story;

export default function Findings() {
  return (
    <>
      <section className={`page ${styles.intro}`}>
        <h1>Voting or memory?</h1>
        <p className="lead">
          We asked four questions about fraud models. Voting did not beat one good model by a margin we could confirm. A
          memory of the card helped, but not everywhere.
        </p>
        <p>
          <Link href="/docs/report">Read the full report</Link>
        </p>
      </section>

      <section className="page" aria-label="The four questions">
        {questions.map((part, i) => (
          <Evidence
            key={part.question}
            id={`question-${i + 1}`}
            verdict={part.verdict}
            label={`Question ${i + 1}`}
            title={part.answer}
            heading={part.question}
            before={part.why}
            numbers={part.numbers}
            lesson={part.limit}
            page={part.page}
          />
        ))}
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>What is not proven</h2>
          <ul>
            <li>
              <strong>That it works at a real bank.</strong> Our best result is on simulated payments, whose fraud
              follows known recipes.
            </li>
            <li>
              <strong>That it works on data we never touched.</strong> One dataset is still sealed for that test.
            </li>
            <li>
              <strong>That it works for new customers.</strong> The people in the exam were not new to the model.
            </li>
            <li>
              <strong>That the limits for asking a person are right.</strong> They were set after the exam.
            </li>
            <li>
              <strong>That others get the same.</strong> Nobody outside the project has repeated the work yet.
            </li>
          </ul>
          <p>
            <Link href="/docs/report#7-what-could-make-us-wrong">Everything that could make us wrong</Link>
          </p>
        </div>
      </section>

      <section className={`page section ${styles.credit}`}>
        <div className={styles.stack}>
          <h2>What is ours</h2>
          <ul>
            {ours.map((part) => (
              <li key={part}>{part}</li>
            ))}
          </ul>
        </div>
        <div className={styles.stack}>
          <h2>What is borrowed</h2>
          <DataTable
            caption="Other people's work we built on"
            head={["What", "Whose", "How we used it"]}
            rows={borrowed.map((part) => [part.name, part.source, part.use])}
          />
        </div>
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>What should come next</h2>
          <ol>
            <li>Test the frozen recipe on data this project has never used.</li>
            <li>Retrain on a schedule and measure how much of the ageing it removes.</li>
            <li>Test the rule for asking a person with real reviewers.</li>
          </ol>
          <div className={styles.actions}>
            <ButtonLink href="/docs/reproduce">Repeat the work</ButtonLink>
            <ButtonLink href="/research" look="line">
              See every round
            </ButtonLink>
          </div>
        </div>
      </section>
    </>
  );
}
