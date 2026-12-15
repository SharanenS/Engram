import { NextResponse } from "next/server";
import { z } from "zod";
import { emailFailure } from "../../../../lib/auth-feedback";
import { allowRequest, readJson, sameOrigin } from "../../../../lib/security";
import { configuration, supabase, workspace } from "../../../../lib/supabase";

const credentials = z.object({
  email: z.email().max(254),
  password: z.string().min(12).max(128),
});
const login = z.object({
  email: z.email().max(254),
  password: z.string().min(1).max(128),
});
export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const config = configuration();
  const reply = (data: object, status = 200) =>
    NextResponse.json(data, {
      status,
      headers: { "Cache-Control": "no-store" },
    });
  if (!config)
    return reply({ error: "Authentication is not configured." }, 503);
  if (!sameOrigin(request, config.origin))
    return reply({ error: "Request origin rejected." }, 403);
  // One local process, direct development deployment. Do not trust forwarded IP headers.
  if (!allowRequest("auth", 30))
    return reply({ error: "Too many attempts. Please wait ten minutes." }, 429);
  if (Number(request.headers.get("content-length") || 0) > 8192)
    return reply({ error: "Request too large." }, 413);
  try {
    const { action } = await context.params;
    const body = await readJson(request);
    const client = await supabase();
    if (action === "login") {
      const value = login.parse(body);
      const { error } = await client.auth.signInWithPassword(value);
      if (error)
        return reply(
          {
            error:
              "Sign-in failed. Check your email/password and verify your email.",
          },
          400,
        );
      return reply({ redirect: "/app" });
    }
    if (action === "register") {
      const value = credentials.parse(body);
      const { error } = await client.auth.signUp({
        ...value,
        options: { emailRedirectTo: `${config.origin}/auth/callback` },
      });
      if (error)
        return reply(
          emailFailure(error) || {
            error:
              "Registration could not be completed. Try signing in or request verification.",
          },
          emailFailure(error)?.status || 400,
        );
      return reply({
        message:
          "If registration is available for this address, check your email to verify your account.",
      });
    }
    if (action === "reset" || action === "resend") {
      const email = z.email().max(254).parse(body.email);
      const { error } =
        action === "reset"
          ? await client.auth.resetPasswordForEmail(email, {
              redirectTo: `${config.origin}/auth/callback?next=/reset-password`,
            })
          : await client.auth.resend({
              type: "signup",
              email,
              options: { emailRedirectTo: `${config.origin}/auth/callback` },
            });
      const failure = error ? emailFailure(error) : null;
      if (failure) return reply({ error: failure.error }, failure.status);
      return reply({
        message:
          "Request accepted. If this address is eligible, the email service will attempt delivery. Check your inbox and spam folder. Delivery is not yet confirmed.",
      });
    }
    if (action === "password") {
      // Recovery sessions must also pass live application revocation checks.
      await workspace("snapshot");
      const password = z.string().min(12).max(128).parse(body.password);
      const { data, error: identityError } = await client.auth.getUser();
      if (identityError || !data.user)
        return reply(
          { error: "Open a valid recovery link or sign in first." },
          401,
        );
      const { error } = await client.auth.updateUser({ password });
      if (error)
        return reply(
          { error: "Password update failed. Use a fresh recovery link." },
          400,
        );
      await workspace("revoke_all");
      await client.auth.signOut({ scope: "global" });
      return reply({ redirect: "/login?updated=1" });
    }
    if (action === "logout" || action === "revoke-all") {
      await workspace(action === "logout" ? "revoke_session" : "revoke_all");
      const { error } = await client.auth.signOut({
        scope: action === "logout" ? "local" : "global",
      });
      if (error)
        return reply(
          {
            error:
              "Application access revoked; provider sign-out could not be confirmed.",
          },
          503,
        );
      return reply({ redirect: "/login" });
    }
    return reply({ error: "Unknown action." }, 404);
  } catch {
    return reply(
      {
        error:
          "Request could not be completed. Check your input or try again later.",
      },
      400,
    );
  }
}
