import type { Decision } from "@/lib/demo";
import { decisionWords } from "@/lib/demo";
import styles from "./DecisionBadge.module.css";

const shapes: Record<Decision, string> = {
  approve: "M5 12.5l4.5 4.5L19 7.5",
  ask: "M8.5 9a3.5 3.5 0 1 1 5 3.2c-1 .5-1.5 1.2-1.5 2.3M12 18.2v.1",
  block: "M7 7l10 10M17 7 7 17",
};

/** A decision is always a colour, an icon and a word together. */
export function DecisionBadge({ decision, large = false }: { decision: Decision; large?: boolean }) {
  return (
    <span className={`${styles.badge} ${styles[decision]} ${large ? styles.large : ""}`}>
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d={shapes[decision]} />
      </svg>
      {decisionWords[decision]}
    </span>
  );
}
