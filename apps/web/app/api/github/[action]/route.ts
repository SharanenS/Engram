import { NextResponse } from "next/server";
import { githubAuthorizationURL } from "../../../../lib/github";
import { allowRequest, readJson, sameOrigin } from "../../../../lib/security";
import { configuration, supabase } from "../../../../lib/supabase";

export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const reply = (error: string, status: number) =>
    NextResponse.json(
      { error },
      { status, headers: { "Cache-Control": "private, no-store" } },
    );
  const config = configuration();
  if (!config || !sameOrigin(request, config.origin))
    return reply("Request origin rejected.", 403);
  const { action } = await context.params;
  if (!["list", "begin", "sync", "disconnect"].includes(action))
    return reply("Unknown integration action.", 404);
  if (!allowRequest("github-owner", 40))
    return reply("Please wait before another integration request.", 429);
  try {
    const { data } = await (await supabase()).auth.getSession();
    if (!data.session) return reply("Sign in again to continue.", 401);
    const result = await fetch(`${config.api}/api/v1/github/${action}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(await readJson(request)),
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!result.ok)
      return reply(
        result.status === 403
          ? "Only the workspace owner can manage GitHub."
          : "GitHub is unavailable. Check the App setup and API before trying again.",
        result.status,
      );
    const response = await result.json();
    if (action === "begin") {
      githubAuthorizationURL(response.url);
      if (typeof response.verifier !== "string")
        return reply("Authorization setup could not be verified.", 502);
      const output = NextResponse.json(
        { url: response.url },
        { headers: { "Cache-Control": "private, no-store" } },
      );
      output.cookies.set("engram_github_pkce", response.verifier, {
        httpOnly: true,
        secure: config.origin.startsWith("https:"),
        sameSite: "lax",
        maxAge: 600,
        path: "/api/github/callback",
      });
      return output;
    }
    return NextResponse.json(response, {
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return reply("Connection unavailable. No automatic retry was made.", 503);
  }
}
