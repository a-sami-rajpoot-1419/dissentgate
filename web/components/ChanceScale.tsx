import { scalePosition } from "@/lib/demo";
import { chanceText, percent, results } from "@/lib/results";
import styles from "./ChanceScale.module.css";

const { askFrom, askTo } = results.gate;
const [from, to] = [scalePosition(askFrom), scalePosition(askTo)];

/** Where a chance falls between approving, asking and blocking. */
export function ChanceScale({ chance, from: start }: { chance: number; from?: number }) {
  return (
    <div
      className={styles.scale}
      role="img"
      aria-label={`Chance of fraud: ${chanceText(chance)}. A person is asked from ${percent(askFrom)} to ${percent(askTo)}.`}
    >
      <div className={styles.zones} style={{ gridTemplateColumns: `${from}% ${to - from}% 1fr` }}>
        <span />
        <span />
        <span />
      </div>
      {start === undefined ? null : <span className={styles.start} style={{ left: `${scalePosition(start)}%` }} />}
      <span className={styles.mark} style={{ left: `${scalePosition(chance)}%` }} />
      <div className={styles.ticks}>
        <span style={{ left: `${from}%` }}>{percent(askFrom, 0)}</span>
        <span style={{ left: `${to}%` }}>{percent(askTo, 0)}</span>
      </div>
    </div>
  );
}
