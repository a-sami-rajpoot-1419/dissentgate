import { useState } from "react";
import { Button } from "@/components/Button";
import { ChanceScale } from "@/components/ChanceScale";
import { DataTable } from "@/components/DataTable";
import { DecisionBadge } from "@/components/DecisionBadge";
import type { Judgement, WhatIfId } from "@/lib/demo";
import { chanceText } from "@/lib/results";
import styles from "./Demo.module.css";

const whatIfs: Record<Exclude<WhatIfId, "no-memory">, string> = {
  "usual-amount": "Usual amount",
  "chip-at-home": "Chip, usual town",
  "quiet-day": "Quiet last day",
};

export function Verdict({ judgement }: { judgement: Judgement }) {
  const [guess, setGuess] = useState<"approve" | "block" | null>(null);
  const [open, setOpen] = useState(false);
  const { decision, chance, milliseconds, truth, what_if } = judgement;
  const alone = what_if.find((w) => w.id === "no-memory");
  const asks = decision === "ask" && truth !== null;
  const shown = open || guess !== null;

  return (
    <div className={styles.verdict}>
      <div className={styles.gateRow}>
        <Gate open={decision} />
        <div>
          <DecisionBadge decision={decision} large />
          <p>Chance of fraud: <strong>{chanceText(chance)}</strong></p>
        </div>
      </div>
      <ChanceScale chance={chance} />

      {alone ? (
        <p className={styles.alone}>
          <span>Without the card&rsquo;s past</span>
          <DecisionBadge decision={alone.decision} />
          <span className="muted">{chanceText(alone.chance)}</span>
        </p>
      ) : null}

      <DataTable
        caption="The same payment with one thing different. This shows what moves the model, not what causes fraud."
        head={["What if", "Chance", "Decision"]}
        rows={what_if.flatMap((w) =>
          w.id === "no-memory" ? [] : [[whatIfs[w.id], chanceText(w.chance), <DecisionBadge key={w.id} decision={w.decision} />]],
        )}
      />

      {truth && !shown ? (
        <div className={styles.truth}>
          {asks ? <p><strong>You are the person it asks.</strong> What do you decide?</p> : null}
          <div className={styles.steps}>
            {asks ? (
              <>
                <Button look="line" onClick={() => setGuess("approve")}>Approve it</Button>
                <Button look="line" onClick={() => setGuess("block")}>Block it</Button>
              </>
            ) : <Button look="line" onClick={() => setOpen(true)}>Show what really happened</Button>}
          </div>
        </div>
      ) : null}
      {truth && shown ? <Truth decision={guess ?? decision} byVisitor={guess !== null} truth={truth} /> : null}
      {truth ? null : <p className="muted small">You changed this payment, so nobody knows if it would be fraud.</p>}
      <p className="muted small">Judged in {milliseconds.toFixed(0)} ms, without the time to travel to the model and back.</p>
    </div>
  );
}

type TruthProps = { decision: string; byVisitor: boolean; truth: { fraud: boolean; kind: string | null } };

function Truth({ decision, byVisitor, truth }: TruthProps) {
  const right = truth.fraud === (decision === "block");
  const who = byVisitor ? "You were" : "The model was";
  return (
    <div className={styles.truth} role="status">
      <p>
        <strong>{truth.fraud ? "It was fraud" : "It was an honest payment"}{truth.fraud && truth.kind ? ` (${truth.kind})` : ""}.</strong>{" "}
        {who} {right ? "right" : "wrong"}.
      </p>
    </div>
  );
}

function Gate({ open }: { open: "approve" | "ask" | "block" }) {
  return (
    <svg className={styles.gate} viewBox="0 0 96 96" fill="none" aria-hidden="true">
      <path d="M20 12v72M84 46v38" stroke="var(--text)" strokeWidth="6" strokeLinecap="round" />
      <path className={styles[open]} d="M20 50h58" stroke={`var(--${open})`} strokeWidth="6" strokeLinecap="round" />
    </svg>
  );
}
