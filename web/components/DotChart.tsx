import styles from "./DotChart.module.css";

export type Dot = {
  name: string;
  value: number;
  shown: string;
  note?: string;
  range?: number[] | null;
  ours?: boolean;
};
type Props = { title: string; from: number; to: number; unit?: string; better: "right" | "left"; dots: Dot[] };

/** Values on one line each, with their range if there is one. The words hold every number, the drawing only helps to compare. */
export function DotChart({ title, from, to, unit = "", better, dots }: Props) {
  const place = (value: number) => {
    if (value < from || value > to) throw new Error(`${title}: ${value} is outside the chart`);
    return (100 * (value - from)) / (to - from);
  };
  return (
    <figure className={styles.chart}>
      <figcaption>{title}</figcaption>
      <ul>
        {dots.map((dot) => (
          <li key={dot.name} className={dot.ours ? styles.ours : undefined}>
            <span className={styles.name}>{dot.name}</span>
            <span className={styles.track} aria-hidden="true">
              {dot.range ? (
                <span
                  className={styles.range}
                  style={{ left: `${place(dot.range[0] ?? from)}%`, right: `${100 - place(dot.range[1] ?? to)}%` }}
                />
              ) : null}
              <span className={styles.dot} style={{ left: `${place(dot.value)}%` }} />
            </span>
            <span className={styles.value}>
              <strong>{dot.shown}</strong>
              {dot.note ? <span>{dot.note}</span> : null}
            </span>
          </li>
        ))}
      </ul>
      <p className={styles.axis}>
        <span>
          {from}
          {unit}
        </span>
        <span>{better === "right" ? "better →" : "← better"}</span>
        <span>
          {to}
          {unit}
        </span>
      </p>
    </figure>
  );
}
