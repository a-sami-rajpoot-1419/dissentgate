import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { anchor, pages, read, target } from "../lib/docs.ts";
import { search } from "../lib/search.ts";

const files = (folder: string) =>
  readdirSync(new URL(`../../docs/${folder}`, import.meta.url))
    .filter((name) => name.endsWith(".md"))
    .map((name) => `docs/${folder}${name}`);

test("every document is on the site, once", () => {
  const all = ["", "data/", "results/"].flatMap(files).sort();
  assert.deepEqual(pages.map((page) => page.file).sort(), all);
  assert.equal(new Set(pages.map((page) => page.slug)).size, pages.length);
});

test("no page has two headings with the same address", () => {
  for (const page of pages) {
    const ids = read(page).headings.map((heading) => heading.id);
    assert.equal(new Set(ids).size, ids.length, page.file);
  }
});

test("links lead to our own page when there is one, else to GitHub", () => {
  assert.equal(target("docs/results/stage-2.md", "../REPORT.md#5-results"), "/docs/report#5-results");
  assert.equal(target("docs/REPORT.md", "results/final-exam.md"), "/docs/results/final-exam");
  assert.match(target("docs/REPORT.md", "../LICENSE"), /^https:\/\/github\.com\/.+\/blob\/main\/LICENSE$/);
  assert.equal(target("docs/REPORT.md", "https://example.org/a#b"), "https://example.org/a#b");
  assert.equal(anchor("4.3 The final model"), "43-the-final-model");
});

test("search wants every word and puts headings first", () => {
  const entries = [
    { page: "Final exam", words: "Checks", href: "/a" },
    { page: "Model card", words: "The final exam", href: "/b" },
    { page: "API", words: "Errors", href: "/c" },
  ];
  assert.deepEqual(
    search(entries, " final  EXAM ").map((entry) => entry.href),
    ["/b", "/a"],
  );
  assert.deepEqual(search(entries, "final errors"), []);
  assert.deepEqual(search(entries, "  "), []);
});

test("benchmark data keeps the published order of the views", () => {
  const data = JSON.parse(readFileSync(new URL("../data/benchmarks.json", import.meta.url), "utf8"));
  assert.equal(data.cardHistory.views[0], "headline");
  assert.equal(data.cardHistory.views.length, 4);
});
