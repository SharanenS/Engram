import { NextResponse } from "next/server";
import { allowRequest, readJson, sameOrigin } from "../../../../lib/security";
import { configuration, supabase } from "../../../../lib/supabase";

export async function POST(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  const reply = (data: object, status = 200) =>
    NextResponse.json(data, {
      status,
      headers: { "Cache-Control": "private, no-store" },
    });
  const config = configuration();
  if (!config || !sameOrigin(request, config.origin))
    return reply({ error: "Request origin rejected." }, 403);
  const { action } = await context.params;
  if (
    ![
      "policy",
      "sources",
      "records",
      "jobs",
      "list",
      "detail",
      "read",
      "extract",
      "analyze",
      "retry",
      "review",
      "record_review",
    ].includes(action)
  )
    return reply({ error: "Unknown action." }, 404);
  if (!allowRequest("prevention-read", 120))
    return reply({ error: "Too many requests. Please wait." }, 429);
  try {
    const { data } = await (await supabase()).auth.getSession();
    if (!data.session)
      return reply({ error: "Sign in again to continue." }, 401);
    const body = await readJson(request);
    const write =
      ["extract", "analyze", "retry", "review", "record_review"].includes(
        action,
      ) ||
      (action === "policy" && body && Object.hasOwn(body, "enabled"));
    if (write && !allowRequest("prevention-write", 12))
      return reply({ error: "Too many changes. Please wait." }, 429);
    const result = await fetch(`${config.api}/api/v1/prevention/${action}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (!result.ok)
      return reply(
        {
          error:
            result.status === 401 || result.status === 403
              ? "Session or source access changed. Sign in and check your workspace."
              : result.status === 400 || result.status === 409
                ? "Check the PR revision, historical cutoff, consent and retry limits."
                : result.status === 429
                  ? "Request limit reached. Please wait."
                  : result.status === 422
                    ? "Check the source, review decision and reason, then try again."
                    : "The request could not finish. Check the API and Phase 10 prevention setup.",
        },
        result.status,
      );
    return reply(await result.json());
  } catch {
    return reply(
      {
        error:
          "Could not connect. Your draft is preserved; check the API before retrying.",
      },
      503,
    );
  }
}
