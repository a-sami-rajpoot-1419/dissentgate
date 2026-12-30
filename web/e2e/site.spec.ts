import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const call = (page: Page, name: "Approve" | "Block") => page.getByRole("button", { name, exact: true }).click();
const row = (page: Page, name: string) =>
  page.getByRole("row").filter({ has: page.getByRole("rowheader", { name, exact: true }) });

const paths = [
  ...[
    "/",
    "/findings",
    "/benchmarks",
    "/research",
    "/about",
    "/docs",
    "/docs/report",
    "/docs/api",
    "/docs/architecture",
  ],
  ...[
    "/docs/deployment",
    "/docs/decisions",
    "/docs/results/stage-2",
    "/terms",
    "/privacy",
    "/cookies",
    "/data-credits",
    "/nothing-here",
  ],
];

for (const width of [360, 768, 1440]) {
  test(`pages fit and are accessible at ${width} px`, async ({ page }) => {
    test.setTimeout(90_000); // many pages, each with a full accessibility check
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 800 });
    const check = async (where: string) => {
      const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(wider, where).toBeLessThanOrEqual(0);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(
        violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`),
        where,
      ).toEqual([]);
    };
    for (const path of paths) {
      await page.goto(path);
      await check(path);
    }
    await page.goto("/demo");
    await expect(page.getByRole("heading", { name: "Your call" })).toBeVisible();
    await check("before the call");
    await call(page, "Approve");
    await expect(page.getByRole("heading", { name: "It was honest" })).toBeVisible();
    await check("after the call");
    await page.getByRole("button", { name: "Change a payment" }).click();
    await page.getByRole("button", { name: "Pay online instead" }).click();
    await expect(page.getByText("That changed the decision")).toBeVisible();
    await check("a changed payment");
  });
}

test("a shift hides the answer, reveals it, keeps score and ends", async ({ page }) => {
  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Your call" })).toBeVisible();
  await expect(page.getByText("The gate says")).toHaveCount(0);
  await expect(page.getByText("Most suspicious payment")).toHaveCount(0);
  const seen: string[] = [];
  for (let i = 0; i < 6; i++) {
    await call(page, "Approve");
    await expect(page.getByRole("heading", { name: /It was (fraud|honest)/ })).toBeFocused();
    seen.push(`${await row(page, "The gate").innerText()}`.replace(/\s+/g, " ").trim());
    await page.getByRole("button", { name: i < 5 ? "Next payment" : "See how the shift went" }).click();
  }
  expect(seen).toEqual([
    "The gate Approve 0 points",
    "The gate Approve 100 points",
    "The gate Ask a person 102 points",
    "The gate Block 0 points",
    "The gate Block 0 points",
    "The gate Block 0 points",
  ]);
  await expect(page.getByRole("heading", { name: "The gate beat you" })).toBeVisible();
  await expect(row(page, "You")).toContainText("500 points");
  await expect(row(page, "The gate")).toContainText("202 points");
  await expect(row(page, "The gate without the card's past")).toContainText("500 points");
  await page.getByRole("button", { name: "Next card" }).click();
  await expect(page.getByRole("region", { name: "New Jersey traveller" })).toBeVisible();
});

test("a visitor can beat the gate, and the cards do not all end the same", async ({ page }) => {
  await page.goto("/demo");
  const decisions = new Set<string>();
  const cards = page.getByRole("group", { name: "Choose a card" }).getByRole("button");
  await expect(cards).toHaveCount(6);
  for (const card of ["Charlotte regular", "Honolulu coffee drinker"]) {
    await cards.filter({ hasText: card }).click();
    for (let more = true; more; ) {
      await call(page, "Block");
      decisions.add((await row(page, "The gate").getByRole("cell").first().innerText()).trim());
      const next = page.getByRole("button", { name: "Next payment" });
      more = await next.isVisible();
      await (more ? next : page.getByRole("button", { name: "See how the shift went" })).click();
    }
    if (card === "Charlotte regular")
      await expect(page.getByRole("heading", { name: "You beat the gate" })).toBeVisible();
  }
  expect([...decisions].sort()).toEqual(["Approve", "Block"]);
});

test("every change is judged at once, compared and remembered", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Change a payment" }).click();
  const status = page.getByRole("status");
  await expect(status).toContainText("Now change something");
  await page.getByRole("button", { name: "Pay online instead" }).click();
  await expect(status).toContainText("Block");
  await expect(page.getByText('from "Approve" to "Block"')).toBeVisible();
  await expect(page.getByLabel("Place")).toBeDisabled();
  await page.getByLabel("Amount in dollars").fill("0");
  await expect(page.getByText("Enter an amount from 0.01 to 20,000.")).toBeVisible();
  await page.getByLabel("Amount in dollars").fill("950");
  await expect(row(page, "$950.00, online")).toBeVisible();
  await expect(row(page, "Online")).toContainText("Block");
  await page.getByRole("button", { name: "Put it back" }).click();
  await expect(page.getByLabel("Amount in dollars")).toHaveValue("120");
  await expect(status).toContainText("Now change something");
});

test("the demo works with the keyboard alone", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Block", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "It was honest" })).toBeFocused();
  await expect(row(page, "You")).toContainText("10 points");
  await page.getByRole("button", { name: "Next payment" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Payment 2 of 6")).toBeVisible();
});

test("the research page shows every round, and the map leads to it", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "See everything we tried" }).click();
  await expect(page.getByRole("heading", { name: "How we got here" })).toBeVisible();
  const rounds = page.getByRole("article");
  await expect(rounds).toHaveCount(await page.locator("ol").first().getByRole("listitem").count());
  await page.getByRole("link", { name: /^The last try at voting/ }).click();
  await expect(page.locator("#final-try")).toBeInViewport();
  await expect(page.locator("#final-try")).toContainText("Failed");
});

test("every internal link on every page leads somewhere", async ({ request }) => {
  test.setTimeout(60_000);
  const [waiting, ids, links] = [["/"], new Map<string, Set<string>>(), new Set<string>()];
  for (let path = waiting.pop(); path; path = waiting.pop()) {
    if (ids.has(path)) continue;
    const answer = await request.get(path);
    expect(answer.status(), path).toBe(200);
    const html = await answer.text();
    ids.set(path, new Set([...html.matchAll(/ id="([^"]+)"/g)].map((found) => found[1] ?? "")));
    for (const [, href = ""] of html.matchAll(/<a [^>]*href="([/#][^"]*)"/g)) {
      const link = href.startsWith("#") ? path + href : href;
      links.add(link);
      waiting.push(link.split("#")[0] ?? "/");
    }
  }
  expect(ids.size).toBeGreaterThan(35);
  for (const link of links) {
    const [path = "", id] = link.split("#");
    if (id) expect(ids.get(path)?.has(id), link).toBe(true);
  }
});

test("the search box finds a heading and opens it", async ({ page }) => {
  await page.goto("/docs");
  const box = page.getByRole("searchbox", { name: "Search titles and headings" });
  await box.fill("zebra crossing");
  await expect(page.getByText("No heading has these words.")).toBeVisible();
  await box.fill("wrong could");
  await page.getByRole("link", { name: /What could make us wrong/ }).click();
  await expect(page).toHaveURL(/\/docs\/report#7-what-could-make-us-wrong$/);
  await expect(page.getByRole("heading", { name: /What could make us wrong/ })).toBeInViewport();
});

test("a search list that does not load is explained, and typing tries again", async ({ page }) => {
  let offline = true;
  await page.route("**/docs/search.json", (route) => (offline ? route.abort() : route.continue()));
  await page.goto("/docs");
  const box = page.getByRole("searchbox");
  await box.fill("exam");
  await expect(page.getByText("The search list didn't load")).toBeVisible();
  offline = false;
  await box.fill("final exam");
  await expect(
    page
      .getByRole("search")
      .getByRole("link", { name: /The final exam/ })
      .first(),
  ).toBeVisible();
});

test("our drawings hold the same words as the diagrams on GitHub", async ({ page }) => {
  const words = (text: string) => text.replace(/<br\/?>|\s/g, "");
  let checked = 0;
  for (const [path, file] of [
    ["/docs/report", "REPORT.md"],
    ["/docs/architecture", "ARCHITECTURE.md"],
    ["/docs/scope", "SCOPE.md"],
  ] as const) {
    await page.goto(path);
    const drawings = await page.locator("figure svg").evaluateAll((all) => all.map((svg) => svg.textContent ?? ""));
    const codes = [...readFileSync(`../docs/${file}`, "utf8").matchAll(/```mermaid\n([\s\S]*?)```/g)].map(
      (found) => found[1] ?? "",
    );
    expect(drawings).toHaveLength(codes.length);
    const tight = await page
      .locator("figure svg g")
      .evaluateAll((all) =>
        (all as SVGGElement[])
          .filter(
            (g) =>
              (g.querySelector("rect")?.width.baseVal.value ?? 0) < (g.querySelector("text")?.getBBox().width ?? 0) + 8,
          )
          .map((g) => g.textContent),
      );
    expect(tight, "words that touch the edge of their box").toEqual([]);
    codes.forEach((code, i) => {
      const drawing = words(drawings[i] ?? "");
      const lines = code
        .split("\n")
        .filter((line) => !line.includes("acc"))
        .join("\n");
      const labels = [
        ...[...lines.matchAll(/\w[[({]+"?([^"\])}\n]+)"?[\])}]+/g)].map((found) => found[1]),
        ...[...lines.matchAll(/\|"?([^"|]+)"?\|/g)].map((found) => found[1]),
        ...[...lines.matchAll(/(?:>>|\bas )\w*:? ?(.+)/g)].map((found) => found[1]),
      ];
      expect(labels.length, code).toBeGreaterThan(5);
      for (const label of labels) expect(drawing, label).toContain(words(label ?? ""));
      checked += labels.length;
    });
  }
  expect(checked).toBeGreaterThan(30);
});

test("the site stays out of search engines until it has a public address", async ({ page, request }) => {
  await page.goto("/docs/report");
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex");
  expect(await (await request.get("/sitemap.xml")).text()).not.toContain("<url>");
});

test("the about page names the author and every account", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "About" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Abdul Sami Bin Anwar");
  const links = await page
    .getByRole("main")
    .getByRole("listitem")
    .getByRole("link")
    .evaluateAll((all) => all.map((a) => a.getAttribute("href")));
  for (const start of [
    "https://abdulsamibinanwar.vercel.app",
    "mailto:abdulsamibinanwar2205@gmail.com",
    "https://github.com/a-sami-rajpoot-1419",
    "https://www.linkedin.com/in/abdul-sami-x1419",
    "https://x.com/AbdulSamiRajpo3",
    "https://www.credly.com/users/abdul-sami-bin-anwar",
  ])
    expect(links).toContain(start);
});

test("slow, busy and offline services are explained, and trying again works", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/judge", async (route) => {
    calls += 1;
    if (calls === 1)
      return route.fulfill({ status: 503, json: { message: "The model is busy. Try again in a few seconds." } });
    if (calls === 2) return route.fulfill({ status: 429, body: "" });
    if (calls === 3) return route.abort();
    await new Promise((done) => setTimeout(done, 3_500));
    return route.continue();
  });
  await page.goto("/demo");
  for (const words of ["The model is busy", "That was a lot of questions", "couldn't reach the site"]) {
    await expect(page.getByText(words, { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Try again" }).click();
  }
  await expect(page.getByText("Waking the model up")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your call" })).toBeVisible();
});

test("the website's own address refuses what it should", async ({ request }) => {
  const ask = (data: string, headers = {}) =>
    request.post("/api/judge", { data, headers: { "content-type": "application/json", ...headers } });
  expect((await ask('{"story":"ordinary","step":0}')).status()).toBe(200);
  expect((await ask('{"story":"ordinary","step":0,"card":"4111"}')).status()).toBe(422);
  expect((await ask("x".repeat(3000))).status()).toBe(413);
  expect((await ask("{}", { "sec-fetch-site": "cross-site" })).status()).toBe(403);
});

test("nothing is stored and no other site is contacted", async ({ page, context }) => {
  const others = new Set<string>();
  page.on("request", (request) => {
    const { hostname, protocol } = new URL(request.url());
    if (protocol.startsWith("http") && hostname !== "localhost") others.add(hostname);
  });
  await page.goto("/demo");
  await call(page, "Approve");
  await expect(page.getByRole("heading", { name: "It was honest" })).toBeVisible();
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  expect([...others]).toEqual([]);
  expect(await context.cookies()).toEqual([]);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
});
