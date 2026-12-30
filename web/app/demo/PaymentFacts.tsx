import { type Clues, duration, money, type Step, wayWords } from "@/lib/demo";
import { chanceText } from "@/lib/results";
import styles from "./Demo.module.css";

export function PaymentFacts({ step }: { step: Step }) {
  return (
    <div>
      <p className={styles.amount}>{money(step.amount)}</p>
      <p>
        {step.shop_type}
        {step.place === "Online" ? "" : ` in ${step.place}`}
      </p>
      <p className="muted">
        {wayWords[step.way]},{" "}
        {new Date(`${step.time}Z`).toLocaleString("en-GB", {
          timeZone: "UTC",
          weekday: "long",
          hour: "2-digit",
          minute: "2-digit",
        })}
        {step.refused ? ". The simulated bank refused this attempt" : ""}
      </p>
    </div>
  );
}

/** The card's past in plain words. The model gets these facts and about fifty more. */
export function CluesList({ clues, hideOpinion = false }: { clues: Clues; hideOpinion?: boolean }) {
  const { usual_amount, minutes_since_last, payments_24h, tiny_24h, km_from_home, times_at_shop, worst_suspicion_24h } =
    clues;
  const rows: [string, string][] = [
    ["Usual amount on this card", usual_amount === null ? "no past" : `about ${money(usual_amount)}`],
    ["Payments in the last 24 hours", String(payments_24h ?? 0)],
    ["Tiny payments in the last 24 hours", String(tiny_24h ?? 0)],
    ["Time since the last payment", minutes_since_last === null ? "no past" : duration(minutes_since_last)],
    [
      "Distance from the usual town",
      km_from_home === null ? "online, unknown" : `${Math.round(km_from_home).toLocaleString("en-US")} km`,
    ],
    ["Earlier payments at this shop", String(times_at_shop ?? 0)],
  ];
  // This one is the model's own opinion, so it would give the answer away.
  if (!hideOpinion)
    rows.push([
      "Most suspicious payment of the last day",
      worst_suspicion_24h === null ? "none" : `looked ${chanceText(worst_suspicion_24h)} like fraud`,
    ]);
  return (
    <dl className={styles.clues}>
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
