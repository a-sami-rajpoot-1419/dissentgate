import type { Metadata } from "next";
import Link from "next/link";
import { ButtonLink } from "@/components/Button";
import { DataTable } from "@/components/DataTable";
import { Facts } from "@/components/Facts";
import { accounts, author, jobs, papers, projects, skills } from "@/lib/author";
import { repository } from "@/lib/site";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "About",
  description: `${author.name}, the engineer behind DissentGate: work, accounts and how to reuse this project.`,
};

export default function About() {
  return (
    <>
      <Facts
        facts={{
          "@type": "ProfilePage",
          mainEntity: {
            "@type": "Person",
            name: author.name,
            jobTitle: author.role,
            url: author.portfolio,
            sameAs: accounts.filter(({ href }) => href.startsWith("https")).map(({ href }) => href),
          },
        }}
      />
      <section className={`page ${styles.intro}`}>
        <div className={styles.stack}>
          <h1>{author.name}</h1>
          <p className={styles.role}>{author.role}</p>
          <p className="lead">
            I design and build complete software products, from architecture and data to interfaces, security and
            deployment. DissentGate is my own research project.
          </p>
          <p className="muted">{author.place}. Open to full-time and contract roles.</p>
          <div className={styles.actions}>
            <ButtonLink href={`mailto:${author.email}`}>Email me</ButtonLink>
            <ButtonLink href={papers.cv} look="line">
              Read my CV
            </ButtonLink>
          </div>
        </div>
        <div>
          <h2 className={styles.small}>Find me</h2>
          <ul className={styles.accounts}>
            {accounts.map((account) => (
              <li key={account.name}>
                <span>{account.name}</span>
                <a href={account.href} rel="me">
                  {account.text}
                </a>
              </li>
            ))}
            <li>
              <span>Résumé</span>
              <a href={papers.resume}>Open the PDF</a>
            </li>
          </ul>
        </div>
      </section>

      <section className={styles.band}>
        <div className="page section">
          <h2>What I do</h2>
          <dl className={styles.skills}>
            {skills.map(([name, text]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className={`page section ${styles.work}`}>
        <div className={styles.stack}>
          <h2>Other work</h2>
          <ul className={styles.plain}>
            {projects.map(([name, text, href]) => (
              <li key={name}>
                <a href={href}>{name}</a>
                <p className="muted">{text}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className={styles.stack}>
          <h2>Where I worked</h2>
          <ul className={styles.plain}>
            {jobs.map(([title, place, time]) => (
              <li key={title}>
                <strong>{title}</strong>
                <p className="muted">
                  {place}
                  <br />
                  {time}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className={styles.band}>
        <div className={`page section ${styles.stack}`}>
          <h2>Using DissentGate</h2>
          <p className="lead">
            The code and the released model are free under the Apache 2.0 licence, and the report under CC BY 4.0. The
            datasets keep their own terms, listed under <Link href="/data-credits">data credits</Link>.
          </p>
          <DataTable
            caption="What it is good for"
            head={["Use", "Fine?", "Why"]}
            rows={[
              ["Study, teaching and research", "Yes", "Every run, rule and failure is public."],
              [
                "Comparing your own fraud model",
                "Yes",
                "The benchmark's payments are public and the method is written down.",
              ],
              [
                "Deciding about real people or money",
                "No",
                "It learned from simulated payments and no bank has tested it.",
              ],
            ]}
          />
          <h3>Check or repeat the work</h3>
          <ul>
            <li>
              <a href={`${repository}/releases/tag/model-v1`}>Download the model</a> and compare its fingerprint with
              the <Link href="/docs/model-card">model card</Link>.
            </li>
            <li>
              <a href={`${repository}#readme`}>Install the code</a> and run{" "}
              <code>uv run dissentgate check-record experiments/registry.jsonl</code>. It tells you if any recorded run
              was changed.
            </li>
            <li>
              <Link href="/docs/reproduce">Rebuild the model or rerun the research.</Link> The guide has three levels,
              from minutes to a day.
            </li>
            <li>
              Found a mistake? <a href={`${repository}/issues`}>Open an issue</a> or email me.
            </li>
          </ul>
          <h3>Cite it</h3>
          <p>
            {author.name} (2026). <cite>DissentGate: fraud decisions with a memory of the card.</cite>{" "}
            <a href={repository}>{repository.replace("https://", "")}</a>
          </p>
        </div>
      </section>
    </>
  );
}
