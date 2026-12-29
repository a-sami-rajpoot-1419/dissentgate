"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { GateLoader } from "@/components/GateLoader";
import { Notice } from "@/components/Notice";
import { Timeline } from "@/components/Timeline";
import { type Changes, type Decision, decisionWords, type Judgement, judge, loadStories, type Stories } from "@/lib/demo";
import { chanceText } from "@/lib/results";
import { ChangeForm } from "./ChangeForm";
import styles from "./Demo.module.css";
import { Verdict } from "./Verdict";

const SLOW_MS = 3_000;
const original: Changes = {};

type Answer = { key: string; judgement?: Judgement; problem?: string };
type Question = { story: string; step: number; changes: Changes };

export function Demo() {
  const [stories, setStories] = useState<Stories | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [question, setQuestion] = useState<Question | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [decided, setDecided] = useState<Record<string, Decision>>({});
  const [slow, setSlow] = useState(false);
  const known = useRef(new Map<string, Judgement>());

  useEffect(() => {
    const stop = new AbortController();
    loadStories(stop.signal).then(
      (loaded) => {
        const first = loaded.stories[0];
        setStories(loaded);
        if (first) setQuestion({ story: first.id, step: 0, changes: original });
      },
      (error: Error) => { if (!stop.signal.aborted) setProblem(error.message); },
    );
    return () => stop.abort();
  }, [attempt]);

  const key = question && JSON.stringify(question);
  useEffect(() => {
    if (!key) return;
    const { story, step, changes } = JSON.parse(key) as Question;
    const show = (judgement: Judgement) => {
      setAnswer({ key, judgement });
      if (judgement.truth) setDecided((old) => ({ ...old, [`${story} ${step}`]: judgement.decision }));
    };
    const before = known.current.get(key);
    if (before) return show(before);
    const stop = new AbortController();
    judge(story, step, changes, stop.signal).then(
      (judgement) => { known.current.set(key, judgement); show(judgement); },
      (error: Error) => { if (!stop.signal.aborted) setAnswer({ key, problem: error.message }); },
    );
    return () => stop.abort();
  }, [key, attempt]);

  const waiting = !problem && (!stories || answer?.key !== key);
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => { clearTimeout(timer); setSlow(false); };
  }, [waiting]);

  const retry = () => { setProblem(null); setAnswer(null); setAttempt((n) => n + 1); };
  const failed = (message: string) => (
    <Notice problem><p>{message}</p><Button look="line" onClick={retry}>Try again</Button></Notice>
  );
  const waitingText = slow ? "Waking the model up. This can take up to a minute." : "Asking the gate";
  const story = stories?.stories.find((s) => s.id === question?.story);
  const step = question && story?.steps[question.step];
  const go = (next: number) => question && setQuestion({ ...question, step: next, changes: original });

  return (
    <div className={`page ${styles.demo}`}>
      <div className={styles.intro}>
        <h1>Stand at the gate</h1>
        <p className="lead">
          Follow a card, payment by payment. Change a payment and see what the model makes of it.
        </p>
        <p className="muted small">
          These cards are simulated and we picked them by hand. They show how the model behaves, not how
          often it is right.
        </p>
      </div>

      {problem ? failed(problem) : null}
      {!stories && !problem ? <GateLoader>{waitingText}</GateLoader> : null}
      {stories && stories.stories.length === 0 ? <Notice><p>There are no example cards right now.</p></Notice> : null}

      {stories && question && story && step ? (
        <>
          <div className={styles.stories} role="group" aria-label="Choose a card">
            {stories.stories.map((s) => (
              <button
                key={s.id}
                type="button"
                aria-pressed={s.id === story.id}
                onClick={() => setQuestion({ story: s.id, step: 0, changes: original })}
              >
                {s.title}
              </button>
            ))}
          </div>

          <section aria-labelledby="story-title" className={styles.story}>
            <div className={styles.storyHead}>
              <div>
                <h2 id="story-title">{story.title}</h2>
                <p className="muted">{story.summary}</p>
              </div>
              <div className={styles.steps}>
                <Button look="line" disabled={question.step === 0} onClick={() => go(question.step - 1)}>Previous</Button>
                <Button disabled={question.step === story.steps.length - 1} onClick={() => go(question.step + 1)}>Next payment</Button>
              </div>
            </div>
            <Timeline
              steps={story.steps}
              current={question.step}
              earlier={story.earlier_payments}
              decided={Object.fromEntries(story.steps.map((_, i) => [i, decided[`${story.id} ${i}`]]))}
              onPick={go}
            />
          </section>

          <div className={styles.desk}>
            <ChangeForm
              key={`${story.id} ${question.step}`}
              step={step}
              shopTypes={stories.shop_types}
              places={stories.places}
              changed={Object.keys(question.changes).length > 0}
              onChange={(changes) => setQuestion({ ...question, changes })}
            />
            <section className={styles.answer} aria-label="The model's answer" aria-busy={waiting}>
              <p className="hidden-text" role="status">
                {answer?.key === key && answer.judgement ? `The model says: ${decisionWords[answer.judgement.decision]}. Chance of fraud: ${chanceText(answer.judgement.chance)}.` : ""}
              </p>
              {answer?.key === key && answer.judgement ? (
                <Verdict key={key} judgement={answer.judgement} />
              ) : answer?.key === key && answer.problem ? failed(answer.problem) : <GateLoader>{waitingText}</GateLoader>}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
