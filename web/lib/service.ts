/** Server only: the website asks the model service, so the browser never sees the token. */
const PATIENCE_MS = 45_000; // a sleeping service needs time to start
const WAKING_MS = 2_000;
export const MAX_BODY = 2_000;

const reply = (status: number, message: string, headers?: HeadersInit) =>
  Response.json({ message }, { status, headers: { "cache-control": "no-store", ...headers } });

export const refuse = reply;

export async function askService(path: string, body?: string): Promise<Response> {
  const address = process.env.DISSENTGATE_API_URL;
  const token = process.env.DISSENTGATE_API_TOKEN;
  if (!address || !token) {
    console.error("DISSENTGATE_API_URL or DISSENTGATE_API_TOKEN is not set");
    return reply(503, "The model is not connected right now. The rest of the site still works.");
  }
  const signal = AbortSignal.timeout(PATIENCE_MS);
  const ask = () =>
    fetch(new URL(path, address), {
      method: body === undefined ? "GET" : "POST",
      headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
      body,
      cache: "no-store",
      redirect: "error",
      signal,
    });
  let answer: Response;
  try {
    answer = await ask();
    if (answer.status === 502) {
      // The host may answer 502 while it wakes the service up. Judging changes nothing, so ask once more.
      await new Promise((next) => setTimeout(next, WAKING_MS));
      answer = await ask();
    }
  } catch (error) {
    console.error("model service unreachable", error instanceof Error ? error.name : "unknown");
    return reply(503, "The model is offline right now. Try again in a minute.");
  }
  if (answer.ok) return Response.json(await answer.json(), { headers: { "cache-control": "no-store" } });
  if (answer.status === 422) {
    const { message } = (await answer.json()) as { message: string };
    return reply(422, message);
  }
  if (answer.status === 503)
    return reply(503, "The model is busy. Try again in a few seconds.", { "retry-after": "3" });
  console.error("model service refused", answer.status, answer.headers.get("x-request-id"));
  return reply(502, "The model didn't answer. Try again in a minute.");
}
