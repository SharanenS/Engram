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
  const [draft, setDraft] = useState("");
  const [question, setQuestion] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<Reply | null>(null);
  const [error, setError] = useState("");
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [copied, setCopied] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const generation = useRef(0);
  const dialog = useRef<HTMLDialogElement>(null);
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
  async function send(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim() || !consent || busy) return;
    const current = ++generation.current;
    const abort = new AbortController();
    controller.current = abort;
    setBusy(true);
    setError("");
    setReply(null);
    setQuestion(draft);
    setCopied(false);
    try {
      const result = await rag(
        "ask",
        {
          workspace_id: workspaceId,
          question: draft.trim(),
          development_data: true,
        },
        abort.signal,
      );
      if (current === generation.current) setReply(result);
    } catch (e) {
      if (current === generation.current)
        setError(
          e instanceof Error
            ? e.message
            : "Request failed. Your draft is preserved.",
        );
    } finally {
      if (current === generation.current) setBusy(false);
    }
  }
  return (
    <div className={`assistant rag-assistant${question ? " has-answer" : ""}`}>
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
                Upload a document, then choose Index for AI search in Knowledge.
              </p>
              <Link href="/app/knowledge" className="small-link">
                Open Knowledge →
              </Link>
            </div>
            <div>
              <ShieldCheck size={20} />
              <h2>Answers you can inspect</h2>
              <p>
                This baseline selects cited source passages. It abstains when
                support is insufficient.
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
                    onClick={async () => {
                      const item = reply.evidence[claim.evidence_id - 1];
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
                    }}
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
          ) : (
            reply && (
              <p className="notice" role="status">
                {ragFeedback[reply.state] ||
                  "The answer is unavailable. No unverified claims are shown."}
              </p>
            )
          )}
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
      <form className="composer rag-composer" onSubmit={send}>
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
        <div>
          <span>Authorized documents · Vector search</span>
          {busy ? (
            <button
              type="button"
              aria-label="Stop waiting for answer"
              onClick={() => {
                generation.current++;
                controller.current?.abort();
                setBusy(false);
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
              disabled={!consent || !draft.trim()}
              aria-label="Send question"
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
