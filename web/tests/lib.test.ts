import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { cost, scalePosition, timeSince } from "../lib/demo.ts";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
const colour = (name: string) => css.match(new RegExp(`--${name}: (#[0-9a-f]{6});`))?.[1] ?? assert.fail(name);

function contrast(a: string, b: string): number {
  const light = [a, b].map((hex) => {
    const [r, g, blue] = [1, 3, 5].map((i) => {
      const part = parseInt(hex.slice(i, i + 2), 16) / 255;
      return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
    }) as [number, number, number];
    return 0.2126 * r + 0.7152 * g + 0.0722 * blue;
  });
  return (Math.max(...light) + 0.05) / (Math.min(...light) + 0.05);
}

test("every text colour is readable on every background", () => {
  for (const ground of ["ground", "panel", "raised"])
    for (const text of ["text", "soft", "accent", "approve", "ask", "block"])
      assert.ok(contrast(colour(text), colour(ground)) >= 4.5, `${text} on ${ground}`);
  assert.ok(contrast(colour("control"), colour("ground")) >= 3, "edges of fields");
});

test("the chance scale keeps order and stays inside its box", () => {
  const places = [0, 0.0001, 0.03, 0.5, 0.69, 0.9999, 1].map(scalePosition);
  assert.deepEqual(
    places,
    [...places].sort((a, b) => a - b),
  );
  assert.ok(places.every((x) => x >= 1 && x <= 99));
  assert.equal(scalePosition(0.5), 50);
});

test("time between payments reads naturally", () => {
  assert.equal(timeSince("2018-06-30T20:53", "2018-06-30T20:56"), "3 min later");
  assert.equal(timeSince("2018-06-16T08:56", "2018-06-24T08:36"), "8 days later");
});

test("a decision costs what the prices say", () => {
  assert.equal(cost("approve", "block", true), 100);
  assert.equal(cost("block", "approve", false), 10);
  assert.equal(cost("block", "approve", true), 0);
  assert.equal(cost("ask", "block", true), 2, "asked, and the person was right");
  assert.equal(cost("ask", "approve", true), 102, "asked, and the person was wrong");
});
