import { useCallback, useEffect, useState } from "react";
import { type Changes, type Judgement, judge } from "@/lib/demo";

export type Question = { story: string; step: number; changes: Changes };
type State = { key: string; judgement?: Judgement; problem?: string };

const known = new Map<string, Judgement>(); // the same question always has the same answer
const SLOW_MS = 3_000;

/** Asks the gate and keeps the answer. `slow` turns true when waiting takes unusually long. */
export function useAnswer(question: Question) {
  const key = JSON.stringify(question);
  const [state, setState] = useState<State | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [slow, setSlow] = useState(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new attempt asks the same question again
  useEffect(() => {
    const before = known.get(key);
    if (before) return setState({ key, judgement: before });
    const { story, step, changes } = JSON.parse(key) as Question;
    const stop = new AbortController();
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    const done = (result: Omit<State, "key">) => {
      clearTimeout(timer);
      setSlow(false);
      setState({ key, ...result });
    };
    judge(story, step, changes, stop.signal).then(
      (judgement) => {
        known.set(key, judgement);
        done({ judgement });
      },
      (error: Error) => {
        if (!stop.signal.aborted) done({ problem: error.message });
      },
    );
    return () => {
      clearTimeout(timer);
      setSlow(false);
      stop.abort();
    };
  }, [key, attempt]);

  const retry = useCallback(() => {
    setState(null);
    setAttempt((n) => n + 1);
  }, []);
  const current = state?.key === key ? state : null;
  return { judgement: current?.judgement, problem: current?.problem, slow, retry };
}
