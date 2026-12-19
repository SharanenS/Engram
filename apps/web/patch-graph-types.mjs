// Temporary, reviewed declaration fixes for the exact versions in the manifest.
// No runtime code changes, error suppression, or permissive `any` declarations.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";

const root = new URL("./", import.meta.url);
const digest = (value) => createHash("sha256").update(value).digest("hex");
const patches = JSON.parse(
  readFileSync(new URL("graph-type-patches.json", root), "utf8"),
);
const types = JSON.parse(
  readFileSync(new URL("node_modules/@types/three/package.json", root), "utf8"),
);
if (types.version !== "0.187.0")
  throw new Error(
    "Review graph type patches against the changed Three.js types first.",
  );

// Validate every input before writing any dependency file. Unknown versions or
// contents fail closed; a later upstream update requires removing/reviewing this.
const writes = [];
for (const patch of patches) {
  const base = new URL(`node_modules/${patch.package}/`, root);
  const installed = JSON.parse(
    readFileSync(new URL("package.json", base), "utf8"),
  );
  if (installed.version !== patch.version)
    throw new Error(`Unexpected ${patch.package} version; review patches.`);
  const file = new URL(patch.file, base);
  const original = readFileSync(file);
  if (digest(original) === patch.patched_sha256) continue;
  if (digest(original) !== patch.original_sha256)
    throw new Error(
      `Unexpected ${patch.package} declaration contents; no patches applied.`,
    );
  let updated = original.toString("utf8");
  for (const replacement of patch.replacements) {
    if (updated.split(replacement.before).length !== 2)
      throw new Error(`Ambiguous ${patch.package} declaration patch.`);
    updated = updated.replace(replacement.before, replacement.after);
  }
  if (digest(updated) !== patch.patched_sha256)
    throw new Error(`Patched ${patch.package} checksum mismatch.`);
  writes.push([file, updated]);
}
for (const [file, updated] of writes) writeFileSync(file, updated);
console.log(
  `Graph declaration patches verified; applied ${writes.length} file(s). Runtime JavaScript unchanged.`,
);
