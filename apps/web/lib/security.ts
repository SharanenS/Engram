const buckets = new Map<string, { count: number; until: number }>();

export function allowRequest(key: string, maximum: number, now = Date.now()) {
  for (const [id, bucket] of buckets)
    if (bucket.until <= now) buckets.delete(id);
  const bucket = buckets.get(key) || { count: 0, until: now + 600000 };
  bucket.count += 1;
  buckets.set(key, bucket);
  return bucket.count <= maximum;
}

export function safeNext(value: string | null) {
  return value === "/reset-password" ? value : "/app";
}

export function sameOrigin(request: Request, origin: string) {
  return (
    request.headers.get("origin") === origin &&
    request.headers.get("sec-fetch-site") !== "cross-site"
  );
}

export async function readBytes(request: Request, maximum = 8192) {
  const reader = request.body?.getReader();
  if (!reader) throw new Error("Missing body");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      size += part.value.byteLength;
      if (size > maximum) throw new Error("Request too large");
      chunks.push(part.value);
    }
  } finally {
    await reader.cancel();
  }
  const joined = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    joined.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return joined;
}

export async function readJson(request: Request) {
  return JSON.parse(new TextDecoder().decode(await readBytes(request)));
}
