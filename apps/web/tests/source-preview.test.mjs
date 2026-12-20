import assert from "node:assert/strict";
import test from "node:test";
import {
  pullRequestLines,
  sourcePassage,
  sourcePreview,
  sourceVersionLink,
} from "../lib/source-preview.ts";

test("complete GitHub file previews omit the import envelope but preserve source content", () => {
  const content = "# Synthetic README\n\nMira reviews RelayGuard.";
  const snapshot = `# GitHub file: file:README.md\n\nRepository: synthetic/demo\nRevision: abc\n\n\`\`\`text\n${content}\n\`\`\`\n`;
  assert.equal(sourcePassage(snapshot, { kind: "file" }), content);
  assert.equal(
    sourcePreview(snapshot, { kind: "file" }),
    "Synthetic README Mira reviews RelayGuard.",
  );
  assert.equal(sourcePassage(snapshot), snapshot);
  assert.equal(
    sourcePassage(snapshot.slice(0, -7), { kind: "file" }),
    snapshot.slice(0, -7),
  );
});

test("long previews end at a complete sentence or word with an explicit ellipsis", () => {
  const sentence =
    "RelayGuard must retain the original payment result for every retry. ";
  const preview = sourcePreview(sentence.repeat(12));
  assert.ok(preview.endsWith(". …"));
  assert.ok(preview.length <= 363);
  const words = sourcePreview("idempotency ".repeat(70));
  assert.ok(words.endsWith("idempotency …"));
  assert.equal(
    sourcePreview("x".repeat(400)),
    "Open the source to read this passage.",
  );
});

test("short passages remain complete and version links preserve exact identifiers", () => {
  assert.equal(sourcePreview("Mira reviews changes."), "Mira reviews changes.");
  assert.equal(
    sourceVersionLink("source/a", "version&2"),
    "/app/knowledge?source=source%2Fa&version=version%262",
  );
  assert.equal(
    sourcePreview("<script>synthetic</script>"),
    "<script>synthetic</script>",
  );
});

test("GitHub issue and comment previews separate importer metadata from the passage", () => {
  const snapshot =
    "# GitHub comment: comment:42\n\nRepository: synthetic/demo\nRevision: 2026-12-20\n\nSynthetic review: relayguardcommentcheck\n";
  assert.equal(
    sourcePassage(snapshot, { kind: "comment" }),
    "Synthetic review: relayguardcommentcheck\n",
  );
  assert.equal(sourcePassage(snapshot, { kind: "issue" }), snapshot);
});

test("pull request display preserves patch signs and distinguishes additions from removals", () => {
  const patch =
    "### review-notes.md (modified)\n\n```diff\n@@ -1,1 +1,2 @@\n-old line\n+new line\n+<script>synthetic</script>\n```";
  const lines = pullRequestLines(patch);
  assert.equal(
    lines.find((line) => line.kind === "heading").text,
    "review-notes.md (modified)",
  );
  assert.deepEqual(
    lines
      .filter((line) => ["add", "remove"].includes(line.kind))
      .map((line) => line.text),
    ["-old line", "+new line", "+<script>synthetic</script>"],
  );
  assert.ok(!lines.some((line) => line.text.startsWith("```")));
  const preview = sourcePreview(patch, { kind: "pull" });
  assert.ok(preview.includes("Removed: old line"));
  assert.ok(preview.includes("Added: new line"));
  assert.ok(!preview.includes("@@"));
});
