import results from "@/data/results.json";

export { results };

export const percent = (share: number, digits = 1) => `${(100 * share).toFixed(digits)}%`;

/** A chance as people read it, without pretending to be sure. */
export function chanceText(chance: number): string {
  if (chance < 0.001) return "under 0.1%";
  if (chance > 0.999) return "over 99.9%";
  return percent(chance);
}
