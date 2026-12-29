/** Which part of each example card a visitor works through, without giving the ending away. */
export const shifts = [
  { id: "stolen", name: "Tennessee commuter", first: 3, last: 8 },
  { id: "questioned", name: "New Jersey traveller", first: 2, last: 6 },
  { id: "cloned", name: "Tampa shopper", first: 2, last: 10 },
  { id: "testing", name: "Honolulu coffee drinker", first: 2, last: 7 },
  { id: "missed", name: "Charlotte regular", first: 2, last: 6 },
  { id: "ordinary", name: "Small-town Pennsylvania", first: 0, last: 4 },
] as const;
export type Shift = (typeof shifts)[number];
