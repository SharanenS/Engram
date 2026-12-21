"use client";
import {
  ArrowLeft,
  FileText,
  LoaderCircle,
  Network,
  Search,
  X,
} from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { CanonicalGraph, GraphExtraction } from "./canonical-graph";
import { Button } from "./ui/button";

type Source = { id: string; name: string; status: string; kind: string };
type Selected = {
  source: { id: string; name: string };
  version: { number: number; status: string };
  can_manage: boolean;
};
async function documents(action: string, body: object) {
  const response = await fetch(`/api/documents/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok)
    throw new Error(
      "Source access could not be verified. Refresh or check your connection.",
    );
  return response.json();
}
function SourcePicker({ workspaceId }: { workspaceId: string }) {
  const [items, setItems] = useState<Source[]>([]);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [more, setMore] = useState(false);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const sequence = useRef(0);
  const load = useCallback(async () => {
    const ticket = ++sequence.current;
    setBusy(true);
    setError("");
    setItems([]);
    try {
      const value = await documents("list", {
        workspace_id: workspaceId,
        query: search,
        page,
      });
      if (ticket === sequence.current) {
        setItems(value.items.slice(0, 25));
        setMore(value.has_more);
      }
    } catch (e) {
      if (ticket === sequence.current)
        setError(e instanceof Error ? e.message : "Sources unavailable.");
    } finally {
      if (ticket === sequence.current) setBusy(false);
    }
  }, [workspaceId, search, page]);
  useEffect(() => {
    void load();
    return () => {
      sequence.current++;
    };
  }, [load]);
  return (
    <div className="graph-source-picker">
      {selected ? (
        <>
          <Button
            variant="ghost"
            onClick={() => {
              setSelected(null);
              setError("");
              void load();
            }}
          >
            <ArrowLeft size={15} />
            Choose another document
          </Button>
          <div className="picker-selected">
            <FileText size={24} />
            <div>
              <h3>{selected.source.name}</h3>
              <p>
                Version {selected.version.number} · {selected.version.status}
              </p>
            </div>
          </div>
          {selected.version.status === "ready" ? (
            <GraphExtraction
              workspaceId={workspaceId}
              sourceId={selected.source.id}
              canManage={selected.can_manage}
            />
          ) : (
            <p className="notice">
              This document must finish parsing before graph extraction can be
              requested.
            </p>
          )}
        </>
      ) : (
        <>
          <form
            className="picker-search"
            onSubmit={(event) => {
              event.preventDefault();
              setPage(0);
              setSearch(query);
            }}
          >
            <Search size={17} />
            <input
              aria-label="Search available knowledge"
              placeholder="Find a document or GitHub source…"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              maxLength={120}
            />
            <Button variant="secondary">Search</Button>
          </form>
          <p className="fine">
            All source types you can access · Newest first · Extraction requires
            explicit consent
          </p>
          {busy ? (
            <p className="dialog-loading" role="status">
              <LoaderCircle size={20} className="loading-icon" />
              Loading available knowledge…
            </p>
          ) : !items.length && !error ? (
            <div className="source-unavailable">
              <FileText size={28} />
              <h3>No available documents</h3>
              <p>
                Try another search, upload a source in Knowledge, or recheck
                repository access in Integrations.
              </p>
            </div>
          ) : (
            <div className="picker-sources">
              {items.map((source) => (
                <button
                  key={source.id}
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    const ticket = ++sequence.current;
                    setBusy(true);
                    setError("");
                    try {
                      const value = await documents("detail", {
                        workspace_id: workspaceId,
                        source_id: source.id,
                      });
                      if (ticket === sequence.current) setSelected(value);
                    } catch (e) {
                      if (ticket === sequence.current) {
                        setItems([]);
                        setError(
                          e instanceof Error
                            ? e.message
                            : "Source unavailable.",
                        );
                      }
                    } finally {
                      if (ticket === sequence.current) setBusy(false);
                    }
                  }}
                >
                  <FileText size={19} />
                  <span>
                    <strong>{source.name}</strong>
                    <small>
                      {source.kind.toUpperCase()} ·{" "}
                      {source.status === "ready" ? "Parsed" : source.status}
                    </small>
                  </span>
                  <span>Choose →</span>
                </button>
              ))}
            </div>
          )}
          <footer className="picker-pagination">
            <span>Page {page + 1}</span>
            <Button
              variant="ghost"
              disabled={busy || !page}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </Button>
            <Button
              variant="ghost"
              disabled={busy || !more}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </footer>
        </>
      )}
      {error && (
        <p className="notice error" role="alert">
          {error}
          <Button variant="ghost" onClick={() => void load()}>
            Try again
          </Button>
        </p>
      )}
    </div>
  );
}
export function GraphActionsDialog({
  workspaceId,
  panel,
  onClose,
}: {
  workspaceId: string;
  panel: "sources" | "review" | null;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    if (panel) dialog.current?.showModal();
    else dialog.current?.close();
  }, [panel]);
  return (
    <dialog
      ref={dialog}
      className={`knowledge-action-dialog graph-actions-dialog ${panel === "review" ? "graph-review-panel" : ""}`}
      aria-labelledby={title}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (panel) onClose();
      }}
    >
      <header className="knowledge-dialog-heading">
        <span className="knowledge-dialog-symbol">
          <Network size={22} />
        </span>
        <div>
          <h2 id={title}>
            {panel === "sources"
              ? "Build graph connections"
              : "Review extracted facts"}
          </h2>
          <p>
            {panel === "sources"
              ? "Choose an accessible source and manage its extraction here."
              : "Inspect source evidence and record your review."}
          </p>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label="Close graph actions"
          onClick={onClose}
        >
          <X size={20} />
        </button>
      </header>
      <div className="knowledge-dialog-body">
        {panel === "sources" ? (
          <SourcePicker key={workspaceId} workspaceId={workspaceId} />
        ) : panel === "review" ? (
          <CanonicalGraph workspaceId={workspaceId} compact />
        ) : null}
      </div>
      <footer className="knowledge-dialog-footer">
        <span>
          Actions remain scoped to the current workspace and your source access.
        </span>
        <Button variant="secondary" onClick={onClose}>
          Done
        </Button>
      </footer>
    </dialog>
  );
}
