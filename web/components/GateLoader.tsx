import styles from "./GateLoader.module.css";

/** The gate at work: the bar lifts while a payment waits for its answer. */
export function GateLoader({ children }: { children: string }) {
  return (
    <p className={styles.loader} role="status">
      <svg width="40" height="28" viewBox="0 0 40 28" fill="none" aria-hidden="true">
        <path d="M16 4v20" stroke="var(--text)" strokeWidth="2.4" strokeLinecap="round" />
        <path className={styles.bar} d="M16 14h18" stroke="var(--accent)" strokeWidth="2.4" strokeLinecap="round" />
        <circle className={styles.payment} cx="5" cy="20" r="2.6" fill="var(--accent)" />
      </svg>
      {children}
    </p>
  );
}
