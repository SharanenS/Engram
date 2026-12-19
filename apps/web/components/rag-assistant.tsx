"use client";
import {
  ArrowUp,
  BookOpen,
  Check,
  Copy,
  LoaderCircle,
  ShieldCheck,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import Link from "next/link";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { rag, ragFeedback } from "../lib/rag";
import {
  emptyFilters,
  RetrievalFilterPicker,
  type RetrievalFilters,
} from "./retrieval-filters";
import { Button } from "./ui/button";

type Evidence = {
  version_id: string;
  ordinal: number;
  sha256: string;
  source_id: string;
  name: string;
  number: number;
  text: string;
  location: Record<string, string | number>;
};
type Reply = {
  state: string;
  reason?: string;
  graph_notice?: string;
  retrieval?: string;
  claims: { evidence_id: number; quote: string }[];
  evidence: Evidence[];
};
export function RagAssistant({
  workspaceId,
  workspaceName,
}: {
  workspaceId: string;
  workspaceName: string;
}) {
  const [mode, setMode] = useState<"ask" | "search">("ask");
  const [filters, setFilters] = useState<RetrievalFilters>(emptyFilters);
  const [draft, setDraft] = useState("");
  const [question, setQuestion] = useState("");
  const [useGraph, setUseGraph] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<Reply | null>(null);
  const [error, setError] = useState("");
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [copied, setCopied] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const generation = useRef(0);
  const results = useRef<HTMLElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const key = `engram.graph-draft:${workspaceId}`;
    try {
      const stored = sessionStorage.getItem(key);
      if (!stored) return;
      const value = JSON.parse(stored);
      if (typeof value.question === "string" && value.question.length <= 1200) {
        setDraft(value.question);
        setUseGraph(true);
        if (
          Array.isArray(value.source_ids) &&
          value.source_ids.length <= 20 &&
          value.source_ids.every(
            (id: unknown) =>
              typeof id === "string" && /^[0-9a-f-]{36}$/i.test(id),
          )
        )
          setFilters({ ...emptyFilters, source_ids: value.source_ids });
      }
      sessionStorage.removeItem(key);
    } catch {
      sessionStorage.removeItem(key);
    }
  }, [workspaceId]);
  useEffect(() => {
    if (evidence) dialog.current?.showModal();
    else dialog.current?.close();
  }, [evidence]);
  useEffect(
    () => () => {
      generation.current++;
      controller.current?.abort();
    },
    [],
  );
  // Recheck displayed evidence on focus, without an AI call or an answer cache.
  useEffect(() => {
    if (!reply?.evidence.length) return;
    let active = true;
    async function revalidate() {
      try {
        const current = await rag("evidence", {
          workspace_id: workspaceId,
          references: reply?.evidence.map(
            ({ version_id, ordinal, sha256 }) => ({
              version_id,
              ordinal,
              sha256,
            }),
          ),
        });
        if (active && current.length !== reply?.evidence.length) {
          setReply(null);
          setEvidence(null);
          setError(
            "Source access or content changed. Ask again using current evidence.",
          );
        }
      } catch {
        if (active) {
          setReply(null);
          setEvidence(null);
          setError(
            "Evidence access could not be confirmed. Check your session.",
          );
        }
      }
    }
    window.addEventListener("focus", revalidate);
    return () => {
      active = false;
      window.removeEventListener("focus", revalidate);
    };
  }, [reply, workspaceId]);
  async function openEvidence(item: Evidence) {
    try {
      const current = await rag("evidence", {
        workspace_id: workspaceId,
        references: [
          {
            version_id: item.version_id,
            ordinal: item.ordinal,
            sha256: item.sha256,
          },
        ],
      });
      if (current.length !== 1)
        throw new Error("Evidence no longer accessible.");
      setEvidence(current[0]);
    } catch {
      setReply(null);
      setEvidence(null);
      setError(
        "This evidence is no longer accessible. Ask again using current sources.",
      );
    }
  }
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim() || (mode === "ask" && !consent) || busy) return;
    if (
      filters.created_after &&
      filters.created_before &&
      filters.created_after >= filters.created_before
    ) {
      setError("Choose an upload end date later than the start date.");
      return;
    }
    const current = ++generation.current;
    const submitted = draft;
    const abort = new AbortController();
    controller.current = abort;
    setBusy(true);
    setError("");
    setReply(null);
    setQuestion(draft);
    setDraft("");
    results.current?.scrollTo({ top: 0 });
    setCopied(false);
    try {
      const result = await rag(
        mode,
        {
          workspace_id: workspaceId,
          question: draft.trim(),
          retrieval: useGraph ? "graph" : "hybrid",
          development_data: consent,
          filters,
        },
        abort.signal,
      );
      if (current === generation.current) {
        setReply(result);
        if (
          !["answered", "search_results", "insufficient_evidence"].includes(
            result.state,
          )
        )
          setDraft(submitted);
      }
    } catch (e) {
      if (current === generation.current) {
        setDraft(submitted);
        setError(
          e instanceof Error
            ? e.message
            : "Request failed. Your draft is preserved.",
        );
      }
    } finally {
      if (current === generation.current) setBusy(false);
    }
  }
  return (
    <div className={`assistant rag-assistant${question ? " has-answer" : ""}`}>
      <section
        className="rag-scroll-region"
        ref={results}
        aria-label="Conversation results"
      >
        {!question ? (
          <div className="assistant-welcome">
            <span className="sparkle">
              <Sparkles size={27} />
            </span>
            <p className="eyebrow">INTELLIGENCE THROUGH EXPERIENCE</p>
            <h1>What will you connect today?</h1>
            <p className="muted">
              Ask what your team knows.
              <br />
              Search evidence in <strong>{workspaceName}</strong>.
            </p>
            <div className="suggestion-grid">
              <div>
                <BookOpen size={20} />
                <h2>Start with your knowledge</h2>
                <p>
                  Search parsed documents immediately. Choose Index in Knowledge
                  to enable AI answers.
                </p>
                <Link href="/app/knowledge" className="small-link">
                  Open Knowledge →
                </Link>
              </div>
              <div>
                <ShieldCheck size={20} />
                <h2>Answers you can inspect</h2>
                <p>
                  Answers select cited source passages. It abstains when support
                  is insufficient.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <div className="rag-response">
            <div className="rag-question">
              <span className="eyebrow">YOU ASKED</span>
              <p>{question}</p>
            </div>
            {busy && (
              <p className="page-loading" role="status">
                <LoaderCircle size={18} className="loading-icon" />
                Retrieving and checking evidence…
              </p>
            )}
            {reply?.state === "answered" ? (
              <>
                <p className="eyebrow">FROM YOUR DOCUMENTS</p>
                {reply.claims.map((claim) => (
                  <div
                    className="rag-claim"
                    key={`${claim.evidence_id}-${claim.quote}`}
                  >
                    <blockquote>{claim.quote}</blockquote>
                    <button
                      type="button"
                      className="citation-reference"
                      onClick={() =>
                        void openEvidence(reply.evidence[claim.evidence_id - 1])
                      }
                    >
                      [{claim.evidence_id}]{" "}
                      {reply.evidence[claim.evidence_id - 1]?.name}
                    </button>
                  </div>
                ))}
                <p className="fine">
                  Quoted evidence · AI-selected, not human verified · No
                  multi-turn memory yet
                </p>
                <Button
                  variant="ghost"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(
                        reply.claims
                          .map((c) => `${c.quote} [${c.evidence_id}]`)
                          .join("\n\n"),
                      );
                      setCopied(true);
                    } catch {
                      setError("Copy unavailable. Select the text to copy it.");
                    }
                  }}
                >
                  {copied ? <Check size={15} /> : <Copy size={15} />}
                  {copied ? "Copied" : "Copy answer"}
                </Button>
              </>
            ) : null}
            {reply?.state === "search_results" && (
              <>
                <p className="eyebrow">DOCUMENT MATCHES</p>
                <p className="fine">
                  {reply.reason === "keyword_search"
                    ? "Keyword search · No AI request made"
                    : reply.reason === "needs_indexing"
                      ? "Some matching context needs AI indexing. Showing document matches."
                      : "AI answer unavailable. Authorized document matches are shown below."}
                </p>
                {reply.evidence.map((item) => (
                  <button
                    type="button"
                    className="search-evidence-card"
                    key={`${item.version_id}-${item.ordinal}`}
                    onClick={() => void openEvidence(item)}
                  >
                    <strong>
                      <BookOpen size={16} />
                      {item.name}
                    </strong>
                    <small>
                      Version {item.number} · Chunk {item.ordinal + 1}
                    </small>
                    <span>
                      {item.text.slice(0, 360)}
                      {item.text.length > 360 ? "…" : ""}
                    </span>
                    <small>Open source context →</small>
                  </button>
                ))}
              </>
            )}
            {reply?.graph_notice && (
              <p className="fine" role="status">
                {reply.graph_notice === "graph_enriched"
                  ? "Graph connections checked. Answers cite original evidence; unreviewed facts remain unverified."
                  : reply.graph_notice === "graph_unavailable"
                    ? "Graph unavailable. Authorized Hybrid retrieval was used."
                    : reply.graph_notice === "graph_disabled"
                      ? "Graph retrieval is disabled; Hybrid retrieval was used."
                      : "No supported graph path found; using document evidence."}
              </p>
            )}
            {reply && !["answered", "search_results"].includes(reply.state) && (
              <p className="notice" role="status">
                {ragFeedback[reply.state] ||
                  "The answer is unavailable. No unverified claims are shown."}
              </p>
            )}
            {error && (
              <p className="notice error" role="alert">
                {error}
              </p>
            )}
          </div>
        )}
        {!question && error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
      </section>
      <form className="composer rag-composer" onSubmit={send}>
        <fieldset className="retrieval-mode" aria-label="Answer or search">
          <button
            type="button"
            disabled={busy}
            aria-pressed={mode === "ask"}
            onClick={() => setMode("ask")}
          >
            Ask assistant
          </button>
          <button
            type="button"
            disabled={busy}
            aria-pressed={mode === "search"}
            onClick={() => setMode("search")}
          >
            Search documents
          </button>
        </fieldset>
        {mode === "ask" && (
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={useGraph}
              disabled={busy}
              onChange={(event) => setUseGraph(event.target.checked)}
            />{" "}
            Include evidence-backed graph connections
          </label>
        )}
        <RetrievalFilterPicker
          workspaceId={workspaceId}
          value={filters}
          onChange={setFilters}
          disabled={busy}
        />
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={1200}
          placeholder="Ask your workspace…"
          aria-label="Ask your workspace"
          rows={2}
          disabled={busy}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
        />
        {mode === "ask" && (
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              disabled={busy}
            />
            My question contains only public, licensed or synthetic development
            data. I approve sending it and accessible evidence to Gemini's free
            service.
          </label>
        )}
        <div>
          <span>
            {mode === "ask"
              ? "Authorized documents · Hybrid search"
              : "Keyword search · No AI requests"}
          </span>
          {busy ? (
            <button
              type="button"
              aria-label="Stop waiting for answer"
              onClick={() => {
                generation.current++;
                controller.current?.abort();
                setBusy(false);
                setDraft(question);
                setError(
                  "Stopped waiting. A provider request already sent may still finish and count toward quota.",
                );
              }}
            >
              <Square size={14} />
            </button>
          ) : (
            <button
              type="submit"
              disabled={(mode === "ask" && !consent) || !draft.trim()}
              aria-label={mode === "ask" ? "Send question" : "Search documents"}
            >
              <ArrowUp size={18} />
            </button>
          )}
        </div>
      </form>
      <p className="fine composer-note">
        Private to this page. Answers are not saved or shared. Source
        permissions apply to every request.
      </p>
      <dialog
        className="evidence-dialog"
        ref={dialog}
        onCancel={() => setEvidence(null)}
        onClose={() => setEvidence(null)}
        aria-labelledby="evidence-title"
      >
        <div className="dialog-heading">
          <p className="eyebrow">SOURCE EVIDENCE</p>
          <button
            className="icon-button"
            type="button"
            onClick={() => setEvidence(null)}
            aria-label="Close evidence"
          >
            <X size={18} />
          </button>
        </div>
        {evidence && (
          <>
            <h2 id="evidence-title">{evidence.name}</h2>
            <p className="fine">
              Version {evidence.number} · Chunk {evidence.ordinal + 1} ·{" "}
              {evidence.location.page
                ? `Page ${evidence.location.page}`
                : evidence.location.heading || "Document"}
            </p>
            <p className="notice">
              Extracted source text · Not human verified. Check context before
              relying on it.
            </p>
            <pre>{evidence.text}</pre>
            <Link href="/app/knowledge" className="small-link">
              Inspect versions and original in Knowledge →
            </Link>
          </>
        )}
      </dialog>
    </div>
  );
}
