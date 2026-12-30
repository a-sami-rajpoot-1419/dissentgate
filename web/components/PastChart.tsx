import type { Decision } from "@/lib/demo";
import { money } from "@/lib/demo";
import styles from "./PastChart.module.css";

export type Bar = { amount: number; look: Decision | "past" | "now"; fraud?: boolean };

/** The card's recent payments as bars. Heights use a log scale, so small ones stay visible. */
export function PastChart({ bars }: { bars: Bar[] }) {
  const size = (amount: number) => Math.log1p(Math.abs(amount));
  const top = Math.max(...bars.map((bar) => size(bar.amount)), 1);
  const now = bars.at(-1);
  return (
    <figure className={styles.figure}>
      <div
        className={styles.chart}
        role="img"
        aria-label={`The last ${bars.length} payments on this card. The newest is ${money(now?.amount ?? 0)}.`}
      >
        {bars.map((bar, i) => (
          <span
            key={i}
            className={styles[bar.look]}
            data-fraud={bar.fraud || undefined}
            style={{ height: `${Math.max(5, (100 * size(bar.amount)) / top)}%` }}
          />
        ))}
      </div>
      <figcaption>
        The card&rsquo;s last {bars.length} payments. Taller is a larger amount.
        {bars.some((bar) => bar.fraud) ? " A dot marks known fraud." : ""}
      </figcaption>
    </figure>
  );
}
