import Link from "next/link";
import type { ReactNode } from "react";
import { verdictOf } from "@/lib/research";
import { resultPage } from "@/lib/site";
import styles from "./Evidence.module.css";

type Props = {
  id: string;
  verdict: string;
  label?: string;
  title: string;
  note?: ReactNode;
  heading: string;
  before: string;
  numbers: string[][];
  after?: string;
  lesson: string;
  page: string;
};

/** One question, what the tests showed and what it means. Used for rounds and for findings. */
export function Evidence({ id, verdict, label, title, note, heading, before, numbers, after, lesson, page }: Props) {
  const { name, colour } = verdictOf({ verdict });
  return (
    <article id={id} className={styles.evidence}>
      <header>
        {label ? <p className="muted">{label}</p> : <p style={{ color: colour }}>{name}</p>}
        <h2>{title}</h2>
        {note ? <p className="muted small">{note}</p> : null}
      </header>
      <div>
        <h3>{heading}</h3>
        <p>{before}</p>
        <dl>
          {numbers.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        {after ? <p>{after}</p> : null}
        <p className={styles.lesson} style={{ borderColor: colour }}>
          {lesson}
        </p>
        <Link href={resultPage(page)}>
          Full results<span className="hidden-text"> for {title}</span>
        </Link>
      </div>
    </article>
  );
}
