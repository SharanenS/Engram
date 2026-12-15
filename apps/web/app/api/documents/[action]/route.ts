import { NextResponse } from "next/server";
import { z } from "zod";
import {
  allowRequest,
  readBytes,
  readJson,
  sameOrigin,
} from "../../../../lib/security";
import { configuration, supabase } from "../../../../lib/supabase";

export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const config = configuration();
  const reply = (data: object, status = 200) =>
    NextResponse.json(data, {
      status,
      headers: { "Cache-Control": "private, no-store" },
    });
  if (!config || !sameOrigin(request, config.origin))
    return reply({ error: "Request origin rejected." }, 403);
  const action = (await context.params).action;
  if (
    ![
      "upload",
      "list",
      "detail",
      "original",
      "retry",
      "visibility",
      "delete",
    ].includes(action)
  )
    return reply({ error: "Unknown action." }, 404);
  if (
    !allowRequest(
      action === "upload" ? "document-upload" : "documents",
      action === "upload" ? 10 : 180,
    )
  )
    return reply({ error: "Too many requests. Please wait." }, 429);
  try {
    const client = await supabase();
    const { data } = await client.auth.getSession();
    if (!data.session)
      return reply({ error: "Sign in again to continue." }, 401);
    const headers: Record<string, string> = {
      Authorization: `Bearer ${data.session.access_token}`,
    };
    let body: string | Uint8Array<ArrayBuffer>;
    if (action === "upload") {
      if (Number(request.headers.get("content-length") || 0) > 10485760)
        return reply({ error: "Choose a file of 10 MB or less." }, 413);
      z.uuid().parse(request.headers.get("x-engram-workspace"));
      z.enum(["private", "workspace"]).parse(
        request.headers.get("x-engram-visibility"),
      );
      for (const name of [
        "x-engram-workspace",
        "x-engram-source",
        "x-engram-filename",
        "x-engram-visibility",
        "x-engram-development-data",
      ]) {
        const value = request.headers.get(name);
        if (value) headers[name] = value;
      }
      headers["Content-Type"] = "application/octet-stream";
      body = await readBytes(request, 10485760);
    } else {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify({ body: await readJson(request) });
    }
    const result = await fetch(`${config.api}/api/v1/documents/${action}`, {
      method: "POST",
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(action === "upload" ? 45000 : 20000),
    });
    if (!result.ok)
      return reply(
        {
          error:
            result.status === 429
              ? "A request, queue or storage-capacity limit was reached. Wait for processing or restore storage headroom before retrying."
              : result.status === 413
                ? "Choose a file of 10 MB or less."
                : result.status === 415
                  ? "Choose a valid PDF, DOCX, Markdown or UTF-8 TXT document without macros or embedded files."
                  : result.status === 503
                    ? "Document service unavailable. Check private storage and worker setup; an incomplete upload is not a completed import."
                    : "Request denied or unavailable. Check your session, permissions and document state.",
        },
        result.status,
      );
    if (action === "original")
      return new Response(await result.arrayBuffer(), {
        headers: {
          "Content-Type": "application/octet-stream",
          "Content-Disposition":
            result.headers.get("content-disposition") || "attachment",
          "Cache-Control": "private, no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
    return reply(await result.json());
  } catch {
    return reply(
      {
        error:
          "Could not complete the request. Check the file size, connection and service configuration before retrying.",
      },
      400,
    );
  }
}
