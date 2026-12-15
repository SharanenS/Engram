// Guarded declaration-only repair for auth-js' future WebAuthn DOM wrapper.
// TS 7's native toJSON type conflicts with the library's explicit override.
// Omit only that overridden member; runtime code and strict checking are unchanged.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";

const file = new URL(
  "./node_modules/@supabase/auth-js/dist/module/lib/webauthn.dom.d.ts",
  import.meta.url,
);
const version = JSON.parse(
  readFileSync(
    new URL("./node_modules/@supabase/auth-js/package.json", import.meta.url),
    "utf8",
  ),
).version;
const originalHash =
  "6b5b828d450e54fb2d69d3556aebcdb90d2cd7a98112147c7e41f7bd6f52ea67";
const before =
  "interface PublicKeyCredentialFuture<T extends PublicKeyCredentialJSON = PublicKeyCredentialJSON> extends PublicKeyCredential {";
const after = before.replace(
  "extends PublicKeyCredential {",
  'extends Omit<PublicKeyCredential, "toJSON"> {',
);
let data = readFileSync(file, "utf8");
if (version !== "2.120.0")
  throw new Error("Review auth-js declaration repair for the changed version");
const unpatched = data.includes(after) ? data.replace(after, before) : data;
if (createHash("sha256").update(unpatched).digest("hex") !== originalHash)
  throw new Error("Unexpected auth-js declaration content");
if (data.includes(before)) {
  data = data.replace(before, after);
  writeFileSync(file, data);
}
console.log(
  "Verified auth-js declaration repair; runtime JavaScript unchanged.",
);
