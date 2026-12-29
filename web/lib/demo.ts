/** What the website and the model service say to each other. */
export type Decision = "approve" | "ask" | "block";

export type Step = {
  time: string;
  amount: number;
  way: Way;
  shop_type: string;
  place: string;
  refused: boolean;
};
export type Way = "chip" | "swipe" | "online";
export type Story = {
  id: string;
  title: string;
  summary: string;
  earlier_payments: number;
  steps: Step[];
};
type Choice = { id: string; name: string };
export type Stories = { stories: Story[]; shop_types: Choice[]; places: Choice[] };

export type Changes = {
  amount?: number;
  way?: Way;
  shop_type?: string;
  place?: string;
  minutes_after_last?: number;
};
type Verdict = { decision: Decision; chance: number; milliseconds: number };
export type WhatIfId = "usual-amount" | "chip-at-home" | "quiet-day" | "no-memory";
export type Judgement = Verdict & {
  what_if: (Verdict & { id: WhatIfId })[];
  truth: { fraud: boolean; kind: string | null } | null;
};

export const decisionWords: Record<Decision, string> = {
  approve: "Approve",
  ask: "Ask a person",
  block: "Block",
};
export const wayWords: Record<Way, string> = {
  chip: "Chip",
  swipe: "Magnetic stripe",
  online: "Online",
};

/** Spreads chances out so that 0.1% and 3% do not look the same. From 0 to 100. */
export function scalePosition(chance: number): number {
  const safe = Math.min(Math.max(chance, 1e-6), 1 - 1e-6);
  const position = 50 + (Math.log(safe / (1 - safe)) / 9) * 50;
  return Math.min(Math.max(position, 1), 99);
}

export function timeSince(earlier: string, later: string): string {
  const minutes = Math.round((Date.parse(later) - Date.parse(earlier)) / 60_000);
  if (minutes < 60) return `${minutes} min later`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h later`;
  return `${Math.round(minutes / 1440)} days later`;
}

export const money = (amount: number) =>
  amount.toLocaleString("en-US", { style: "currency", currency: "USD" });

export class DemoError extends Error {}

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T;
  if (response.status === 429) throw new DemoError("That was a lot of questions. Wait a minute, then try again.");
  const body = (await response.json().catch(() => null)) as { message?: string } | null;
  throw new DemoError(body?.message ?? "The model didn't answer. Try again.");
}

async function send<T>(path: string, options: RequestInit): Promise<T> {
  try {
    return await read<T>(await fetch(path, options));
  } catch (error) {
    if (error instanceof DemoError || (error instanceof DOMException && error.name === "AbortError")) throw error;
    throw new DemoError("We couldn't reach the site. Check your connection, then try again.");
  }
}

export const loadStories = (signal: AbortSignal) => send<Stories>("/api/stories", { signal });

export const judge = (story: string, step: number, changes: Changes, signal: AbortSignal) =>
  send<Judgement>("/api/judge", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ story, step, changes }),
    signal,
  });
