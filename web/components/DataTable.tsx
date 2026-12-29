import type { ReactNode } from "react";
import styles from "./DataTable.module.css";

type Props = { caption: string; head: string[]; rows: ReactNode[][]; highlight?: number };

/** The first column names the row. Wide tables scroll inside their own box. */
export function DataTable({ caption, head, rows, highlight }: Props) {
  return (
    <div className={styles.scroll} tabIndex={0} role="region" aria-label={caption}>
      <table className={styles.table}>
        <caption>{caption}</caption>
        <thead><tr>{head.map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>
          {rows.map(([name, ...cells], row) => (
            <tr key={row} className={row === highlight ? styles.highlight : undefined}>
              <th scope="row">{name}</th>
              {cells.map((cell, column) => <td key={column}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
