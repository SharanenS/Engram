import { readGitHubWebhook, WebhookBodyError } from "../../../../lib/github";
import { allowRequest } from "../../../../lib/security";
import { configuration } from "../../../../lib/supabase";
export async function POST(request: Request) {
  const config = configuration();
  if (!config) return new Response("Receiver unavailable", { status: 503 });
  if (!allowRequest("github-webhook", 120))
    return new Response("Receiver busy", { status: 429 });
  try {
    const raw = await readGitHubWebhook(request);
    const response = await fetch(`${config.api}/api/v1/github/webhook`, {
      method: "POST",
      body: new Uint8Array(raw).buffer,
      headers: {
        "Content-Type": "application/json",
        "x-hub-signature-256": request.headers.get("x-hub-signature-256") || "",
        "x-github-event": request.headers.get("x-github-event") || "",
        "x-github-delivery": request.headers.get("x-github-delivery") || "",
      },
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(12000)]),
      cache: "no-store",
    });
    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    return new Response("Receiver unavailable", {
      status: error instanceof WebhookBodyError ? error.status : 503,
    });
  }
}
