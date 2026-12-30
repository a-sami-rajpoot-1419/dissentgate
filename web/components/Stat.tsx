import styles from "./Stat.module.css";

type Props = { value: string; label: string; source: string; href: string };

/** A number never stands alone: it says what it measures and links to its proof. */
export function Stat({ value, label, source, href }: Props) {
  return (
    <div className={styles.stat}>
      <dt>{label}</dt>
      <dd>
        <span className={styles.value}>{value}</span>
        <a href={href} className="small">
          {source}
        </a>
      </dd>
    </div>
  );
}
