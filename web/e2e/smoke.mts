/**
 * Asks a running service or website whether it really works. The release uses it, and so do the checks.
 *
 *   node e2e/smoke.mts service <address> <commit>
 *   node e2e/smoke.mts site <address> <commit>
 */
const PATIENCE_MS = 5 * 60_000; // a new version needs time to start
const PAUSE_MS = 3_000;
const pages = ["/", "/demo", "/findings", "/benchmarks", "/research", "/docs/report", "/about", "/terms", "/privacy"];

const [part, address = "", commit = ""] = process.argv.slice(2);

function must(holds: boolean, what: string) {
  if (!holds) throw new Error(what);
  console.log(`ok  ${what}`);
}

const get = (path: string, options?: RequestInit) =>
  fetch(new URL(path, address), { ...options, signal: AbortSignal.timeout(60_000) });

/** The old version keeps answering until the new one is ready, so wait for the right one. */
async function wait(what: string, ready: () => Promise<boolean>) {
  const end = Date.now() + Number(process.env.SMOKE_PATIENCE_MS ?? PATIENCE_MS);
  while (!(await ready().catch(() => false))) {
    if (Date.now() > end) throw new Error(`gave up waiting: ${what}`);
    await new Promise((next) => setTimeout(next, PAUSE_MS));
  }
  console.log(`ok  ${what}`);
}

async function service() {
  await wait(`the service runs ${commit}`, async () => {
    const health = (await (await get("/health")).json()) as { status: string; commit: string };
    return health.status === "ok" && health.commit === commit;
  });
  must((await get("/v1/stories")).status === 401, "strangers are refused");
}

async function site() {
  await wait(`the site shows ${commit}`, async () => (await (await get("/")).text()).includes(commit));
  const scripts = new Set<string>();
  for (const path of pages) {
    const page = await get(path);
    must(page.ok && page.headers.has("content-security-policy"), `${path} opens with its safety headers`);
    for (const [, script] of (await page.text()).matchAll(/src="(\/_next\/[^"]+)"/g)) if (script) scripts.add(script);
  }
  const code = (await Promise.all([...scripts].map(async (path) => (await get(path)).text()))).join("\n");
  const token = process.env.DISSENTGATE_API_TOKEN;
  must(scripts.size > 0 && !code.includes("DISSENTGATE_API"), "browser code does not name the service's settings");
  if (token) must(!code.includes(token), "browser code does not hold the token");

  const { stories } = (await (await get("/api/stories")).json()) as { stories: { id: string }[] };
  must(stories.length > 0, "the example cards load");
  const judge = (body: unknown) =>
    get("/api/judge", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
  const answer = await judge({ story: stories[0]?.id, step: 0, changes: {} });
  const { decision, chance } = (await answer.json()) as { decision: string; chance: number };
  must(["approve", "ask", "block"].includes(decision) && chance >= 0 && chance <= 1, "the model judges a payment");
  must((await judge({ story: "no-such-card", step: 0, changes: {} })).status === 422, "a wrong question is refused");
}

if (!address || !/^[0-9a-f]{40}$/.test(commit)) throw new Error("Give: service or site, an address, a full commit");
if (part === "service") await service();
else if (part === "site") await site();
else throw new Error(`"${part}" is neither service nor site`);
