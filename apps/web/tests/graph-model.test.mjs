import assert from "node:assert/strict";
import test from "node:test";
import { connected, graphData, sameGraphFacts } from "../lib/graph-model.ts";

const base = {
  id: "fact",
  subject: "a",
  object: "b",
  subject_name: "Alpha",
  subject_kind: "SYSTEM",
  object_name: "Beta",
  object_kind: "COMPONENT",
  predicate: "DEPENDS_ON",
};
test("graph has only evidence-backed edges and stable canonical nodes", () => {
  const result = graphData([
    base,
    { ...base, id: "entity", object: null, predicate: null },
    {
      ...base,
      id: "other",
      subject: "c",
      subject_name: "Alpha",
      object: null,
      predicate: null,
    },
  ]);
  assert.equal(result.nodes.length, 3);
  assert.equal(result.links.length, 1);
  assert.equal(result.nodes.find((n) => n.id === "a").degree, 1);
  assert.equal(result.nodes.filter((n) => n.name === "Alpha").length, 2);
});
test("neighbor highlighting supports graph library mutated endpoints", () => {
  const ids = connected("a", [
    { id: "fact", source: { id: "a" }, target: { id: "b" }, predicate: "USES" },
  ]);
  assert.deepEqual([...ids].sort(), ["a", "b"]);
  assert.equal(connected(null, []).size, 0);
});

test("graph updates preserve surviving node positions and discard removed nodes", () => {
  const before = graphData([base]);
  const selected = before.nodes.find((node) => node.id === "a");
  Object.assign(selected, { x: 913, y: -74, z: 22, vx: 0.4 });
  const after = graphData(
    [{ ...base, object: "c", object_name: "Gamma" }],
    before,
  );
  assert.equal(
    after.nodes.find((node) => node.id === "a"),
    selected,
  );
  assert.equal(selected.x, 913);
  assert.equal(selected.vx, 0.4);
  assert.equal(
    after.nodes.some((node) => node.id === "b"),
    false,
  );
  assert.equal(after.links[0].target, "c");
});
test("permission refresh ignores ordering but detects revoked or changed evidence", () => {
  const other = { ...base, id: "second", review: "UNREVIEWED" };
  assert.equal(
    sameGraphFacts([base, other], [{ ...other }, { ...base }]),
    true,
  );
  assert.equal(sameGraphFacts([base, other], [base]), false);
  assert.equal(
    sameGraphFacts([base, other], [base, { ...other, review: "VERIFIED" }]),
    false,
  );
});
