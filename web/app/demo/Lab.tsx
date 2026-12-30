import { useEffect, useState } from "react";
import { Button } from "@/components/Button";
import { ChanceScale } from "@/components/ChanceScale";
import { DataTable } from "@/components/DataTable";
import { DecisionBadge } from "@/components/DecisionBadge";
import { Gate } from "@/components/Gate";
import { Timeline } from "@/components/Timeline";
import {
  type Changes,
  type Decision,
  decisionWords,
  money,
  type Step,
  type Stories,
  type Way,
  wayWords,
} from "@/lib/demo";
import { chanceText } from "@/lib/results";
import styles from "./Demo.module.css";
import { CluesList, PaymentFacts } from "./PaymentFacts";
import { type Question, useAnswer } from "./useAnswer";
import { Waiting } from "./Waiting";

const TYPING_MS = 500;
const START = { story: "cloned", step: 2 }; // an honest payment that many changes can tip over
const gaps = [
  [2, "2 minutes"],
  [60, "1 hour"],
  [1440, "1 day"],
  [10080, "1 week"],
] as const;
const ideas: { name: string; changes: Changes }[] = [
  { name: "Pay online instead", changes: { way: "online" } },
  { name: "Spend $900 on electronics online", changes: { amount: 900, shop_type: "5732", way: "online" } },
  { name: "Pay in Rome", changes: { place: "rome", way: "chip" } },
  {
    name: "Swipe $900 for electronics in Rome",
    changes: { amount: 900, shop_type: "5732", place: "rome", way: "swipe" },
  },
  { name: "Pay 2 minutes after the last one", changes: { minutes_after_last: 2 } },
];
type Attempt = { label: string; decision: Decision; chance: number };

export function Lab({ stories }: { stories: Stories }) {
  const [at, setAt] = useState(() => {
    const first = stories.stories.find((s) => s.id === START.story);
    return first ? START : { story: stories.stories[0]?.id ?? "", step: 0 };
  });
  const story = stories.stories.find((s) => s.id === at.story);
  const step = story?.steps[at.step];
  if (!story || !step) return null;
  return (
    <>
      <div className={styles.cards} role="group" aria-label="Choose a card">
        {stories.stories.map((s) => (
          <button
            key={s.id}
            type="button"
            aria-pressed={s.id === at.story}
            onClick={() => setAt({ story: s.id, step: 0 })}
          >
            {s.title}
          </button>
        ))}
      </div>
      <Timeline
        steps={story.steps}
        current={at.step}
        earlier={story.earlier_payments}
        onPick={(next) => setAt({ ...at, step: next })}
      />
      <Bench key={`${at.story} ${at.step}`} at={at} step={step} stories={stories} />
    </>
  );
}

function Bench({ at, step, stories }: { at: Omit<Question, "changes">; step: Step; stories: Stories }) {
  const [changes, setChanges] = useState<Changes>({});
  const [attempts, setAttempts] = useState<Attempt[]>([]);
  const before = useAnswer({ ...at, changes: {} });
  const after = useAnswer({ ...at, changes });
  const changed = Object.keys(changes).length > 0;
  const label = describe(changes, stories);
  const now = after.judgement;

  useEffect(() => {
    if (!changed || !now) return;
    const { decision, chance } = now;
    setAttempts((old) => (old.some((a) => a.label === label) ? old : [...old, { label, decision, chance }]));
  }, [changed, now, label]);

  const set = (more: Changes) =>
    setChanges((old) =>
      Object.fromEntries(Object.entries({ ...old, ...more }).filter(([, value]) => value !== undefined)),
    );

  return (
    <section className={styles.desk} aria-label="Change a payment">
      <div className={styles.left}>
        <PaymentFacts step={step} />
        <div>
          <h2>Try one of these</h2>
          <div className={styles.ideas}>
            {ideas.map((idea) => (
              <button
                key={idea.name}
                type="button"
                aria-pressed={describe(idea.changes, stories) === label}
                onClick={() => setChanges(idea.changes)}
              >
                {idea.name}
              </button>
            ))}
          </div>
        </div>
        <Controls step={step} stories={stories} changes={changes} onChange={set} />
      </div>
      <div className={styles.right}>
        {before.judgement && now ? (
          <div className={styles.reveal}>
            <div className={styles.compare} role="status">
              <div>
                <p className="muted">As it was</p>
                <DecisionBadge decision={before.judgement.decision} />
                <p>{chanceText(before.judgement.chance)}</p>
              </div>
              <div>
                <p className="muted">{changed ? "After your change" : "Now change something"}</p>
                {changed ? (
                  <>
                    <DecisionBadge decision={now.decision} large />
                    <p>
                      Chance of fraud: <strong>{chanceText(now.chance)}</strong>
                    </p>
                  </>
                ) : null}
              </div>
              <Gate decision={now.decision} />
            </div>
            <ChanceScale chance={now.chance} {...(changed && { from: before.judgement.chance })} />
            {changed ? (
              <p>
                <strong>{label}.</strong> {effect(before.judgement, now)}
              </p>
            ) : null}
            {changed ? (
              <div>
                <Button look="line" onClick={() => setChanges({})}>
                  Put it back
                </Button>
              </div>
            ) : null}
            {attempts.length > 0 ? (
              <DataTable
                caption="What you tried on this payment"
                head={["Change", "Chance", "Decision"]}
                rows={attempts.map((a) => [
                  a.label,
                  chanceText(a.chance),
                  <DecisionBadge key={a.label} decision={a.decision} />,
                ])}
              />
            ) : null}
            <details>
              <summary>What the gate sees {changed ? "after your change" : "now"}</summary>
              <CluesList clues={now.clues} />
            </details>
          </div>
        ) : (
          <Waiting
            problem={after.problem ?? before.problem}
            slow={after.slow || before.slow}
            onRetry={() => {
              before.retry();
              after.retry();
            }}
          />
        )}
      </div>
    </section>
  );
}

type ControlsProps = { step: Step; stories: Stories; changes: Changes; onChange: (more: Changes) => void };

function Controls({ step, stories, changes, onChange }: ControlsProps) {
  const amount = changes.amount ?? step.amount;
  const [typed, setTyped] = useState(String(amount));
  useEffect(() => setTyped(String(amount)), [amount]);
  const value = Number(typed);
  const valid = value >= 0.01 && value <= 20_000 && Number(value.toFixed(2)) === value;
  useEffect(() => {
    if (!valid || value === amount) return;
    const timer = setTimeout(() => onChange({ amount: value === step.amount ? undefined : value }), TYPING_MS);
    return () => clearTimeout(timer);
  });
  const way = changes.way ?? step.way;
  return (
    <fieldset className={styles.form}>
      <legend>Or change it yourself. The answer updates as you go.</legend>
      <label>
        Amount in dollars
        <input
          type="number"
          inputMode="decimal"
          min="0.01"
          max="20000"
          step="0.01"
          value={typed}
          aria-invalid={!valid}
          onChange={(event) => setTyped(event.target.value)}
        />
        {valid ? null : <span role="alert">Enter an amount from 0.01 to 20,000.</span>}
      </label>
      <label>
        Paid by
        <select
          value={way}
          onChange={(event) => {
            const next = event.target.value as Way;
            onChange({ way: next === step.way ? undefined : next, ...(next === "online" && { place: undefined }) });
          }}
        >
          {Object.entries(wayWords).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Shop
        <select
          value={changes.shop_type ?? ""}
          onChange={(event) => onChange({ shop_type: event.target.value || undefined })}
        >
          <option value="">As it was</option>
          {stories.shop_types.map((shop) => (
            <option key={shop.id} value={shop.id}>
              {shop.name}, a new shop
            </option>
          ))}
        </select>
      </label>
      <label>
        Place
        <select
          disabled={way === "online"}
          value={changes.place ?? ""}
          onChange={(event) => onChange({ place: event.target.value || undefined })}
        >
          <option value="">{way !== "online" && step.way === "online" ? "The card's usual town" : "As it was"}</option>
          <option value="home">The card&rsquo;s usual town</option>
          {stories.places.map((place) => (
            <option key={place.id} value={place.id}>
              {place.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Time after the last payment
        <select
          value={changes.minutes_after_last ?? ""}
          onChange={(event) => onChange({ minutes_after_last: Number(event.target.value) || undefined })}
        >
          <option value="">As it was</option>
          {gaps.map(([minutes, name]) => (
            <option key={minutes} value={minutes}>
              {name}
            </option>
          ))}
        </select>
      </label>
    </fieldset>
  );
}

function describe(changes: Changes, stories: Stories): string {
  const { amount, way, shop_type, place, minutes_after_last } = changes;
  const parts = [
    amount !== undefined && money(amount),
    shop_type && `${stories.shop_types.find((s) => s.id === shop_type)?.name.toLowerCase()} shop`,
    way && { chip: "by chip", swipe: "by magnetic stripe", online: "online" }[way],
    place && (place === "home" ? "in the usual town" : `in ${stories.places.find((p) => p.id === place)?.name}`),
    minutes_after_last && `${gaps.find(([m]) => m === minutes_after_last)?.[1]} after the last payment`,
  ].filter(Boolean);
  const text = parts.join(", ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function effect(before: { decision: Decision; chance: number }, after: { decision: Decision; chance: number }): string {
  if (before.decision !== after.decision)
    return `That changed the decision from "${decisionWords[before.decision]}" to "${decisionWords[after.decision]}".`;
  const moved = chanceText(before.chance) !== chanceText(after.chance);
  return moved
    ? `The chance went ${after.chance > before.chance ? "up" : "down"}, but not enough to change the decision.`
    : "The gate barely noticed. Try a bigger change, or combine two.";
}
