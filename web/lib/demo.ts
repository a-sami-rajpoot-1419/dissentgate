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
  before: number[];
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
export type Verdict = { decision: Decision; chance: number; milliseconds: number };
export type Clues = {
  usual_amount: number | null;
  minutes_since_last: number | null;
  payments_24h: number | null;
  tiny_24h: number | null;
  km_from_home: number | null;
  times_at_shop: number | null;
  worst_suspicion_24h: number | null;
};
export type Truth = { fraud: boolean; kind: string | null };
export type Judgement = Verdict & { without_memory: Verdict; clues: Clues; truth: Truth | null };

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

export function duration(minutes: number): string {
  if (minutes < 90) return `${Math.round(minutes)} min`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} hours`;
  return `${Math.round(minutes / 1440)} days`;
}

export const timeSince = (earlier: string, later: string) =>
  `${duration((Date.parse(later) - Date.parse(earlier)) / 60_000)} later`;

/** The agreed prices, in points. */
export const prices = { missed: 100, wrongBlock: 10, question: 2 };
export type Call = "approve" | "block";

/** What a decision costs once the truth is known. When the gate asks, the person's call counts. */
export function cost(decision: Decision, person: Call, fraud: boolean): number {
  const final = decision === "ask" ? person : decision;
  const mistake = fraud && final === "approve" ? prices.missed : !fraud && final === "block" ? prices.wrongBlock : 0;
  return mistake + (decision === "ask" ? prices.question : 0);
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
