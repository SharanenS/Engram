export async function rag(action: string, body: object, signal?: AbortSignal) {
  const response = await fetch(`/api/rag/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request unavailable.");
  return data;
}

export const ragFeedback: Record<string, string> = {
  provider_quota:
    "Gemini reached a quota limit. Work is paused; no paid fallback or immediate retry is used.",
  disabled:
    "AI is disabled. Complete the free-tier setup before indexing or asking questions.",
  quota_paused:
    "AI capacity is paused. Your request will not use a paid fallback. Wait for capacity before trying again.",
  capacity_paused: "Indexing is paused to preserve database headroom.",
  privacy_blocked:
    "Use only approved public, licensed or synthetic data without credentials or confidential information.",
  input_limit:
    "This request exceeds the bounded context limit. Ask a shorter question.",
  provider_unavailable:
    "The AI service is unavailable. No automatic retry was made.",
  invalid_output:
    "The answer could not be validated against its evidence. No unverified answer is shown.",
  evidence_changed:
    "Source access or content changed while answering. Ask again using current evidence.",
  insufficient_evidence:
    "I couldn't find enough supporting evidence in your accessible documents within this scope. Try a more specific question or clear the filters.",
};
