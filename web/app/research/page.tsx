import type { Metadata } from "next";
import Link from "next/link";
import { ButtonLink } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { Evidence } from "@/components/Evidence";
import { RoundMap } from "@/components/RoundMap";
import { day, hours, story } from "@/lib/research";
import { resultPage } from "@/lib/site";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "Research",
  description: "Every method we tried against card fraud, what happened, what failed and what we learned.",
};
const { effort, rounds, ideas, mistakes } = story;

export default function Research() {
  return (
    <>
      <section className={`page ${styles.intro}`}>
        <h1>How we got here</h1>
        <p className="lead">
          We set out to show that several fraud models voting together beat one. They did not. This is everything we
          tried, in order, with the failures left in.
        </p>
        <dl className={styles.effort}>
          <div>
            <dt>Recorded runs</dt>
            <dd>{effort.runs}</dd>
          </div>
          <div>
            <dt>Computer time</dt>
            <dd>{(effort.minutes / 60).toFixed(0)} hours</dd>
          </div>
          <div>
            <dt>First to last run</dt>
            <dd>
              {day(effort.from)} to {day(effort.to)}
            </dd>
          </div>
          <div>
            <dt>Datasets</dt>
            <dd>{effort.datasets.length}</dd>
          </div>
        </dl>
        <p className="muted small">
          Computer time is what the record holds. Training a network on Kaggle&rsquo;s computers, reading and writing
          code are not in it.
        </p>
      </section>

      <section className={`page ${styles.map}`}>
        <h2>All {rounds.length} rounds, and the time each took</h2>
        <RoundMap />
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.method}`}>
          <h2>How each round worked</h2>
          <div className={styles.columns}>
            <p>
              <strong>Rules first.</strong> We wrote down what would count as a win before seeing any result. If the
              rule was not met, the round failed.
            </p>
            <p>
              <strong>Judged on later payments.</strong> Models learned from the past and were tested on what came after
              it, as a bank would use them.
            </p>
            <p>
              <strong>Counted in cost.</strong> A missed fraud costs 100 points, a wrong block 10 and a review 2. These
              prices are our assumption.
            </p>
            <p>
              <strong>Nothing deleted.</strong> Every run is in a record that shows if a line was changed, including
              runs we later threw out.
            </p>
          </div>
        </div>
      </section>

      <section className={`page section ${styles.rounds}`} aria-label="The rounds in detail">
        {rounds.map((round) => (
          <Evidence
            key={round.id}
            id={round.id}
            verdict={round.verdict}
            title={round.title}
            heading={round.question}
            before={round.tried}
            numbers={round.numbers}
            after={round.result}
            lesson={round.lesson}
            page={round.page}
            note={
              <>
                {round.datasets.join(" and ")}
                <br />
                {round.runs} {round.runs === 1 ? "run" : "runs"}, {hours(round.minutes)}, {day(round.to)}
              </>
            }
          />
        ))}
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>The nine ideas, one by one</h2>
          <p className="lead">
            Each had to help the same trees that already know the card&rsquo;s past. Gains are in points of fraud
            caught.
          </p>
          <DataTable
            caption="Owner or Thief is a tenth idea, measured for reference only. A patent claims it."
            head={["Idea", "What it does", "Gain", "Verdict"]}
            rows={ideas.map((idea) => [idea.name, idea.asks, idea.gain, idea.verdict])}
          />
        </div>
      </section>

      <section className={`page section ${styles.stack}`}>
        <h2>Our own mistakes</h2>
        <ul className={styles.mistakes}>
          {mistakes.map((slip) => (
            <li key={slip.title}>
              <h3>{slip.title}</h3>
              <p className="muted">
                {slip.text} <Link href={resultPage(slip.page)}>Details</Link>
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>What it adds up to</h2>
          <p className="lead">
            The findings page answers the four questions, and says what is ours, what is borrowed and what is not
            proven.
          </p>
          <div>
            <ButtonLink href="/findings">Read the findings</ButtonLink>
          </div>
        </div>
      </section>
    </>
  );
}
