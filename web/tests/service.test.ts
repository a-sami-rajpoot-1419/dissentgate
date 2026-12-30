import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { test } from "node:test";
import { askService } from "../lib/service.ts";

/** A stand-in for the model service that gives these answers in turn. */
async function answering(statuses: number[], ask: () => Promise<Response>) {
  let calls = 0;
  const server = createServer((_, reply) => {
    reply.writeHead(statuses[calls++] ?? 500, { "content-type": "application/json" });
    reply.end('{"message":"made up"}');
  });
  await new Promise<void>((ready) => server.listen(0, "127.0.0.1", ready));
  process.env.DISSENTGATE_API_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  process.env.DISSENTGATE_API_TOKEN = "made-up";
  try {
    return { status: (await ask()).status, calls };
  } finally {
    server.close();
  }
}

test("a sleeping service that answers 502 first is asked once more, never twice", async () => {
  const ask = () => askService("/v1/stories");
  assert.deepEqual(await answering([502, 200], ask), { status: 200, calls: 2 });
  assert.deepEqual(await answering([502, 502, 200], ask), { status: 502, calls: 2 });
});

test("other answers are not asked again", async () => {
  const ask = () => askService("/v1/judge", "{}");
  assert.deepEqual(await answering([422, 200], ask), { status: 422, calls: 1 });
  assert.deepEqual(await answering([500, 200], ask), { status: 502, calls: 1 });
});
