import assert from "node:assert/strict";
import { test } from "node:test";
import { riskDraft, riskRevision } from "../lib/prevention.ts";

test("risk discussion identifies immutable revision and preserves hypothesis wording", () => {
  const revision = `${"a".repeat(40)}:${"b".repeat(40)}:2026-01-01T00:00:00Z`;
  assert.equal(riskRevision(revision), "aaaaaaaa → bbbbbbbb");
  const draft = riskDraft({
    component: "RelayGuard",
    revision,
    cutoff: "2026-01-01",
    findings: [],
  });
  assert.match(draft, /hypotheses/);
  assert.match(draft, /2026-01-01/);
  assert.ok(draft.length <= 1200);
});
