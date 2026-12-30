import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { ChanceScale } from "@/components/ChanceScale";
import { DataTable } from "@/components/DataTable";
import { DecisionBadge } from "@/components/DecisionBadge";
import { Gate } from "@/components/Gate";
import { type Bar, PastChart } from "@/components/PastChart";
import { type Call, cost, type Decision, type Judgement, type Stories, type Story } from "@/lib/demo";
import { chanceText } from "@/lib/results";
import styles from "./Demo.module.css";
import { CluesList, PaymentFacts } from "./PaymentFacts";
import { type Shift, shifts } from "./shifts";
import { useAnswer } from "./useAnswer";
import { Waiting } from "./Waiting";

type Round = { call: Call; gate: Decision; alone: Decision; fraud: boolean };
const points = (n: number) => `${n} ${n === 1 ? "point" : "points"}`;
const sum = (rounds: Round[], of: (round: Round) => number) => rounds.reduce((all, round) => all + of(round), 0);
const totals = (rounds: Round[]) => ({
  you: sum(rounds, (r) => cost(r.call, r.call, r.fraud)),
  gate: sum(rounds, (r) => cost(r.gate, r.call, r.fraud)),
  alone: sum(rounds, (r) => cost(r.alone, r.call, r.fraud)),
});

export function ShiftDesk({ stories, onLab }: { stories: Stories; onLab: () => void }) {
  const ready = shifts.filter((shift) => stories.stories.some((story) => story.id === shift.id));
  const [picked, setPicked] = useState<Shift | undefined>(ready[0]);
  const story = stories.stories.find((s) => s.id === picked?.id);
  if (!picked || !story) return null;
  const next = ready[ready.indexOf(picked) + 1];
  return (
    <>
      <div className={styles.cards} role="group" aria-label="Choose a card">
        {ready.map((shift) => (
          <button key={shift.id} type="button" aria-pressed={shift === picked} onClick={() => setPicked(shift)}>
            {shift.name}
          </button>
        ))}
      </div>
      <Desk key={picked.id} shift={picked} story={story} onNext={next && (() => setPicked(next))} onLab={onLab} />
    </>
  );
}

type DeskProps = { shift: Shift; story: Story; onNext: (() => void) | undefined; onLab: () => void };

function Desk({ shift, story, onNext, onLab }: DeskProps) {
  const [rounds, setRounds] = useState<Round[]>([]);
  const [call, setCall] = useState<Call | null>(null);
  const count = shift.last - shift.first + 1;
  const at = Math.min(rounds.length, count - 1);
  const step = story.steps[shift.first + at];
  const { judgement, problem, slow, retry } = useAnswer({ story: story.id, step: shift.first + at, changes: {} });
  const over = rounds.length === count;
  const result = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (call || over) result.current?.focus();
  }, [call, over]);
  if (!step) return null;

  const bars: Bar[] = [
    ...story.before.slice(-24).map((amount): Bar => ({ amount, look: "past" })),
    ...story.steps.slice(0, shift.first).map(({ amount }): Bar => ({ amount, look: "past" })),
    ...rounds.map(
      (round, i): Bar => ({ amount: story.steps[shift.first + i]?.amount ?? 0, look: round.gate, fraud: round.fraud }),
    ),
    ...(over ? [] : [{ amount: step.amount, look: "now" } as Bar]),
  ];
  const round: Round | null =
    call && judgement?.truth
      ? { call, gate: judgement.decision, alone: judgement.without_memory.decision, fraud: judgement.truth.fraud }
      : null;
  const next = () => {
    if (round) setRounds([...rounds, round]);
    setCall(null);
  };
  const again = () => {
    setRounds([]);
    setCall(null);
  };

  return (
    <section className={styles.desk} aria-label={shift.name}>
      <div className={styles.left}>
        <p className="muted">{over ? "Shift over" : `Payment ${at + 1} of ${count}`}</p>
        {over ? null : <PaymentFacts step={step} />}
        <PastChart bars={bars} />
        {judgement && !over ? (
          <div>
            <h2>What the card did before</h2>
            <CluesList clues={judgement.clues} hideOpinion={!call} />
          </div>
        ) : null}
      </div>
      <div className={styles.right}>
        {over ? (
          <Summary story={story} rounds={rounds} heading={result} onNext={onNext} onAgain={again} onLab={onLab} />
        ) : !judgement ? (
          <Waiting problem={problem} slow={slow} onRetry={retry} />
        ) : !round || !call ? (
          <div className={styles.ask}>
            <Gate />
            <h2>Your call</h2>
            <p className="muted">Missing a fraud costs 100 points. Blocking an honest customer costs 10.</p>
            <div className={styles.actions}>
              <Button onClick={() => setCall("approve")}>Approve</Button>
              <Button look="line" onClick={() => setCall("block")}>
                Block
              </Button>
            </div>
          </div>
        ) : (
          <Reveal round={round} judgement={judgement} heading={result} last={at === count - 1} onNext={next} />
        )}
        {rounds.length > 0 && !over ? <Score rounds={rounds} /> : null}
      </div>
    </section>
  );
}

type RevealProps = {
  round: Round;
  judgement: Judgement;
  heading: React.RefObject<HTMLHeadingElement | null>;
  last: boolean;
  onNext: () => void;
};

function Reveal({ round, judgement, heading, last, onNext }: RevealProps) {
  const { chance, truth, without_memory } = judgement;
  const mine = cost(round.call, round.call, round.fraud);
  return (
    <div className={styles.reveal}>
      <h2 ref={heading} tabIndex={-1} className={styles[round.fraud ? "fraud" : "honest"]}>
        {round.fraud ? "It was fraud" : "It was honest"}
        {round.fraud && truth?.kind ? <span>{truth.kind}</span> : null}
      </h2>
      <div className={styles.gateRow}>
        <Gate decision={round.gate} />
        <div>
          <p className="muted">The gate says</p>
          <DecisionBadge decision={round.gate} large />
          <p>
            Chance of fraud: <strong>{chanceText(chance)}</strong>
          </p>
        </div>
      </div>
      <ChanceScale chance={chance} />
      <DataTable
        caption="What each decision cost"
        head={["Who", "Decision", "Cost"]}
        rows={[
          ["You", <DecisionBadge key="you" decision={round.call} />, points(mine)],
          [
            "The gate",
            <DecisionBadge key="gate" decision={round.gate} />,
            points(cost(round.gate, round.call, round.fraud)),
          ],
          [
            "The gate without the card's past",
            <DecisionBadge key="alone" decision={round.alone} />,
            points(cost(round.alone, round.call, round.fraud)),
          ],
        ]}
      />
      <p className="muted small">
        Judged alone, without the card&rsquo;s past, this payment looked {chanceText(without_memory.chance)} like fraud.
      </p>
      {round.gate === "ask" ? (
        <p className="muted small">The gate asked a person, so your call counted for it, plus 2 points for asking.</p>
      ) : null}
      <div>
        <Button onClick={onNext}>{last ? "See how the shift went" : "Next payment"}</Button>
      </div>
    </div>
  );
}

function Score({ rounds }: { rounds: Round[] }) {
  const { you, gate, alone } = totals(rounds);
  return (
    <p className={styles.score}>
      <span>Cost so far</span>{" "}
      <span>
        You <strong>{you}</strong>
      </span>{" "}
      <span>
        Gate <strong>{gate}</strong>
      </span>{" "}
      <span>
        Without the past <strong>{alone}</strong>
      </span>
    </p>
  );
}

type SummaryProps = {
  story: Story;
  rounds: Round[];
  heading: React.RefObject<HTMLHeadingElement | null>;
  onNext: (() => void) | undefined;
  onAgain: () => void;
  onLab: () => void;
};

function Summary({ story, rounds, heading, onNext, onAgain, onLab }: SummaryProps) {
  const { you, gate, alone } = totals(rounds);
  const frauds = rounds.filter((round) => round.fraud).length;
  const verdict = you < gate ? "You beat the gate" : you === gate ? "You and the gate are level" : "The gate beat you";
  return (
    <div className={styles.reveal}>
      <h2 ref={heading} tabIndex={-1}>
        {verdict}
      </h2>
      <p>
        This card was &ldquo;{story.title.toLowerCase()}&rdquo;, with {frauds} {frauds === 1 ? "fraud" : "frauds"} in{" "}
        {rounds.length} payments. {story.summary}
      </p>
      <DataTable
        caption="Total cost, lower is better"
        head={["Who", "Cost"]}
        rows={[
          ["You", points(you)],
          ["The gate", points(gate)],
          ["The gate without the card's past", points(alone)],
        ]}
      />
      <div className={styles.actions}>
        {onNext ? (
          <Button onClick={onNext}>Next card</Button>
        ) : (
          <Button onClick={onLab}>Change a payment yourself</Button>
        )}
        <Button look="line" onClick={onAgain}>
          Play this card again
        </Button>
      </div>
    </div>
  );
}
