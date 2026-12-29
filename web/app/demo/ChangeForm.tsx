import { type FormEvent, useState } from "react";
import { Button } from "@/components/Button";
import { type Changes, money, type Stories, type Step, type Way, wayWords } from "@/lib/demo";
import styles from "./Demo.module.css";

type Props = {
  step: Step;
  shopTypes: Stories["shop_types"];
  places: Stories["places"];
  changed: boolean;
  onChange: (changes: Changes) => void;
};
const gaps = [
  [2, "2 minutes later"],
  [60, "1 hour later"],
  [1440, "1 day later"],
  [10080, "1 week later"],
] as const;

export function ChangeForm({ step, shopTypes, places, changed, onChange }: Props) {
  const [way, setWay] = useState<Way>(step.way);
  const [version, setVersion] = useState(0);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "");
    const amount = Number(text("amount"));
    const gap = Number(text("gap"));
    onChange({
      ...(amount !== step.amount && { amount }),
      ...(way !== step.way && { way }),
      ...(text("shop") && { shop_type: text("shop") }),
      ...(text("place") && { place: text("place") }),
      ...(gap && { minutes_after_last: gap }),
    });
  };
  const undo = () => { setWay(step.way); setVersion((n) => n + 1); onChange({}); };

  return (
    <div className={styles.left}>
    <section className={styles.payment} aria-labelledby="payment-title">
      <h2 id="payment-title">This payment</h2>
      <p className={styles.amount}>{money(step.amount)}</p>
      <dl>
        <div><dt>Shop</dt><dd>{step.shop_type}</dd></div>
        <div><dt>Place</dt><dd>{step.place}</dd></div>
        <div><dt>Paid by</dt><dd>{wayWords[step.way]}</dd></div>
        <div><dt>Time</dt><dd>{step.time.replace("T", ", ")}</dd></div>
      </dl>
      {step.refused ? <p className="muted small">This attempt was also refused by the simulated bank.</p> : null}
    </section>

    <form key={version} onSubmit={submit} className={styles.form}>
        <h2>Change it</h2>
        <label>Amount in dollars
          <input name="amount" type="number" inputMode="decimal" min="0.01" max="20000" step="0.01" defaultValue={step.amount} required />
        </label>
        <label>Paid by
          <select value={way} onChange={(event) => setWay(event.target.value as Way)}>
            {Object.entries(wayWords).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        <label>Shop
          <select name="shop"><option value="">As it was</option>
            {shopTypes.map((shop) => <option key={shop.id} value={shop.id}>{shop.name}, never seen before</option>)}
          </select>
        </label>
        <label>Place
          <select name="place" disabled={way === "online"}>
            <option value="">{way !== "online" && step.way === "online" ? "The card's usual town" : "As it was"}</option>
            <option value="home">The card&rsquo;s usual town</option>
            {places.map((place) => <option key={place.id} value={place.id}>{place.name}</option>)}
          </select>
        </label>
        <label>Time after the last payment
          <select name="gap"><option value="">As it was</option>
            {gaps.map(([minutes, name]) => <option key={minutes} value={minutes}>{name}</option>)}
          </select>
        </label>
        <div className={styles.steps}>
          <Button type="submit">Judge this version</Button>
          {changed ? <Button look="line" onClick={undo}>Undo changes</Button> : null}
        </div>
    </form>
    </div>
  );
}
