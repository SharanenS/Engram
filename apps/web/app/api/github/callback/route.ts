import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { configuration, supabase } from "../../../../lib/supabase";

export async function GET(request: Request) {
  const config = configuration();
  if (!config)
    return new Response("Integration configuration unavailable.", {
      status: 503,
    });
  let outcome = "failed";
  try {
    const url = new URL(request.url);
    const code = url.searchParams.get("code") || "";
    const state = url.searchParams.get("state") || "";
    const verifier = (await cookies()).get("engram_github_pkce")?.value || "";
    const { data } = await (await supabase()).auth.getSession();
    if (
      code.length > 1024 ||
      state.length > 150 ||
      !code ||
      !state ||
      !verifier ||
      !data.session
    )
      throw new Error("Invalid callback");
    const result = await fetch(`${config.api}/api/v1/github/callback`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        workspace_id: state.split(".")[0],
        code,
        state,
        verifier,
      }),
      cache: "no-store",
      signal: AbortSignal.timeout(65000),
    });
    if (result.ok && (await result.json()).state === "connected")
      outcome = "connected";
  } catch {
    /* No OAuth code, verifier or provider body enters a message or log. */
  }
  const response = NextResponse.redirect(
    new URL(`/app/integrations?github=${outcome}`, config.origin),
  );
  response.cookies.set("engram_github_pkce", "", {
    maxAge: 0,
    path: "/api/github/callback",
    httpOnly: true,
    sameSite: "lax",
    secure: config.origin.startsWith("https:"),
  });
  response.headers.set("Cache-Control", "private, no-store");
  response.headers.set("Referrer-Policy", "no-referrer");
  return response;
}
