"use client";
import {
  ArrowUp,
  BookOpen,
  Check,
  ChevronDown,
  Copy,
  Download,
  Info,
  LoaderCircle,
  LockKeyhole,
  Paperclip,
  SlidersHorizontal,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import Link from "next/link";
import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { chat, chatTurn, conversationEndKey, stages } from "../lib/chat";
import { rag, ragFeedback, searchResultNotice } from "../lib/rag";
import { sourcePreview, sourceVersionLink } from "../lib/source-preview";
import { ConversationHistory, type SavedTurn } from "./conversation-assistant";
import {
  emptyFilters,
  RetrievalFilterPicker,
  type RetrievalFilters,
} from "./retrieval-filters";
import { SourcePassageView } from "./source-passage";
import { Button } from "./ui/button";

export type Evidence = {
  version_id: string;
  ordinal: number;
  sha256: string;
  source_id: string;
  name: string;
  number: number;
  text: string;
  location: Record<string, string | number>;
};
export type Reply = {
  state: string;
  reason?: string;
  graph_notice?: string;
  retrieval?: string;
  workflow?: { subquestions: number; unsupported_subquestions: number };
  claims: { evidence_id: number; quote: string }[];
  evidence: Evidence[];
};
export function RagAssistant({
  workspaceId,
  workspaceName,
  conversationId,
  savedTurns = [],
  onBusy,
  onSaved,
  onAttach,
  blocked = false,
  historyActions,
  onInvalidate,
  onEnsureConversation,
}: {
  workspaceId: string;
  workspaceName: string;
  conversationId?: string;
  savedTurns?: SavedTurn[];
  onBusy?: (busy: boolean) => void;
  onSaved?: () => void;
  onAttach?: (sourceIds: string[]) => Promise<void>;
  blocked?: boolean;
  historyActions?: (turn: SavedTurn) => ReactNode;
  onInvalidate?: () => void;
  onEnsureConversation?: () => Promise<string>;
}) {
  const contextDialog = useRef<HTMLDialogElement>(null);
  const [contextVisited, setContextVisited] = useState(false);
  const activeConversation = useRef(conversationId);
  const savedCallback = useRef(onSaved);
  useEffect(() => {
    savedCallback.current = onSaved;
  }, [onSaved]);
  const [complex, setComplex] = useState(false);
  const [progress, setProgress] = useState("");
  const [currentTurn, setCurrentTurn] = useState("");
  const [mode, setMode] = useState<"ask" | "search">("ask");
  const [filters, setFilters] = useState<RetrievalFilters>(emptyFilters);
  const [draft, setDraft] = useState("");
  const [question, setQuestion] = useState("");
  const [useGraph, setUseGraph] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<Reply | null>(null);
  const [error, setError] = useState("");
  const [draftNotice, setDraftNotice] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [sourceDownloading, setSourceDownloading] = useState(false);
  const [sourceError, setSourceError] = useState("");
  const [copied, setCopied] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const generation = useRef(0);
  const results = useRef<HTMLElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const endKey = conversationEndKey(
    savedTurns,
    currentTurn,
    Boolean(question),
    reply?.state,
    busy,
  );
  const previousEndKey = useRef("");
  useLayoutEffect(() => {
    if (previousEndKey.current === endKey) return;
    previousEndKey.current = endKey;
    const pane = results.current;
    if (pane) pane.scrollTop = pane.scrollHeight;
  }, [endKey]);
  useEffect(() => {
    onBusy?.(busy);
  }, [busy, onBusy]);
  useEffect(() => {
    const riskKey = `engram.risk-draft:${workspaceId}`;
    try {
      const stored = sessionStorage.getItem(riskKey);
      if (stored) {
        sessionStorage.removeItem(riskKey);
        const value = JSON.parse(stored);
        if (
          typeof value.question === "string" &&
          value.question.length <= 1200
        ) {
          setDraft(value.question);
          if (
            Array.isArray(value.source_ids) &&
            value.source_ids.length <= 20 &&
            value.source_ids.every(
              (id: unknown) =>
                typeof id === "string" && /^[0-9a-f-]{36}$/i.test(id),
            )
          )
            setFilters({ ...emptyFilters, source_ids: value.source_ids });
          return;
        }
      }
    } catch {
      sessionStorage.removeItem(riskKey);
    }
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
    if (
      !busy &&
      currentTurn &&
      savedTurns.some((turn) => turn.id === currentTurn)
    ) {
      if (
        reply &&
        !["answered", "search_results", "insufficient_evidence"].includes(
          reply.state,
        )
      )
        setError(
          ragFeedback[reply.state] ||
            "The workflow stopped. Review saved run status before retrying.",
        );
      setQuestion("");
      setReply(null);
      setCurrentTurn("");
    }
  }, [busy, currentTurn, savedTurns, reply]);
  useEffect(() => {
    if (!conversationId || !evidence) return;
    const same = (row: Evidence) =>
      row.version_id === evidence.version_id &&
      row.ordinal === evidence.ordinal &&
      row.sha256 === evidence.sha256;
    if (
      !savedTurns.some((turn) => turn.result?.evidence.some(same)) &&
      !reply?.evidence.some(same)
    ) {
      setEvidence(null);
      setError(
        "The source evidence is no longer available in current history.",
      );
    }
  }, [savedTurns, evidence, conversationId, reply]);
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
  async function downloadSource() {
    if (!evidence || sourceDownloading) return;

    setSourceDownloading(true);
    setSourceError("");
    try {
      const response = await fetch("/api/documents/original", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workspace_id: workspaceId,
          source_id: evidence.source_id,
          version_id: evidence.version_id,
        }),
        cache: "no-store",
      });
      if (!response.ok) throw new Error("Source unavailable");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = evidence.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setSourceError(
        "Source download unavailable. Check current access and try again.",
      );
    } finally {
      setSourceDownloading(false);
    }
  }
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
      setSourceError("");
      setEvidence(current[0]);
    } catch {
      onInvalidate?.();
      setReply(null);
      setEvidence(null);
      setError(
        "This evidence is no longer accessible. Ask again using current sources.",
      );
    }
  }
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim() || (mode === "ask" && !consent) || busy || blocked)
      return;
    if (
      filters.created_after &&
      filters.created_before &&
      filters.created_after >= filters.created_before
    ) {
      setError("Choose an upload end date later than the start date.");
      return;
    }
    if (
      mode === "ask" &&
      complex &&
      (draft.split(/[;\n]+|\?\s+/).filter((part) => part.trim()).length < 3 ||
        draft.split(/[;\n]+|\?\s+/).filter((part) => part.trim()).length > 5)
    ) {
      setError(
        "For complex retrieval, enter 3–5 subquestions separated by semicolons. Otherwise turn this option off.",
      );
      return;
    }
    const turnId = crypto.randomUUID();
    setCurrentTurn(turnId);
    setProgress("Checking conversation access…");
    const current = ++generation.current;
    const submitted = draft;
    const abort = new AbortController();
    controller.current = abort;
    setBusy(true);
    setError("");
    setReply(null);
    setQuestion(draft);
    setDraft("");
    setDraftNotice("");
    setCopied(false);
    try {
      const cid = conversationId || (await onEnsureConversation?.());
      if (current !== generation.current) return;
      activeConversation.current = cid;
      const payload = {
        workspace_id: workspaceId,
        conversation_id: cid,
        turn_id: turnId,
        question: submitted.trim(),
        retrieval: useGraph ? "graph" : "hybrid",
        development_data: consent,
        filters,
        mode,
        complex: mode === "ask" && complex,
      };
      const result = cid
        ? ((await chatTurn(payload, abort.signal, (stage) => {
            if (current === generation.current)
              setProgress(stages[stage] || "Workflow progressing…");
          })) as Reply)
        : await rag(
            mode,
            {
              workspace_id: workspaceId,
              question: submitted.trim(),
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
      if (current === generation.current) {
        setBusy(false);
        savedCallback.current?.();
      }
    }
  }
  return (
    <div
      className={`assistant rag-assistant${question || savedTurns.length ? " has-answer" : ""}`}
    >
      <section
        className="rag-scroll-region"
        ref={results}
        aria-label="Conversation results"
      >
        <ConversationHistory
          turns={savedTurns}
          currentTurn={currentTurn}
          workspaceId={workspaceId}
          conversationId={conversationId || ""}
          onEvidence={(item) => void openEvidence(item)}
          onFeedback={() => onSaved?.()}
          actions={historyActions}
          onInvalidate={onInvalidate}
          onRegenerate={(question) => {
            setDraft(question);
            setMode("ask");
            setError("");
            setDraftNotice(
              "Draft ready. Review it, then send to regenerate with current evidence.",
            );
            input.current?.focus();
          }}
        />
        {!question && !savedTurns.length ? (
          <div className="assistant-welcome chat-welcome">
            <span className="chat-welcome-mark">
              <Sparkles size={25} strokeWidth={1.5} />
            </span>
            <h1>What would you like to know?</h1>
            <p>
              Connect the dots in <strong>{workspaceName}</strong>.
            </p>
            <div className="chat-starters">
              {[
                "Summarize a decision",
                "Trace a dependency",
                "Find a past incident",
              ].map((idea) => (
                <button
                  type="button"
                  key={idea}
                  disabled={busy}
                  onClick={() => setDraft(idea)}
                >
                  {idea}
                </button>
              ))}
            </div>
          </div>
        ) : question ? (
          <div className="rag-response">
            <div className="rag-question">
              <span className="eyebrow">YOU ASKED</span>
              <p>{question}</p>
            </div>
            {busy && (
              <p className="page-loading" role="status">
                <LoaderCircle size={18} className="loading-icon" />
                {conversationId
                  ? progress
                  : "Retrieving and checking evidence…"}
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
                  Quoted evidence · AI-selected, not human verified · Private
                  conversation context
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
                <p className="fine">{searchResultNotice(reply.reason)}</p>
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
                    <span>{sourcePreview(item.text, item.location)}</span>
                    <small>Preview · Open matched passage</small>
                  </button>
                ))}
              </>
            )}
            {Boolean(reply?.workflow?.unsupported_subquestions) &&
              reply?.state === "answered" && (
                <p className="notice">
                  Some subquestions lacked evidence. Only supported source
                  quotes are shown.
                </p>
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
        ) : null}
        {!question && error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
      </section>
      {draftNotice && (
        <p className="chat-draft-status" role="status">
          {draftNotice}
        </p>
      )}
      <form className="assistant-composer" onSubmit={send} aria-busy={busy}>
        <textarea
          ref={input}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          maxLength={1200}
          placeholder={
            mode === "ask"
              ? "Ask anything about your workspace…"
              : "Search your documents…"
          }
          aria-label="Ask your workspace"
          rows={2}
          disabled={busy || blocked}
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
        <div className="assistant-composer-toolbar">
          <div className="composer-tools">
            <button
              type="button"
              className="composer-tool composer-attachment"
              disabled={busy}
              aria-label="Add documents and filters"
              title="Documents and filters"
              onClick={() => {
                setContextVisited(true);
                contextDialog.current?.showModal();
              }}
            >
              <Paperclip size={18} />
              {filters.source_ids.length > 0 && (
                <span className="composer-count">
                  {filters.source_ids.length}
                </span>
              )}
            </button>
            <label className="composer-mode">
              <span className="sr-only">Answer or search</span>
              <select
                value={mode}
                disabled={busy}
                onChange={(e) => setMode(e.target.value as "ask" | "search")}
              >
                <option value="ask">Ask assistant</option>
                <option value="search">Search documents</option>
              </select>
              <ChevronDown size={13} />
            </label>
            <details
              className="composer-options"
              onKeyDown={(e) => {
                if (e.key === "Escape") e.currentTarget.open = false;
              }}
            >
              <summary className="composer-tool" aria-label="Retrieval options">
                <SlidersHorizontal size={16} />
                <span>Options</span>
                {(useGraph || complex) && (
                  <span className="composer-option-dot" />
                )}
              </summary>
              <div className="composer-options-panel">
                <h3>Retrieval options</h3>
                <label>
                  <input
                    type="checkbox"
                    checked={useGraph}
                    disabled={busy || mode !== "ask"}
                    onChange={(e) => setUseGraph(e.target.checked)}
                  />
                  <span>
                    Graph connections
                    <small>Include evidence-backed relationships.</small>
                  </span>
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={complex}
                    disabled={busy || mode !== "ask"}
                    onChange={(e) => setComplex(e.target.checked)}
                  />
                  <span>
                    Multi-part question
                    <small>
                      Use 3–5 subquestions separated by semicolons. Up to five
                      query embeddings and one answer call.
                    </small>
                  </span>
                </label>
                {mode === "search" && (
                  <p className="fine">
                    Document search uses keywords without AI.
                  </p>
                )}
              </div>
            </details>
          </div>
          {busy ? (
            <button
              type="button"
              className="composer-send"
              aria-label="Stop waiting for answer"
              onClick={() => {
                generation.current++;
                controller.current?.abort();
                setBusy(false);
                const cid = activeConversation.current;
                if (cid && currentTurn)
                  void chat("cancel", {
                    workspace_id: workspaceId,
                    conversation_id: cid,
                    turn_id: currentTurn,
                  })
                    .catch(() => {})
                    .finally(() => savedCallback.current?.());
                setDraft(question);
                setError(
                  "Stopped waiting. A request already sent may still finish and count toward quota.",
                );
              }}
            >
              <Square size={15} fill="currentColor" />
            </button>
          ) : (
            <button
              type="submit"
              className="composer-send"
              disabled={
                blocked || (mode === "ask" && !consent) || !draft.trim()
              }
              aria-label={mode === "ask" ? "Send question" : "Search documents"}
            >
              <ArrowUp size={19} />
            </button>
          )}
        </div>
        <div className="composer-consent-row">
          {mode === "ask" ? (
            <>
              <label className="composer-consent">
                <input
                  type="checkbox"
                  checked={consent}
                  disabled={busy}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                <span>Allow Gemini for public / synthetic data</span>
              </label>
              <details className="composer-privacy">
                <summary aria-label="AI privacy and consent details">
                  <Info size={14} />
                </summary>
                <div className="composer-privacy-panel">
                  My question and recent conversation context contain only
                  public, licensed or synthetic development data. Checking this
                  box approves sending them and accessible evidence to Gemini's
                  free service. No private or confidential data.
                </div>
              </details>
            </>
          ) : (
            <span>Keyword search · No AI requests</span>
          )}
        </div>
      </form>
      <p className="fine composer-note">
        <LockKeyhole size={11} /> Private to you · Answers stay grounded in your
        sources
      </p>
      <dialog
        className="chat-context-dialog"
        ref={contextDialog}
        aria-labelledby="chat-context-heading"
      >
        <div className="chat-context-heading">
          <div>
            <p className="eyebrow">ADD CONTEXT</p>
            <h2 id="chat-context-heading">Documents & filters</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            aria-label="Close document context"
            onClick={() => contextDialog.current?.close()}
          >
            <X size={20} />
          </button>
        </div>
        <p className="muted">
          Choose the documents to search.{" "}
          <Link href="/app/knowledge">Upload in Knowledge →</Link>
        </p>
        {contextVisited && (
          <RetrievalFilterPicker
            workspaceId={workspaceId}
            value={filters}
            onChange={setFilters}
            disabled={busy}
            embedded
          />
        )}
        <div className="chat-context-footer">
          {onAttach && (
            <Button
              type="button"
              variant="secondary"
              disabled={busy || !filters.source_ids.length}
              onClick={async () => {
                try {
                  await onAttach(filters.source_ids);
                  setError("");
                  contextDialog.current?.close();
                } catch {
                  setError(
                    "Only your own private documents can be attached. Upload privately in Knowledge, then select them here.",
                  );
                  contextDialog.current?.close();
                }
              }}
            >
              Attach selected privately
            </Button>
          )}
          <Button type="button" onClick={() => contextDialog.current?.close()}>
            Done
          </Button>
        </div>
      </dialog>
      <dialog
        className="evidence-dialog"
        ref={dialog}
        onCancel={() => setEvidence(null)}
        onClose={() => setEvidence(null)}
        aria-labelledby="evidence-title"
      >
        {evidence && (
          <>
            <header className="evidence-preview-header">
              <div className="evidence-preview-title">
                <BookOpen size={20} aria-hidden="true" />
                <div>
                  <h2 id="evidence-title" title={evidence.name}>
                    {evidence.location.path || evidence.name}
                  </h2>
                  <p>
                    {evidence.location.repository
                      ? `${evidence.location.repository} · `
                      : ""}
                    Version {evidence.number} · Passage {evidence.ordinal + 1}
                  </p>
                </div>
              </div>
              <div className="evidence-preview-controls">
                <button
                  type="button"
                  className="icon-button"
                  disabled={sourceDownloading}
                  onClick={() => void downloadSource()}
                  aria-label={
                    sourceDownloading
                      ? "Downloading full source"
                      : "Download full source"
                  }
                  title="Download full source"
                >
                  {sourceDownloading ? (
                    <LoaderCircle size={19} className="spin" />
                  ) : (
                    <Download size={19} />
                  )}
                </button>
                <button
                  className="icon-button"
                  type="button"
                  onClick={() => setEvidence(null)}
                  aria-label="Close document preview"
                  title="Close preview"
                >
                  <X size={20} />
                </button>
              </div>
            </header>
            {sourceError && (
              <p className="notice error evidence-preview-error" role="alert">
                {sourceError}
              </p>
            )}
            <section
              className="evidence-preview-body"
              aria-label="Source passage"
              // biome-ignore lint/a11y/noNoninteractiveTabindex: Scrollable source text needs keyboard scrolling.
              tabIndex={0}
            >
              <SourcePassageView
                text={evidence.text}
                location={evidence.location}
              />
            </section>
            <footer className="evidence-preview-footer">
              <span>Source passage · Not human verified</span>
              <Link
                href={sourceVersionLink(
                  evidence.source_id,
                  evidence.version_id,
                )}
                className="small-link"
              >
                View full source →
              </Link>
            </footer>
          </>
        )}
      </dialog>
    </div>
  );
}
