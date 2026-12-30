import Link from "next/link";
import { hours, story, verdictOf } from "@/lib/research";
import styles from "./RoundMap.module.css";

/** Every round of the research in order. The bar is the computer time it took. */
export function RoundMap() {
  const longest = Math.max(...story.rounds.map((round) => round.minutes));
  return (
    <ol className={styles.map}>
      {story.rounds.map((round) => {
        const { name, colour } = verdictOf(round);
        return (
          <li key={round.id}>
            <Link href={`/research#${round.id}`}>
              <span className={styles.title}>{round.title}</span>
              <span className={styles.verdict} style={{ color: colour }}>
                {name}
              </span>
              <span className={styles.track} aria-hidden="true">
                <span style={{ width: `${Math.max(1, (100 * round.minutes) / longest)}%`, background: colour }} />
              </span>
              <span className={styles.time}>{hours(round.minutes)}</span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}
