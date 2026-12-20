import assert from "node:assert/strict";
import test from "node:test";
import { githubAuthorizationURL, readGitHubWebhook } from "../lib/github.ts";

test("GitHub authorization navigation accepts only the fixed HTTPS OAuth endpoint", () => {
  assert.equal(
    githubAuthorizationURL(
      "https://github.com/login/oauth/authorize?state=synthetic",
    ).hostname,
    "github.com",
  );
  for (const url of [
    "https://other.example/login/oauth/authorize",
    "http://github.com/login/oauth/authorize",
    "https://user:password@github.com/login/oauth/authorize",
    "https://github.com/other",
    "https://github.com/login/oauth/authorize#fragment",
  ])
    assert.throws(() => githubAuthorizationURL(url));
});

test("raw webhook forwarding preserves whitespace and Unicode bytes exactly", async () => {
  const raw = new TextEncoder().encode('{ "body": "synthetic café" }\n');
  const received = await readGitHubWebhook(
    new Request("https://local.example/webhook", { method: "POST", body: raw }),
  );
  assert.deepEqual(received, raw);
});

test("webhook body cap applies to chunked requests without content length", async () => {
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(new Uint8Array(8));
      controller.enqueue(new Uint8Array(8));
      controller.close();
    },
  });
  const request = new Request("https://local.example/webhook", {
    method: "POST",
    body: stream,
    duplex: "half",
  });
  await assert.rejects(
    readGitHubWebhook(request, 12),
    (error) => error.status === 413,
  );
});

test("stalled webhook bodies are bounded by a deadline", async () => {
  const stream = new ReadableStream({ start() {}, cancel() {} });
  const request = new Request("https://local.example/webhook", {
    method: "POST",
    body: stream,
    duplex: "half",
  });
  await assert.rejects(
    readGitHubWebhook(request, 100, 10),
    (error) => error.status === 408,
  );
});
