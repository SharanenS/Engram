import assert from "node:assert/strict";
import test from "node:test";
import { conversationEndKey } from "../lib/chat.ts";
import { searchResultNotice } from "../lib/rag.ts";

const first = { id: "first", state: "complete", result: { state: "answered" } };
const second = {
  id: "second",
  state: "complete",
  result: { state: "search_results" },
};
const key = (turns, current = "", reply, busy = false) =>
  conversationEndKey(turns, current, Boolean(current), reply, busy);

test("a new question and its validated answer advance the conversation end anchor", () => {
  assert.notEqual(key([first]), key([first], "new-turn", undefined, true));
  assert.notEqual(
    key([first], "new-turn", undefined, true),
    key([first], "new-turn", "answered"),
  );
  assert.notEqual(key([first]), key([first, second]));
});

test("feedback updates and loading older messages preserve the reading position", () => {
  assert.equal(key([first]), key([{ ...first, rating: 1 }]));
  assert.equal(key([second]), key([first, second]));
  assert.equal(key([first]), key([{ ...first, result: { ...first.result } }]));
});

test("saved quota fallback is distinguished from an AI answer or context-resolution failure", () => {
  const notice = searchResultNotice("quota_paused");
  assert.match(notice, /capacity is paused/);
  assert.match(notice, /No AI answer was generated/);
  assert.doesNotMatch(notice, /No AI request was made|context.*failed/i);
  assert.match(searchResultNotice("keyword_search"), /no AI request made/);
  assert.match(searchResultNotice("needs_indexing"), /indexing is incomplete/);
});
