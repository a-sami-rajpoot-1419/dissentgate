import story from "@/data/research.json";

export { story };
export type Round = (typeof story.rounds)[number];

/** Colours are tokens in globals.css. The word is always shown next to the colour. */
export const verdicts = {
  worked: { name: "Worked", colour: "var(--approve)" },
  failed: { name: "Failed", colour: "var(--block)" },
  unclear: { name: "Unclear", colour: "var(--ask)" },
  explained: { name: "Found a cause", colour: "var(--accent)" },
};
export const verdictOf = (round: { verdict: string }) => verdicts[round.verdict as keyof typeof verdicts];

export const hours = (minutes: number) => (minutes < 90 ? `${minutes} min` : `${(minutes / 60).toFixed(1)} hours`);

export const day = (date: string) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
