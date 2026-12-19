export async function chat(action: string, body: object) {
  const response = await fetch(`/api/chat/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Conversation unavailable.");
  return data;
}

export function parseChatEvent(
  frame: string,
): { kind: string; data: unknown } | null {
  const lines = frame.split("\n");
  const kind = lines.find((line) => line.startsWith("event: "))?.slice(7);
  const payload = lines
    .filter((line) => line.startsWith("data: "))
    .map((line) => line.slice(6))
    .join("\n");
  if (!kind || !payload) return null;
  return { kind, data: JSON.parse(payload) };
}

export async function chatTurn(
  body: object,
  signal: AbortSignal,
  progress: (stage: string) => void,
  action = "turn",
) {
  const response = await fetch(`/api/chat/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
    cache: "no-store",
  });
  if (!response.ok) {
    const data = await response.json();
    throw new Error(data.error || "Conversation unavailable.");
  }
  if (!response.headers.get("Content-Type")?.includes("text/event-stream"))
    return response.json();
  const reader = response.body?.getReader();
  if (!reader)
    throw new Error(
      "Answer stream unavailable. Check history before retrying.",
    );
  const decoder = new TextDecoder();
  let pending = "";
  let result: unknown;
  let bytes = 0;
  try {
    while (true) {
      const block = await reader.read();
      if (block.done) break;
      bytes += block.value.length;
      if (bytes > 150000) throw new Error("Answer exceeded the display limit.");
      pending += decoder.decode(block.value, { stream: true });
      let end = pending.indexOf("\n\n");
      while (end >= 0) {
        const item = parseChatEvent(pending.slice(0, end));
        pending = pending.slice(end + 2);
        if (
          item?.kind === "progress" &&
          item.data &&
          typeof item.data === "object" &&
          "stage" in item.data
        )
          progress(String(item.data.stage));
        if (item?.kind === "result") result = item.data;
        end = pending.indexOf("\n\n");
      }
    }
  } finally {
    await reader.cancel();
  }
  if (!result)
    throw new Error("Stream interrupted. Check saved history before retrying.");
  return result;
}

export const stages: Record<string, string> = {
  authorize: "Conversation access and follow-up context checked",
  retrieve: "Authorized evidence retrieved",
  evaluate: "Evidence coverage checked",
  refine: "Keyword refinement completed; no extra AI request",
  synthesize: "Answer prepared; validating citations",
  validate: "Validated answer saved privately",
};

export function conversationEndKey(
  turns: { id: string; state: string; result?: { state: string } | null }[],
  currentTurn: string,
  hasQuestion: boolean,
  replyState: string | undefined,
  busy: boolean,
): string {
  const last = turns.at(-1);
  return [
    last?.id,
    last?.state,
    last?.result?.state,
    currentTurn,
    hasQuestion,
    replyState,
    busy,
  ].join(":");
}
