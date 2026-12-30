"use client";

import { useEffect, useState } from "react";
import { Notice } from "@/components/Notice";
import { loadStories, type Stories } from "@/lib/demo";
import styles from "./Demo.module.css";
import { Lab } from "./Lab";
import { ShiftDesk } from "./ShiftDesk";
import { Waiting } from "./Waiting";

const SLOW_MS = 3_000;
const parts = [
  { id: "shift", name: "Work a shift" },
  { id: "lab", name: "Change a payment" },
] as const;

export function Demo() {
  const [stories, setStories] = useState<Stories | null>(null);
  const [problem, setProblem] = useState<string>();
  const [slow, setSlow] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [part, setPart] = useState<(typeof parts)[number]["id"]>("shift");

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new attempt loads the list again
  useEffect(() => {
    const stop = new AbortController();
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    loadStories(stop.signal)
      .then(setStories, (error: Error) => {
        if (!stop.signal.aborted) setProblem(error.message);
      })
      .finally(() => {
        clearTimeout(timer);
        setSlow(false);
      });
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [attempt]);

  return (
    <div className={`page ${styles.demo}`}>
      <div className={styles.intro}>
        <h1>Stand at the gate</h1>
        <p className="lead">
          {part === "shift"
            ? "Payments reach you one by one. Some are fraud. Decide, then see what the model decided and what was true."
            : "Take a real answer of the model and try to change its mind. Every change is judged at once."}
        </p>
      </div>
      {stories && stories.stories.length > 0 ? (
        <>
          <div className={styles.parts} role="group" aria-label="Choose a part of the demo">
            {parts.map(({ id, name }) => (
              <button key={id} type="button" aria-pressed={part === id} onClick={() => setPart(id)}>
                {name}
              </button>
            ))}
          </div>
          {part === "shift" ? <ShiftDesk stories={stories} onLab={() => setPart("lab")} /> : <Lab stories={stories} />}
        </>
      ) : stories ? (
        <Notice>
          <p>There are no example cards right now.</p>
        </Notice>
      ) : (
        <Waiting
          problem={problem}
          slow={slow}
          onRetry={() => {
            setProblem(undefined);
            setAttempt((n) => n + 1);
          }}
        />
      )}
      <p className={`muted small ${styles.note}`}>
        The real model answers, live. The cards are simulated and picked by hand to show its good and bad sides, so your
        score says nothing about how often it is right. For that, see the <a href="/research#exam">final exam</a>.
      </p>
    </div>
  );
}
