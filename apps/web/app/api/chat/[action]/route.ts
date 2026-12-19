import { NextResponse } from "next/server";
import { allowRequest, readJson, sameOrigin } from "../../../../lib/security";
import { configuration, supabase } from "../../../../lib/supabase";

export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const reply = (error: string, status: number) =>
    NextResponse.json(
      { error },
      {
        status,
        headers: { "Cache-Control": "private, no-store" },
      },
    );
  const config = configuration();
  if (!config || !sameOrigin(request, config.origin))
    return reply("Request origin rejected.", 403);
  const { action } = await context.params;
  if (
    ![
      "list",
      "create",
      "rename",
      "delete",
      "history",
      "feedback",
      "attach",
      "cancel",
      "status",
      "turn",
      "resume",
    ].includes(action)
  )
    return reply("Unknown action.", 404);
  if (
    !allowRequest(
      action === "turn" || action === "resume" ? "chat-turn" : "chat-read",
      action === "turn" || action === "resume" ? 12 : 120,
    )
  )
    return reply("Request limit reached. Please wait.", 429);
  try {
    const { data } = await (await supabase()).auth.getSession();
    if (!data.session) return reply("Sign in again to continue.", 401);
    const result = await fetch(`${config.api}/api/v1/chat/${action}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(await readJson(request)),
      cache: "no-store",
      signal: AbortSignal.any([
        request.signal,
        AbortSignal.timeout(
          action === "turn" || action === "resume" ? 80000 : 15000,
        ),
      ]),
    });
    if (!result.ok)
      return reply(
        result.status === 401 || result.status === 403
          ? "Session, conversation or source access changed. Check your workspace."
          : result.status === 409
            ? "An attached source is unavailable. Update your attachments."
            : "The conversation request could not finish. Check the API and Phase 08 setup.",
        result.status,
      );
    if (result.headers.get("Content-Type")?.includes("text/event-stream"))
      return new Response(result.body, {
        headers: {
          "Content-Type": "text/event-stream",
          "Cache-Control": "private, no-store",
          "X-Accel-Buffering": "no",
        },
      });
    return NextResponse.json(await result.json(), {
      headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return reply(
      "Connection interrupted. Check saved history before sending another request.",
      503,
    );
  }
}
