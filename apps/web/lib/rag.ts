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

export function searchResultNotice(reason?: string): string {
  if (reason === "keyword_search")
    return "Document matches · Keyword search, no AI request made.";
  if (reason === "quota_paused")
    return "AI capacity is paused. No AI answer was generated for this turn; document matches are shown instead.";
  if (reason === "needs_indexing")
    return "AI indexing is incomplete for this scope. These are document matches, not an AI answer.";
  if (reason === "provider_quota")
    return "Gemini's quota was reached. Document matches are shown without a validated AI answer.";
  if (reason === "provider_unavailable")
    return "The AI service was unavailable. Document matches are shown without a validated AI answer.";
  if (reason === "disabled")
    return "AI answers are disabled. Showing document matches.";
  return "Document matches, not an AI-generated answer.";
}
