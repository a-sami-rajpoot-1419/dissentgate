import type { Metadata } from "next";
import { ButtonLink } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { RoundMap } from "@/components/RoundMap";
import { day, hours, type Round, story, verdictOf } from "@/lib/research";
import { resultPage } from "@/lib/site";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "Research",
  description: "Every method we tried against card fraud, what happened, what failed and what we learned.",
};
const { effort, rounds, ideas, mistakes, ours, borrowed } = story;

export default function Research() {
  return (
    <>
      <section className={`page ${styles.intro}`}>
        <h1>How we got here</h1>
        <p className="lead">
          We set out to show that several fraud models voting together beat one. They did not. This is
          everything we tried, in order, with the failures left in.
        </p>
        <dl className={styles.effort}>
          <div><dt>Recorded runs</dt><dd>{effort.runs}</dd></div>
          <div><dt>Computer time</dt><dd>{(effort.minutes / 60).toFixed(0)} hours</dd></div>
          <div><dt>First to last run</dt><dd>{day(effort.from)} to {day(effort.to)}</dd></div>
          <div><dt>Datasets</dt><dd>{effort.datasets.length}</dd></div>
        </dl>
        <p className="muted small">Computer time is what the record holds. Training a network on Kaggle&rsquo;s computers, reading and writing code are not in it.</p>
      </section>

      <section className={`page ${styles.map}`}>
        <h2>All {rounds.length} rounds, and the time each took</h2>
        <RoundMap />
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.method}`}>
          <h2>How each round worked</h2>
          <div className={styles.columns}>
            <p><strong>Rules first.</strong> We wrote down what would count as a win before seeing any result. If the rule was not met, the round failed.</p>
            <p><strong>Judged on later payments.</strong> Models learned from the past and were tested on what came after it, as a bank would use them.</p>
            <p><strong>Counted in cost.</strong> A missed fraud costs 100 points, a wrong block 10 and a review 2. These prices are our assumption.</p>
            <p><strong>Nothing deleted.</strong> Every run is in a record that shows if a line was changed, including runs we later threw out.</p>
          </div>
        </div>
      </section>

      <section className={`page section ${styles.rounds}`} aria-label="The rounds in detail">
        {rounds.map((round) => <RoundStory key={round.id} round={round} />)}
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>The nine ideas, one by one</h2>
          <p className="lead">Each had to help the same trees that already know the card&rsquo;s past. Gains are in points of fraud caught.</p>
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
            <li key={slip.title}><h3>{slip.title}</h3><p className="muted">{slip.text} <a href={resultPage(slip.page)}>Details</a></p></li>
          ))}
        </ul>
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.credit}`}>
          <div className={styles.stack}>
            <h2>What is ours</h2>
            <ul>{ours.map((part) => <li key={part}>{part}</li>)}</ul>
          </div>
          <div className={styles.stack}>
            <h2>What is borrowed</h2>
            <DataTable caption="Other people's work we built on" head={["What", "Whose", "How we used it"]} rows={borrowed.map((part) => [part.name, part.source, part.use])} />
          </div>
        </div>
      </section>

      <section className={`page section ${styles.stack}`}>
        <h2>What is still not proven</h2>
        <ul>
          <li>That it works at a real bank. Our best result is on simulated payments.</li>
          <li>That it works for new customers. The people in the exam were not new to the model.</li>
          <li>That the limits for asking a person are right. They were set after the exam.</li>
        </ul>
        <div><ButtonLink href="/demo">Try the model yourself</ButtonLink></div>
      </section>
    </>
  );
}

function RoundStory({ round }: { round: Round }) {
  const { name, colour } = verdictOf(round);
  return (
    <article id={round.id} className={styles.round}>
      <header>
        <p style={{ color: colour }}>{name}</p>
        <h2>{round.title}</h2>
        <p className="muted small">
          {round.datasets.join(" and ")}<br />
          {round.runs} {round.runs === 1 ? "run" : "runs"}, {hours(round.minutes)}, {day(round.to)}
        </p>
      </header>
      <div>
        <h3>{round.question}</h3>
        <p>{round.tried}</p>
        <dl>{round.numbers.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        <p>{round.result}</p>
        <p className={styles.lesson} style={{ borderColor: colour }}>{round.lesson}</p>
        <a href={resultPage(round.page)}>Full results<span className="hidden-text"> of {round.title}</span></a>
      </div>
    </article>
  );
}
