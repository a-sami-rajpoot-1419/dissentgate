import { readFileSync } from "node:fs";
import path from "node:path";
import { marked, type Token, type Tokens } from "marked";
import { repository } from "./site.ts";

/** Read while the site is built. The same files are shown on GitHub, so the text exists once. */
const root = path.resolve(process.cwd(), "..");

type Entry = { file: string; name: string; about?: string };
export const groups: { title: string; pages: Entry[] }[] = [
  {
    title: "Research",
    pages: [
      {
        file: "docs/REPORT.md",
        name: "Research report",
        about: "Questions, method, results, limits and sources. Start here.",
      },
      { file: "docs/METHODS.md", name: "Methods", about: "Every round, what we did and what happened." },
      {
        file: "docs/BENCHMARKS.md",
        name: "Benchmark tables",
        about: "Our numbers beside other people's, with fairness notes.",
      },
      {
        file: "docs/MODEL_CARD.md",
        name: "Model card",
        about: "What the model is for, how it was made and when not to use it.",
      },
    ],
  },
  {
    title: "Use and repeat",
    pages: [
      {
        file: "docs/REPRODUCE.md",
        name: "Reproduce",
        about: "Check the record, rebuild the model or rerun the research.",
      },
      { file: "docs/API.md", name: "API", about: "What the model service accepts and answers." },
      {
        file: "docs/ARCHITECTURE.md",
        name: "Architecture",
        about: "How the parts fit together, and what happens when one fails.",
      },
      {
        file: "docs/DEPLOYMENT.md",
        name: "Deployment",
        about: "Where it runs, its settings, and how to release or go back.",
      },
    ],
  },
  {
    title: "Results by round",
    pages: [
      { file: "docs/results/stage-2.md", name: "Three models, one by one" },
      { file: "docs/results/stage-3.md", name: "Letting models vote" },
      { file: "docs/results/stage-3-cards.md", name: "Voting on real payments" },
      { file: "docs/results/stage-3-last-round.md", name: "One more round" },
      { file: "docs/results/health-check.md", name: "Health check" },
      { file: "docs/results/card-memory.md", name: "Card memory" },
      { file: "docs/results/witnesses.md", name: "Three witnesses" },
      { file: "docs/results/first-frauds.md", name: "First frauds" },
      { file: "docs/results/reviews-and-attention.md", name: "Reviews and attention" },
      { file: "docs/results/signal-check.md", name: "Nine ideas" },
      { file: "docs/results/second-opinion.md", name: "Second opinion" },
      { file: "docs/results/final-try.md", name: "Last try at voting" },
      { file: "docs/results/final-model.md", name: "Final model" },
      { file: "docs/results/final-exam.md", name: "Final exam" },
      { file: "docs/results/kaggle-entry.md", name: "Kaggle entry" },
      { file: "docs/results/memory-cause.md", name: "Why memory lost" },
    ],
  },
  {
    title: "Data",
    pages: [
      { file: "docs/data/baf.md", name: "Bank account applications" },
      { file: "docs/data/cards.md", name: "Real card payments" },
    ],
  },
  {
    title: "Plan and rules",
    pages: [
      { file: "docs/SCOPE.md", name: "Original plan" },
      { file: "docs/DECISIONS.md", name: "Decision log" },
      { file: "docs/ENGINEERING.md", name: "Engineering rules" },
    ],
  },
];
export const pages = groups.flatMap((group) =>
  group.pages.map((page) => ({ ...page, group: group.title, slug: slugOf(page.file) })),
);
export type Page = (typeof pages)[number];

function slugOf(file: string): string {
  return file
    .replace(/^docs\//, "")
    .replace(/\.md$/, "")
    .toLowerCase()
    .replaceAll("_", "-");
}

export const source = (file: string) => `${repository}/blob/main/${file}`;

/** Where a link in a document leads: a page of this site, or the file on GitHub. */
export function target(from: string, href: string): string {
  if (/^(https?:|mailto:|#)/.test(href)) return href;
  const [name = "", anchor] = href.split("#");
  const file = path.posix.join(path.posix.dirname(from), name);
  const page = pages.find((entry) => entry.file === file);
  return (page ? `/docs/${page.slug}` : source(file)) + (anchor ? `#${anchor}` : "");
}

/** The words of a heading, without marks. */
export function plain(tokens: Token[]): string {
  return tokens
    .map((token) => ("tokens" in token && token.tokens ? plain(token.tokens) : "text" in token ? token.text : ""))
    .join("");
}

/** The same rule as GitHub, so one link works in both places. */
export const anchor = (words: string) =>
  words
    .toLowerCase()
    .replace(/[^\p{L}\p{N}_\- ]/gu, "")
    .trim()
    .replaceAll(" ", "-");

/** Runs only while the site is built, so the files are not packed into the server code. */
export function read(page: Page) {
  const tokens = marked
    .lexer(readFileSync(path.join(/* turbopackIgnore: true */ root, page.file), "utf8"))
    .filter((token) => token.type !== "space");
  const [first, ...rest] = tokens;
  if (first?.type !== "heading" || first.depth !== 1) throw new Error(`${page.file} does not start with a title`);
  // The note for people who edit the file says nothing to a visitor.
  const generated = rest[0]?.type === "paragraph" && rest[0].text.startsWith("Generated by `dissentgate");
  const body = generated ? rest.slice(1) : rest;
  const headings = body
    .filter((token): token is Tokens.Heading => token.type === "heading")
    .map((token) => ({ depth: token.depth, words: plain(token.tokens) }))
    .map((heading) => ({ ...heading, id: anchor(heading.words) }));
  return { title: plain((first as Tokens.Heading).tokens), generated, body, headings };
}
