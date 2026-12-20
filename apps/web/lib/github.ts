export function githubAuthorizationURL(value: string): URL {
  const url = new URL(value);
  if (
    url.origin !== "https://github.com" ||
    url.pathname !== "/login/oauth/authorize" ||
    url.username ||
    url.password ||
    url.hash
  )
    throw new Error("Authorization URL rejected.");
  return url;
}

export class WebhookBodyError extends Error {
  status: number;
  constructor(status: number) {
    super("Webhook body rejected");
    this.status = status;
  }
}

export async function readGitHubWebhook(
  request: Request,
  maximum = 524288,
  timeout = 15000,
): Promise<Uint8Array> {
  if (!request.body) throw new WebhookBodyError(400);
  const reader = request.body.getReader();
  let expired = false;
  const timer = setTimeout(() => {
    expired = true;
    void reader.cancel();
  }, timeout);
  try {
    const chunks: Uint8Array[] = [];
    let size = 0;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maximum) throw new WebhookBodyError(413);
      chunks.push(value);
    }
    if (expired) throw new WebhookBodyError(408);
    const raw = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
      raw.set(chunk, offset);
      offset += chunk.length;
    }
    return raw;
  } finally {
    clearTimeout(timer);
    await reader.cancel();
  }
}
