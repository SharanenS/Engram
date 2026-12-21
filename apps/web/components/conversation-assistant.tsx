"use client";
import {
  Check,
  History,
  LockKeyhole,
  MessageSquare,
  MoreHorizontal,
  Search,
  SquarePen,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { chat, chatTurn, stages } from "../lib/chat";
import { rag, ragFeedback, searchResultNotice } from "../lib/rag";
import { sourcePreview } from "../lib/source-preview";
import { type Evidence, RagAssistant, type Reply } from "./rag-assistant";
import { Button } from "./ui/button";

export type SavedTurn = {
  id: string;
  question: string;
  state: string;
  stage: string;
  result: Reply | null;
  rating: -1 | 1 | null;
};
type Conversation = { id: string; title: string; updated_at: string };

export function ConversationAssistant({
  workspaceId,
  workspaceName,
}: {
  workspaceId: string;
  workspaceName: string;
}) {
  const historyDialog = useRef<HTMLDialogElement>(null);
  const manageMenu = useRef<HTMLDetailsElement>(null);
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const [managing, setManaging] = useState(false);
  const [viewKey, setViewKey] = useState("initial");
  const [items, setItems] = useState<Conversation[]>([]);
  const [selected, setSelected] = useState("");
  const [search, setSearch] = useState("");
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const historyRequest = useRef(0);
  const [title, setTitle] = useState("");
  const [turns, setTurns] = useState<SavedTurn[]>([]);
  const [attachments, setAttachments] = useState<string[]>([]);
  const [changed, setChanged] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [historyReady, setHistoryReady] = useState(false);
  const [resuming, setResuming] = useState("");
  const [resumeProgress, setResumeProgress] = useState("");
  const ticket = useRef(0);
  const loaded = useRef(1);
  const scope = { workspace_id: workspaceId, conversation_id: selected };
  const reload = useCallback(async () => {
    if (!selected) return;
    const current = ++ticket.current;
    let before: string | undefined;
    let all: SavedTurn[] = [];
    let latest:
      | {
          title: string;
          attachment_ids: string[];
          attachments_changed: boolean;
        }
      | undefined;
    try {
      for (let page = 0; page < loaded.current; page++) {
        const data = await chat("history", {
          workspace_id: workspaceId,
          conversation_id: selected,
          before,
        });
        if (current !== ticket.current) return;
        latest = data;
        all = [...data.turns, ...all];
        if (data.turns.length < 12) break;
        before = data.turns[0].id;
      }
      if (current !== ticket.current || !latest) return;
      setTurns(all);
      setTitle(latest.title);
      setAttachments(latest.attachment_ids);
      setChanged(latest.attachments_changed);
      setHistoryReady(true);
    } catch (e) {
      if (current !== ticket.current) return;
      setTurns([]);
      setHistoryReady(false);
      setError(
        e instanceof Error
          ? e.message
          : "History access could not be confirmed.",
      );
    }
  }, [workspaceId, selected]);
  const reloadLatest = useRef(reload);
  useEffect(() => {
    reloadLatest.current = reload;
  }, [reload]);
  const refreshList = useCallback(
    async (term = "") => {
      const current = ++historyRequest.current;
      setHistoryBusy(true);
      setHistoryError("");
      try {
        const data: Conversation[] = await chat("list", {
          workspace_id: workspaceId,
          search: term,
        });
        if (current === historyRequest.current) setItems(data);
        return data;
      } catch (error) {
        if (current === historyRequest.current) {
          setItems([]);
          setHistoryError(
            "Your conversations could not be loaded. Check your connection and try again.",
          );
        }
        throw error;
      } finally {
        if (current === historyRequest.current) setHistoryBusy(false);
      }
    },
    [workspaceId],
  );
  useEffect(() => {
    void refreshList().catch(() => undefined);
    return () => {
      historyRequest.current++;
      ticket.current++;
    };
  }, [refreshList]);
  useEffect(() => {
    loaded.current = 1;
    setTurns([]);
    setHistoryReady(false);
    setChanged(false);
    void reload();
    const focus = () => {
      void reload();
    };
    window.addEventListener("focus", focus);
    const timer = setInterval(() => {
      if (!document.hidden) void reload();
    }, 60000);
    return () => {
      ticket.current++;
      window.removeEventListener("focus", focus);
      clearInterval(timer);
    };
  }, [reload]);
  function newChat() {
    ticket.current++;
    setSelected("");
    setTurns([]);
    setAttachments([]);
    setChanged(false);
    setTitle("");
    setError("");
    resetView();
    historyDialog.current?.close();
  }
  function resetView() {
    setViewKey(crypto.randomUUID());
  }
  function selectChat(id: string) {
    if (busy) return;
    setSelected(id);
    resetView();
    setError("");
    historyDialog.current?.close();
  }
  async function ensureConversation(): Promise<string> {
    if (selected) return selected;
    const item = await chat("create", { workspace_id: workspaceId });
    if (!item.id)
      throw new Error(
        "Conversation capacity reached. Delete unneeded history or check database headroom.",
      );
    setSelected(item.id);
    await refreshList();
    return item.id;
  }
  async function mutate(action: "rename" | "delete") {
    if (managing) return;
    setManaging(true);
    setError("");
    try {
      await chat(action, { ...scope, title });
      if (manageMenu.current) manageMenu.current.open = false;
      deleteDialog.current?.close();
      const list = await refreshList();
      if (action === "delete") {
        if (list[0]) selectChat(list[0].id);
        else newChat();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Conversation change failed.");
    } finally {
      setManaging(false);
    }
  }
  async function resume(turn: SavedTurn) {
    setBusy(true);
    setError("");
    setResuming(turn.id);
    try {
      const result = (await chatTurn(
        { ...scope, turn_id: turn.id },
        new AbortController().signal,
        (stage) => setResumeProgress(stages[stage] || "Workflow progressing"),
        "resume",
      )) as Reply;
      if (result.state === "resume_blocked" || result.state === "busy")
        setError(
          "This run cannot safely resume. Uncertain model calls are never repeated; start a new turn explicitly if needed.",
        );
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Resume unavailable.");
    } finally {
      setBusy(false);
      setResuming("");
      setResumeProgress("");
    }
  }
  return (
    <div className="conversation-shell">
      <header className="chat-header">
        <div className="chat-header-title">
          <span>
            {selected
              ? items.find((item) => item.id === selected)?.title ||
                title ||
                "Conversation"
              : "New chat"}
          </span>
          <small>
            <LockKeyhole size={11} /> Only you
          </small>
        </div>
        <div className="chat-header-actions">
          <button
            type="button"
            className="chat-header-button"
            disabled={busy}
            onClick={() => {
              historyDialog.current?.showModal();
              void refreshList(search).catch(() => undefined);
            }}
          >
            <History size={17} />
            <span>Chats</span>
          </button>
          <button
            type="button"
            className="chat-header-button"
            disabled={busy}
            onClick={newChat}
          >
            <SquarePen size={17} />
            <span>New chat</span>
          </button>
          {selected && (
            <details
              ref={manageMenu}
              className="chat-manage"
              onKeyDown={(event) => {
                if (event.key === "Escape") event.currentTarget.open = false;
              }}
            >
              <summary aria-label="Conversation options">
                <MoreHorizontal size={19} />
              </summary>
              <div className="chat-manage-panel">
                <label>
                  Conversation name
                  <input
                    aria-label="Conversation title"
                    maxLength={80}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </label>
                <Button
                  type="button"
                  disabled={busy || managing || !title.trim()}
                  onClick={() => void mutate("rename")}
                >
                  Rename
                </Button>
                <Button
                  type="button"
                  variant="destructive"
                  disabled={busy}
                  onClick={() => deleteDialog.current?.showModal()}
                >
                  Delete conversation
                </Button>
              </div>
            </details>
          )}
        </div>
      </header>
      <dialog
        ref={deleteDialog}
        className="chat-delete-dialog"
        aria-labelledby="chat-delete-title"
        aria-describedby="chat-delete-description"
        onCancel={(event) => {
          if (managing) event.preventDefault();
        }}
      >
        <span className="chat-delete-icon">
          <Trash2 size={22} />
        </span>
        <h2 id="chat-delete-title">Delete this conversation?</h2>
        <p id="chat-delete-description">
          This removes the private messages, feedback and saved checkpoints in{" "}
          <strong>{title || "this chat"}</strong>. Your knowledge documents stay
          in place.
        </p>
        <div className="chat-delete-actions">
          <Button
            type="button"
            variant="secondary"
            disabled={managing}
            onClick={() => deleteDialog.current?.close()}
          >
            Keep conversation
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={managing}
            onClick={() => void mutate("delete")}
          >
            {managing ? "Deleting…" : "Delete conversation"}
          </Button>
        </div>
      </dialog>
      <dialog
        className="chat-history-drawer chat-history-card"
        ref={historyDialog}
        aria-labelledby="chat-history-heading"
      >
        <header className="chat-history-heading">
          <span className="chat-history-symbol">
            <History size={23} />
          </span>
          <div>
            <p className="eyebrow">PRIVATE TO YOU</p>
            <h2 id="chat-history-heading">Your conversations</h2>
            <p className="chat-history-subtitle">Pick up where you left off.</p>
          </div>
          <Button
            variant="secondary"
            className="chat-history-new"
            disabled={busy}
            onClick={newChat}
          >
            <SquarePen size={15} />
            New chat
          </Button>
          <button
            type="button"
            className="icon-button"
            aria-label="Close conversation history"
            onClick={() => historyDialog.current?.close()}
          >
            <X size={19} />
          </button>
        </header>
        <form
          className="chat-history-search"
          onSubmit={(event) => {
            event.preventDefault();
            void refreshList(search).catch(() => undefined);
          }}
        >
          <Search size={16} />
          <input
            aria-label="Search conversation titles"
            placeholder="Search chats"
            maxLength={80}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <button
            type="submit"
            disabled={historyBusy}
            aria-label="Find conversations"
          >
            Find
          </button>
        </form>
        <div className="chat-history-list-heading">
          <p className="fine chat-history-label">RECENT CONVERSATIONS</p>
          <span>
            {items.length}{" "}
            {items.length === 1 ? "conversation" : "conversations"}
          </span>
        </div>
        {historyError && (
          <div className="chat-history-error" role="alert">
            <p>{historyError}</p>
            <Button
              variant="secondary"
              onClick={() => void refreshList(search).catch(() => undefined)}
            >
              Try again
            </Button>
          </div>
        )}
        <div className="chat-history-list">
          {historyBusy ? (
            <p className="chat-history-loading" role="status">
              Loading your conversations…
            </p>
          ) : historyError ? null : items.length ? (
            items.map((item) => (
              <button
                type="button"
                key={item.id}
                disabled={busy}
                aria-current={selected === item.id ? "true" : undefined}
                onClick={() => selectChat(item.id)}
              >
                <span className="chat-row-icon">
                  <MessageSquare size={17} />
                </span>
                <span className="chat-row-copy">
                  <strong>{item.title}</strong>
                  <small>
                    {selected === item.id
                      ? "Current conversation"
                      : "Open conversation"}
                  </small>
                </span>
                <span className="chat-row-meta">
                  {item.updated_at && (
                    <time dateTime={item.updated_at}>
                      {new Date(item.updated_at).toLocaleDateString(undefined, {
                        day: "numeric",
                        month: "short",
                      })}
                    </time>
                  )}
                  {selected === item.id && <Check size={14} />}
                </span>
              </button>
            ))
          ) : (
            <p className="muted">
              {search
                ? "No matching chats."
                : "Your conversations will appear here after you send a message."}
            </p>
          )}
        </div>
        <footer className="chat-history-footer">
          <LockKeyhole size={12} />
          <span>Visible only to you in this workspace</span>
          <span>Newest activity first</span>
        </footer>
      </dialog>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {changed && (
        <p className="notice" role="status">
          An attached source is unavailable. Clear or update private attachments
          before sending.
        </p>
      )}
      {selected && (changed || attachments.length > 0) && (
        <div className="conversation-attachments">
          <span>
            {attachments.length} private document
            {attachments.length === 1 ? "" : "s"} attached
          </span>
          <Button
            variant="ghost"
            disabled={busy}
            onClick={async () => {
              await chat("attach", { ...scope, source_ids: [] });
              await reload();
            }}
          >
            Clear
          </Button>
        </div>
      )}
      <RagAssistant
        key={viewKey}
        workspaceId={workspaceId}
        workspaceName={workspaceName}
        conversationId={selected || undefined}
        onEnsureConversation={ensureConversation}
        savedTurns={turns}
        historyActions={(turn) => (
          <>
            {turn.state === "interrupted" &&
              ["ready", "retrieved"].includes(turn.stage) && (
                <Button
                  variant="ghost"
                  disabled={busy}
                  onClick={() => void resume(turn)}
                >
                  Resume safely
                </Button>
              )}
            {turn.state === "interrupted" &&
              !["ready", "retrieved"].includes(turn.stage) && (
                <p className="fine">
                  Interrupted during a potentially charged request. It will not
                  be replayed automatically.
                </p>
              )}
            {turn.state === "running" && (
              <Button
                variant="ghost"
                disabled={busy}
                onClick={async () => {
                  await chat("cancel", { ...scope, turn_id: turn.id });
                  await reload();
                }}
              >
                Cancel saved run
              </Button>
            )}
            {resuming === turn.id && <p role="status">{resumeProgress}</p>}
          </>
        )}
        onBusy={setBusy}
        onSaved={() => {
          void reload();
          void refreshList();
        }}
        onAttach={async (sourceIds) => {
          const cid = await ensureConversation();
          await chat("attach", {
            workspace_id: workspaceId,
            conversation_id: cid,
            source_ids: sourceIds,
          });
          await reloadLatest.current();
        }}
        onInvalidate={() => {
          setTurns([]);
          void reload();
        }}
        blocked={
          changed || Boolean(resuming) || Boolean(selected && !historyReady)
        }
      />
      {selected && turns.length >= loaded.current * 12 && (
        <Button
          variant="ghost"
          disabled={busy}
          onClick={() => {
            loaded.current++;
            void reload();
          }}
        >
          Load earlier messages
        </Button>
      )}
    </div>
  );
}

export function ConversationHistory({
  turns,
  currentTurn,
  workspaceId,
  conversationId,
  onEvidence,
  onFeedback,
  actions,
  onRegenerate,
  onInvalidate,
}: {
  turns: SavedTurn[];
  currentTurn: string;
  workspaceId: string;
  conversationId: string;
  onEvidence: (item: Evidence) => void;
  onFeedback: () => void;
  actions?: (turn: SavedTurn) => React.ReactNode;
  onRegenerate: (question: string) => void;
  onInvalidate?: () => void;
}) {
  const [notice, setNotice] = useState("");
  const [ratings, setRatings] = useState<Record<string, -1 | 1>>({});
  const [savingFeedback, setSavingFeedback] = useState("");
  return (
    <>
      {turns
        .filter((turn) => turn.id !== currentTurn)
        .map((turn) => (
          <article className="saved-turn" key={turn.id}>
            <div className="rag-question">
              <span className="eyebrow">YOU ASKED</span>
              <p>{turn.question}</p>
            </div>
            {turn.result?.state === "answered" &&
              turn.result.claims.map((claim) => (
                <div
                  className="rag-claim"
                  key={`${claim.evidence_id}-${claim.quote}`}
                >
                  <blockquote>{claim.quote}</blockquote>
                  <button
                    type="button"
                    className="citation-reference"
                    onClick={() =>
                      (() => {
                        const item =
                          turn.result?.evidence[claim.evidence_id - 1];
                        if (item) onEvidence(item);
                      })()
                    }
                  >
                    [{claim.evidence_id}]{" "}
                    {turn.result?.evidence[claim.evidence_id - 1]?.name}
                  </button>
                </div>
              ))}
            {Boolean(turn.result?.workflow?.unsupported_subquestions) &&
              turn.result?.state === "answered" && (
                <p className="notice">
                  Some subquestions lacked evidence; only supported quotes are
                  shown.
                </p>
              )}
            {turn.result?.state === "search_results" && (
              <p className="chat-result-notice" role="status">
                {searchResultNotice(turn.result.reason)}
              </p>
            )}
            {turn.result?.state === "search_results" &&
              turn.result.evidence.map((item) => (
                <button
                  type="button"
                  className="search-evidence-card"
                  key={`${item.version_id}-${item.ordinal}`}
                  onClick={() => onEvidence(item)}
                >
                  <strong>{item.name}</strong>
                  <span>{sourcePreview(item.text, item.location)}</span>
                  <small>Preview · Open matched passage</small>
                </button>
              ))}
            {turn.result &&
              !["answered", "search_results"].includes(turn.result.state) && (
                <p className="notice">
                  {ragFeedback[turn.result.state] ||
                    "No validated answer is available."}
                </p>
              )}
            {turn.result &&
              ["answered", "search_results"].includes(turn.result.state) && (
                <div className="conversation-feedback">
                  <span className="fine">Was this useful?</span>
                  {([-1, 1] as const).map((rating) => (
                    <Button
                      key={rating}
                      variant="ghost"
                      className="chat-feedback-choice"
                      disabled={Boolean(savingFeedback)}
                      aria-pressed={
                        (ratings[turn.id] ?? turn.rating) === rating
                      }
                      onClick={async () => {
                        setSavingFeedback(turn.id);
                        setNotice("");
                        try {
                          await chat("feedback", {
                            workspace_id: workspaceId,
                            conversation_id: conversationId,
                            turn_id: turn.id,
                            rating,
                          });
                          setRatings((previous) => ({
                            ...previous,
                            [turn.id]: rating,
                          }));
                          onFeedback();
                        } catch {
                          setNotice("Feedback could not be saved.");
                        } finally {
                          setSavingFeedback("");
                        }
                      }}
                    >
                      {(ratings[turn.id] ?? turn.rating) === rating && (
                        <Check size={12} />
                      )}
                      {rating === 1 ? "Helpful" : "Not helpful"}
                    </Button>
                  ))}
                  <small className="chat-feedback-status" role="status">
                    {savingFeedback === turn.id
                      ? "Saving…"
                      : ratings[turn.id]
                        ? "Saved"
                        : ""}
                  </small>
                  <Button
                    variant="ghost"
                    onClick={async () => {
                      try {
                        const reply = turn.result;
                        if (!reply) return;
                        const rows = await rag("evidence", {
                          workspace_id: workspaceId,
                          references: reply.evidence.map(
                            ({ version_id, ordinal, sha256 }) => ({
                              version_id,
                              ordinal,
                              sha256,
                            }),
                          ),
                        });
                        if (rows.length !== reply.evidence.length) {
                          onInvalidate?.();
                          throw new Error("Access changed");
                        }
                        await navigator.clipboard.writeText(
                          reply.claims
                            .map(
                              (claim) =>
                                `${claim.quote} [${claim.evidence_id}]`,
                            )
                            .join("\n\n"),
                        );
                        setNotice(
                          "Quotes copied. Review them before explicitly sharing through Knowledge.",
                        );
                      } catch {
                        setNotice(
                          "Copy blocked: evidence access or clipboard availability changed.",
                        );
                      }
                    }}
                  >
                    Copy for reviewed contribution
                  </Button>
                </div>
              )}
            {turn.state === "complete" && (
              <Button
                variant="ghost"
                onClick={() => onRegenerate(turn.question)}
              >
                Regenerate with current evidence
              </Button>
            )}
            {actions?.(turn)}
          </article>
        ))}
      {notice && (
        <p className="chat-inline-status" role="status">
          {notice}
        </p>
      )}
    </>
  );
}
