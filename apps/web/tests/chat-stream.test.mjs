import assert from "node:assert/strict";
import test from "node:test";
import { chatTurn, parseChatEvent } from "../lib/chat.ts";

test("progress frames contain status while final evidence remains a separate event", () => {
  assert.deepEqual(
    parseChatEvent('event: progress\ndata: {"stage":"retrieve"}'),
    {
      kind: "progress",
      data: { stage: "retrieve" },
    },
  );
  assert.equal(parseChatEvent(": heartbeat"), null);
});

test("stream handles split UTF-8 and split event boundaries without leaking partial results", async () => {
  const original = globalThis.fetch;
  const encoder = new TextEncoder();
  const wire = encoder.encode(
    'event: progress\ndata: {"stage":"retrieve"}\n\nevent: result\ndata: {"state":"answered","quote":"café"}\n\n',
  );
  const progress = [];
  globalThis.fetch = async () =>
    new Response(
      new ReadableStream({
        start(controller) {
          for (let i = 0; i < wire.length; i += 3)
            controller.enqueue(wire.slice(i, i + 3));
          controller.close();
        },
      }),
      { headers: { "Content-Type": "text/event-stream" } },
    );
  try {
    const result = await chatTurn({}, new AbortController().signal, (stage) =>
      progress.push(stage),
    );
    assert.deepEqual(progress, ["retrieve"]);
    assert.deepEqual(result, { state: "answered", quote: "café" });
  } finally {
    globalThis.fetch = original;
  }
});

test("truncated stream requires history inspection instead of replaying the request", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () =>
    new Response('event: progress\ndata: {"stage":"retrieve"}\n\n', {
      headers: { "Content-Type": "text/event-stream" },
    });
  try {
    await assert.rejects(
      chatTurn({}, new AbortController().signal, () => {}),
      /Check saved history/,
    );
  } finally {
    globalThis.fetch = original;
  }
});
