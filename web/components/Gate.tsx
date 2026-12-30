import type { Decision } from "@/lib/demo";
import styles from "./Gate.module.css";

/** The bar lifts, stops halfway or drops. Without a decision it waits, closed. */
export function Gate({ decision }: { decision?: Decision | undefined }) {
  return (
    <svg className={styles.gate} viewBox="0 0 96 96" fill="none" aria-hidden="true">
      <path d="M20 12v72M84 46v38" stroke="var(--text)" strokeWidth="6" strokeLinecap="round" />
      <path
        className={decision && styles[decision]}
        d="M20 50h58"
        stroke={decision ? `var(--${decision})` : "var(--control)"}
        strokeWidth="6"
        strokeLinecap="round"
      />
    </svg>
  );
}
