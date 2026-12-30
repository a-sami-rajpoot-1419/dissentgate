import Link from "next/link";
import { ButtonLink } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { DecisionBadge } from "@/components/DecisionBadge";
import { Facts } from "@/components/Facts";
import { GateScene } from "@/components/GateScene";
import { RoundMap } from "@/components/RoundMap";
import { Stat } from "@/components/Stat";
import { author } from "@/lib/author";
import { percent, results } from "@/lib/results";
import { story } from "@/lib/research";
import { repository, resultPage } from "@/lib/site";
import styles from "./page.module.css";

const { exam, voting, gate, copiedByHand } = results;
const { kaggle, published } = copiedByHand;
const place = (entry: { place: number }) => `top ${Math.round((100 * entry.place) / kaggle.teams)}%`;
const range = ([low, high]: number[]) => `${percent(low ?? 0)} to ${percent(high ?? 0)}`;

const findings = [
  {
    question: "Do several models vote better than one?",
    answer: "No.",
    detail: `One model caught ${percent(voting.alone)} of the fraud. Joined with a second kind of model it caught ${percent(voting.joined)}.`,
    href: "/research#final-try",
  },
  {
    question: "Does it help to remember the card?",
    answer: "Yes, on simulated cards.",
    detail: `One model with a memory of each card beat the best published result, ${percent(exam.caught)} against ${percent(published.network)}.`,
    href: "/research#exam",
  },
  {
    question: "Does that hold on real payments?",
    answer: "Not by itself.",
    detail: `On Kaggle's real payments we scored ${kaggle.withMemory.score.toFixed(3)} with memory (${place(kaggle.withMemory)}) and ${kaggle.withoutMemory.score.toFixed(3)} without it (${place(kaggle.withoutMemory)}). In our own follow-up tests, memory helped only when recent confirmed frauds were known.`,
    href: "/research#cause",
  },
];

export default function Home() {
  return (
    <>
      <Facts
        facts={{
          "@type": "SoftwareSourceCode",
          name: "DissentGate",
          description: "A research model for card fraud that remembers what a card did before.",
          codeRepository: repository,
          programmingLanguage: ["Python", "TypeScript"],
          license: "https://www.apache.org/licenses/LICENSE-2.0",
          author: { "@type": "Person", name: author.name, url: author.portfolio },
        }}
      />
      <section className={`page ${styles.hero}`}>
        <div>
          <h1>
            Every card has a past. <span>The gate remembers it.</span>
          </h1>
          <p className="lead">
            DissentGate is a research model for card fraud. It looks at what a card did before, then approves the
            payment, blocks it or asks a person.
          </p>
          <div className={styles.actions}>
            <ButtonLink href="/demo">Try the demo</ButtonLink>
            <ButtonLink href="/research" look="line">
              See everything we tried
            </ButtonLink>
          </div>
        </div>
        <GateScene />
      </section>

      <section className={styles.strip} aria-label="Main numbers">
        <dl className="page">
          <Stat
            value={percent(exam.caught)}
            label="of simulated fraud caught in one final exam"
            source="Final exam"
            href={resultPage("final-exam")}
          />
          <Stat
            value={percent(published.network)}
            label="caught by the best published model on the same payments"
            source="Benchmark page"
            href={published.source}
          />
          <Stat
            value={`${exam.typicalMs.toFixed(0)} ms`}
            label="to judge one payment on a laptop"
            source="Final exam"
            href={resultPage("final-exam")}
          />
          <Stat
            value={String(results.runs)}
            label="recorded runs, including the failures"
            source="Experiment record"
            href={`${repository}/blob/main/experiments/registry.jsonl`}
          />
        </dl>
      </section>

      <section className={`page section ${styles.findings}`}>
        <h2>Three questions, three answers</h2>
        <ol>
          {findings.map((finding) => (
            <li key={finding.question}>
              <h3>{finding.question}</h3>
              <div>
                <p className={styles.answer}>{finding.answer}</p>
                <p className="muted">
                  {finding.detail} <Link href={finding.href}>How we tested it</Link>
                </p>
              </div>
            </li>
          ))}
        </ol>
        <p className={styles.more}>
          <Link href="/findings">All findings, and what is not proven</Link>
        </p>
      </section>

      <section className={`page section ${styles.tried}`}>
        <h2>What we tried, and where the time went</h2>
        <p className="lead">
          {story.rounds.length} rounds, {story.effort.runs} recorded runs and {(story.effort.minutes / 60).toFixed(0)}{" "}
          hours of computer time. {story.rounds.filter((round) => ["failed", "unclear"].includes(round.verdict)).length}{" "}
          rounds failed or stayed unclear. Pick one to read what we did.
        </p>
        <RoundMap />
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.exam}`}>
          <div>
            <h2>The final exam</h2>
            <p className="muted">
              The model was frozen, then judged once on {exam.payments.toLocaleString("en-US")} simulated payments with{" "}
              {exam.frauds.toLocaleString("en-US")} frauds it had never seen. The pass marks were written down first.
            </p>
          </div>
          <DataTable
            caption="Fraud caught when five honest payments are stopped for each fraud"
            head={["Model", "Caught", "95% range"]}
            highlight={0}
            rows={[
              ["DissentGate", percent(exam.caught), range(exam.range)],
              ["Best published network", percent(published.network), "not published"],
              ["Published boosted trees", percent(published.trees), "not published"],
            ]}
          />
        </div>
      </section>

      <section className={`page section ${styles.rule}`}>
        <h2>How the gate decides</h2>
        <p className="lead">
          Missing a fraud costs 100 points, a wrong block 10 and a question to a person 2. These prices are our
          assumption. The gate takes the cheapest way out.
        </p>
        <ul>
          <li>
            <DecisionBadge decision="approve" large />
            <p>The chance of fraud is under about {percent(gate.askFrom, 0)}.</p>
          </li>
          <li>
            <DecisionBadge decision="ask" large />
            <p>
              It is between about {percent(gate.askFrom, 0)} and {percent(gate.askTo, 0)}. In our test year this was 1
              payment in {Math.round(1 / gate.shareAsked)}.
            </p>
          </li>
          <li>
            <DecisionBadge decision="block" large />
            <p>It is over about {percent(gate.askTo, 0)}.</p>
          </li>
        </ul>
        <p className="muted small">
          The limits for asking were set after the exam and have not had an exam of their own.
        </p>
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.limits}`}>
          <h2>Where it falls short</h2>
          <div className={styles.columns}>
            <p>
              <strong>It grows old.</strong> With fraud answers arriving 30 days late, it caught{" "}
              {percent(exam.firstHalfYear)} in the first half year of the exam and {percent(exam.lastHalfYear)} in the
              last.
            </p>
            <p>
              <strong>Leaked cards fool it.</strong> It catches only {percent(exam.breachedShops, 0)} of fraud with
              cards stolen from a breached shop.
            </p>
            <p>
              <strong>No bank has used it.</strong> The exam payments are simulated, and the customers in it were not
              new to the model.
            </p>
          </div>
          <ButtonLink href="/demo">Watch it miss one</ButtonLink>
        </div>
      </section>
    </>
  );
}
