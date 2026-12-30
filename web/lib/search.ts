export type Entry = { page: string; words: string; href: string };

/** Entries that hold every word typed, in the heading or in the name of the page. */
export function search(entries: Entry[], typed: string, most = 8): Entry[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  const inHeading = (entry: Entry) => words.every((word) => entry.words.toLowerCase().includes(word));
  const anywhere = (entry: Entry) => words.every((word) => `${entry.page} ${entry.words}`.toLowerCase().includes(word));
  const [best, rest] = [entries.filter(inHeading), entries.filter((entry) => !inHeading(entry) && anywhere(entry))];
  return [...best, ...rest].slice(0, most);
}
