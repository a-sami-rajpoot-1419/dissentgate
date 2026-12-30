import type { ReactNode } from "react";
import styles from "./DataTable.module.css";

type Props = { head: ReactNode[]; rows: ReactNode[][]; highlight?: number } & ({ caption: string } | { label: string });

/** The first column names the row. Wide tables scroll inside their own box. A label is only heard, a caption is also seen. */
export function DataTable({ head, rows, highlight, ...name }: Props) {
  const caption = "caption" in name ? name.caption : undefined;
  return (
    <div
      className={styles.scroll}
      tabIndex={0}
      role="region"
      aria-label={caption ?? ("label" in name ? name.label : undefined)}
    >
      <table className={styles.table}>
        {caption ? <caption>{caption}</caption> : null}
        {head.some(Boolean) ? (
          <thead>
            <tr>
              {head.map((title, i) =>
                title ? (
                  <th key={i} scope="col">
                    {title}
                  </th>
                ) : (
                  <td key={i} />
                ),
              )}
            </tr>
          </thead>
        ) : null}
        <tbody>
          {rows.map(([first, ...cells], row) => (
            <tr key={row} className={row === highlight ? styles.highlight : undefined}>
              <th scope="row">{first}</th>
              {cells.map((cell, column) => (
                <td key={column}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
