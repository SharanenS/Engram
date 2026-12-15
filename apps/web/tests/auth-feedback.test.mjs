import assert from "node:assert/strict";
import test from "node:test";
import {
  callbackDestination,
  callbackMessages,
  callbackNotice,
  emailFailure,
} from "../lib/auth-feedback.ts";

test("a valid first verification/recovery click reaches its intended destination", async () => {
  const calls = [];
  const auth = {
    exchangeCodeForSession: async (...args) => {
      calls.push(args);
      return { error: null };
    },
    getUser: async () => {
      throw new Error("Extra lookup must not happen after a valid exchange");
    },
  };
  assert.equal(
    await callbackDestination(auth, "synthetic-code", false, "synthetic-flow"),
    "/app",
  );
  assert.deepEqual(calls[0], ["synthetic-code", { flowId: "synthetic-flow" }]);
  assert.equal(
    await callbackDestination(auth, "synthetic-code", true),
    "/reset-password",
  );
});

test("a consumed verification link can reuse verified sign-in but never bypass recovery", async () => {
  let lookups = 0;
  const auth = {
    exchangeCodeForSession: async () => ({
      error: { code: "flow_state_not_found" },
    }),
    getUser: async () => {
      lookups++;
      return { data: { user: { email_confirmed_at: "2026-01-01" } } };
    },
  };
  assert.equal(await callbackDestination(auth, "consumed-code", false), "/app");
  assert.equal(
    await callbackDestination(auth, "consumed-code", true),
    "/login?error=recovery",
  );
  assert.equal(lookups, 1);
  auth.getUser = async () => ({ data: { user: null } });
  assert.equal(
    await callbackDestination(auth, "consumed-code", false),
    "/login?error=verification",
  );
});

test("transport failure does not mislabel a link as expired or trigger another provider call", async () => {
  const auth = {
    exchangeCodeForSession: async () => ({
      error: { name: "AuthRetryableFetchError" },
    }),
    getUser: async () => {
      throw new Error("Unexpected lookup");
    },
  };
  assert.equal(
    await callbackDestination(auth, "synthetic-code", false),
    "/login?error=connection",
  );
  assert.equal(
    await callbackDestination(auth, null, true),
    "/login?error=recovery",
  );
});

test("mail limits and delivery failures are not reported as sent", () => {
  assert.equal(emailFailure({ status: 429 })?.status, 429);
  assert.equal(
    emailFailure({ code: "over_email_send_rate_limit" })?.status,
    429,
  );
  assert.equal(
    emailFailure({ code: "email_address_not_authorized" })?.status,
    503,
  );
  assert.equal(emailFailure({ status: 500 })?.status, 503);
  assert.equal(emailFailure({ code: "user_not_found" }), null);
});
test("callback errors distinguish transport from recovery without assuming expiry", () => {
  assert.equal(
    callbackNotice({ name: "AuthRetryableFetchError" }, false),
    "connection",
  );
  assert.equal(callbackNotice({ code: "otp_expired" }, true), "recovery");
  assert.equal(
    callbackNotice({ code: "pkce_code_verifier_not_found" }, false),
    "verification",
  );
  assert.equal(callbackNotice(null, false), "verification");
  assert.match(callbackMessages.verification, /sign in below/);
  assert.doesNotMatch(callbackMessages.verification, /invalid or expired/);
});
