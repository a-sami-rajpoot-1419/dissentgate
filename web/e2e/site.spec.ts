import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const answer = (page: Page) => page.getByRole("region", { name: "The model's answer" });
const openStory = async (page: Page, name: string) => {
  await page.goto("/demo");
  await page.getByRole("button", { name }).click();
};

for (const width of [360, 768, 1440]) {
  test(`pages fit and are accessible at ${width} px`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width, height: 800 });
    for (const path of ["/", "/demo", "/data-credits", "/privacy", "/nothing-here"]) {
      await page.goto(path);
      if (path === "/demo") await expect(answer(page).getByText("Chance of fraud:", { exact: false }).last()).toBeVisible();
      const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(wider, path).toBeLessThanOrEqual(0);
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`), path).toEqual([]);
    }
  });
}

test("a stolen card is asked about, then blocked", async ({ page }) => {
  await openStory(page, "A stolen card");
  await page.getByRole("button", { name: "Payment 6:" }).click();
  await expect(answer(page).getByText("You are the person it asks.")).toBeVisible();
  await answer(page).getByRole("button", { name: "Block it" }).click();
  await expect(answer(page).getByText("It was fraud (stolen card).")).toBeVisible();
  await expect(answer(page).getByText("You were right.")).toBeVisible();
  await page.getByRole("button", { name: "Next payment" }).click();
  await expect(answer(page).getByRole("status").first()).toContainText("The model says: Block");
});

test("the model's mistake is shown as one", async ({ page }) => {
  await openStory(page, "A fraud the model misses");
  await page.getByRole("button", { name: "Payment 5:" }).click();
  await answer(page).getByRole("button", { name: "Show what really happened" }).click();
  await expect(answer(page).getByText("The model was wrong.")).toBeVisible();
});

test("a changed payment is judged again and can be undone", async ({ page }) => {
  await page.goto("/demo");
  await page.getByLabel("Amount in dollars").fill("950");
  await page.getByLabel("Paid by").selectOption("online");
  await expect(page.getByLabel("Place")).toBeDisabled();
  await page.getByRole("button", { name: "Judge this version" }).click();
  await expect(answer(page).getByText("You changed this payment")).toBeVisible();
  await page.getByRole("button", { name: "Undo changes" }).click();
  await expect(page.getByLabel("Amount in dollars")).toHaveValue("41.23");
  await expect(answer(page).getByRole("button", { name: "Show what really happened" })).toBeVisible();
});

test("the demo works with the keyboard alone", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "A stolen card" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "A stolen card" })).toBeVisible();
  await page.getByRole("button", { name: "Next payment" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Payment 2:" })).toHaveAttribute("aria-current", "step");
});

test("slow, busy and offline services are explained, and trying again works", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/judge", async (route) => {
    calls += 1;
    if (calls === 1) return route.fulfill({ status: 503, json: { message: "The model is busy. Try again in a few seconds." } });
    if (calls === 2) return route.fulfill({ status: 429, body: "" });
    if (calls === 3) return route.abort();
    await new Promise((done) => setTimeout(done, 3_500));
    return route.continue();
  });
  await page.goto("/demo");
  const again = answer(page).getByRole("button", { name: "Try again" });
  for (const words of ["The model is busy", "That was a lot of questions", "couldn't reach the site"]) {
    await expect(answer(page).getByText(words, { exact: false })).toBeVisible();
    await again.click();
  }
  await expect(answer(page).getByText("Waking the model up")).toBeVisible();
  await expect(answer(page).getByText("Approve").first()).toBeVisible();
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
  await openStory(page, "A stolen card");
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  expect([...others]).toEqual([]);
  expect(await context.cookies()).toEqual([]);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
});
