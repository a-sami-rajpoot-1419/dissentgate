import { useEffect, useRef } from "react";
import type { Step } from "@/lib/demo";
import { money, timeSince } from "@/lib/demo";
import styles from "./Timeline.module.css";

type Props = {
  steps: Step[];
  current: number;
  earlier: number;
  onPick: (step: number) => void;
};

/** The card's payments in order. Pick one to work with. */
export function Timeline({ steps, current, earlier, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new step or card moves the strip
  useEffect(() => {
    const stop = box.current?.querySelector<HTMLElement>("[aria-current]")?.parentElement;
    if (!box.current || !stop) return;
    // Only the strip moves, never the page.
    box.current.scrollLeft = stop.offsetLeft - (box.current.clientWidth - stop.offsetWidth) / 2;
  }, [current, steps]);

  return (
    <div className={styles.scroll} ref={box}>
      <ol className={styles.line} aria-label="Payments on this card">
        <li className={styles.past}>
          <span>{earlier.toLocaleString("en-US")} earlier payments</span>
        </li>
        {steps.map((step, i) => {
          const before = steps[i - 1];
          return (
            <li key={i}>
              <button
                type="button"
                aria-current={i === current ? "step" : undefined}
                className={styles.stop}
                onClick={() => onPick(i)}
              >
                <span className={styles.dot} />
                <span className="hidden-text">
                  Payment {i + 1}: {step.shop_type},{" "}
                </span>
                <span>{money(step.amount)}</span>
                <span className={styles.gap}>{before ? timeSince(before.time, step.time) : "Start"}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
