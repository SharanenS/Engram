import assert from "node:assert/strict";
import test from "node:test";
import {
  allowRequest,
  readBytes,
  readJson,
  safeNext,
  sameOrigin,
} from "../lib/security.ts";

test("binary upload limits also apply without content-length", async () => {
  const valid = new Request("http://localhost", {
    method: "POST",
    body: new Uint8Array([1, 2, 3]),
  });
  assert.deepEqual(Array.from(await readBytes(valid, 3)), [1, 2, 3]);
  await assert.rejects(
    readBytes(
      new Request("http://localhost", {
        method: "POST",
        body: new Uint8Array(5),
      }),
      4,
    ),
  );
});

test("callback redirect rejects external and protocol-relative targets", () => {
  for (const value of [
    null,
    "https://evil.test",
    "//evil.test",
    "/app/../evil",
  ])
    assert.equal(safeNext(value), "/app");
  assert.equal(safeNext("/reset-password"), "/reset-password");
});
test("mutations require exact origin and reject cross-site browser requests", () => {
  const origin = "http://localhost:58240";
  assert.equal(sameOrigin(new Request(origin), origin), false);
  assert.equal(
    sameOrigin(
      new Request(origin, {
        headers: { origin, "sec-fetch-site": "same-origin" },
      }),
      origin,
    ),
    true,
  );
  assert.equal(
    sameOrigin(
      new Request(origin, {
        headers: { origin, "sec-fetch-site": "cross-site" },
      }),
      origin,
    ),
    false,
  );
  assert.equal(
    sameOrigin(
      new Request(origin, { headers: { origin: `${origin}.evil.test` } }),
      origin,
    ),
    false,
  );
});
test("bounded local rate window expires", () => {
  assert.equal(allowRequest("test", 1, 0), true);
  assert.equal(allowRequest("test", 1, 0), false);
  assert.equal(allowRequest("test", 1, 600001), true);
});
test("body limit also rejects requests without content-length", async () => {
  await assert.rejects(
    readJson(
      new Request("http://localhost", {
        method: "POST",
        body: "a".repeat(8193),
      }),
    ),
  );
  assert.deepEqual(
    await readJson(
      new Request("http://localhost", { method: "POST", body: '{"ok":true}' }),
    ),
    { ok: true },
  );
});
