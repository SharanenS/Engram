import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { z } from "zod";
import { allowRequest, readJson, sameOrigin } from "../../../../lib/security";
import { configuration, workspace } from "../../../../lib/supabase";

const actionSchema = z.enum([
  "profile",
  "settings",
  "create",
  "rename",
  "members",
  "invite",
  "accept",
  "invitations",
  "revoke_invitation",
  "remove_member",
  "leave",
  "switch",
]);
export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const config = configuration();
  const reply = (value: object, status = 200) =>
    NextResponse.json(value, {
      status,
      headers: { "Cache-Control": "no-store" },
    });
  if (!config || !sameOrigin(request, config.origin))
    return reply({ error: "Request unavailable or origin rejected." }, 403);
  if (!allowRequest("workspace", 120))
    return reply({ error: "Too many requests. Please wait." }, 429);
  if (Number(request.headers.get("content-length") || 0) > 8192)
    return reply({ error: "Request too large." }, 413);
  try {
    const action = actionSchema.parse((await context.params).action);
    const body = z
      .record(z.string(), z.unknown())
      .parse(await readJson(request));
    if (action === "switch") {
      const id = z.uuid().parse(body.workspace_id);
      const snapshot = await workspace("snapshot");
      if (!snapshot.workspaces.some((w: { id: string }) => w.id === id))
        return reply({ error: "Workspace access denied." }, 403);
      (await cookies()).set("engram-workspace", id, {
        httpOnly: true,
        secure: config.production,
        sameSite: "lax",
        path: "/",
      });
      return reply({ redirect: "/app" });
    }
    const result = await workspace(action, body);
    if (
      (action === "create" || action === "accept") &&
      typeof result.id === "string"
    ) {
      (await cookies()).set("engram-workspace", result.id, {
        httpOnly: true,
        secure: config.production,
        sameSite: "lax",
        path: "/",
      });
      return reply({ data: result, redirect: "/app" });
    }
    return reply({ data: result });
  } catch {
    return reply(
      {
        error:
          "Request failed. Check your input, session and workspace access.",
      },
      400,
    );
  }
}
