"use client";
import { Download, FileText, LoaderCircle, X } from "lucide-react";
import {
  type ReactNode,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { SourcePassageView } from "./source-passage";
import { Button } from "./ui/button";

type Document = {
  source: { name: string };
  version: { id: string; number: number; original_name: string | null };
  chunk_count: number;
  chunks: {
    ordinal: number;
    text: string;
    location: Record<string, string | number>;
  }[];
};
export function SourceDocumentButton({
  workspaceId,
  sourceId,
  versionId,
  children,
}: {
  workspaceId: string;
  sourceId: string;
  versionId: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<Document | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const sequence = useRef(0);
  const title = useId();
  const load = useCallback(
    async (next = 0) => {
      const ticket = ++sequence.current;
      setBusy(true);
      setData(null);
      setError("");
      try {
        const response = await fetch("/api/documents/detail", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            workspace_id: workspaceId,
            source_id: sourceId,
            version_id: versionId,
            page: next,
          }),
          cache: "no-store",
        });
        if (!response.ok) throw new Error("Source unavailable");
        const value = await response.json();
        if (ticket === sequence.current) {
          setData(value);
          setPage(next);
        }
      } catch {
        if (ticket === sequence.current)
          setError(
            "This source version may have been removed, or its access cannot currently be verified. Check your connection and repository access before trying again.",
          );
      } finally {
        if (ticket === sequence.current) setBusy(false);
      }
    },
    [workspaceId, sourceId, versionId],
  );
  useEffect(() => {
    if (!open) {
      dialog.current?.close();
      return;
    }
    dialog.current?.showModal();
    void load();
    return () => {
      sequence.current++;
    };
  }, [open, load]);
  return (
    <>
      <button
        type="button"
        className="source-document-link"
        onClick={() => setOpen(true)}
      >
        {children}
      </button>
      <dialog
        ref={dialog}
        className="knowledge-action-dialog source-document-dialog"
        aria-labelledby={title}
        onCancel={() => setOpen(false)}
        onClose={() => setOpen(false)}
      >
        <header className="knowledge-dialog-heading">
          <span className="knowledge-dialog-symbol">
            <FileText size={22} />
          </span>
          <div>
            <h2 id={title}>{data?.source.name || "Source document"}</h2>
            <p>
              {data
                ? `Version ${data.version.number} · ${data.chunk_count} passages`
                : "Original source and version context"}
            </p>
          </div>
          <Button
            variant="ghost"
            disabled={!data || downloading}
            aria-label="Download original"
            onClick={async () => {
              setDownloading(true);
              try {
                const response = await fetch("/api/documents/original", {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    workspace_id: workspaceId,
                    source_id: sourceId,
                    version_id: versionId,
                  }),
                  cache: "no-store",
                });
                if (!response.ok) throw new Error();
                const url = URL.createObjectURL(await response.blob());
                const anchor = document.createElement("a");
                anchor.href = url;
                anchor.download =
                  data?.version.original_name || data?.source.name || "source";
                anchor.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              } catch {
                setError(
                  "The original could not be downloaded. Recheck source access and try again.",
                );
              } finally {
                setDownloading(false);
              }
            }}
          >
            <Download size={17} />
          </Button>
          <button
            type="button"
            className="icon-button"
            aria-label="Close source document"
            onClick={() => setOpen(false)}
          >
            <X size={19} />
          </button>
        </header>
        <div className="knowledge-dialog-body">
          {busy ? (
            <p className="dialog-loading" role="status">
              <LoaderCircle size={20} className="loading-icon" />
              Checking source access…
            </p>
          ) : error ? (
            <div className="source-unavailable" role="status">
              <FileText size={30} />
              <h3>Source unavailable</h3>
              <p>{error}</p>
              <Button variant="secondary" onClick={() => void load(page)}>
                Try again
              </Button>
            </div>
          ) : data ? (
            <>
              {!data.chunks.length && (
                <p className="muted">
                  No parsed passages are available for this version.
                </p>
              )}
              {data.chunks.map((chunk) => (
                <article className="document-chunk" key={chunk.ordinal}>
                  <p className="fine">Passage {chunk.ordinal + 1}</p>
                  <SourcePassageView
                    text={chunk.text}
                    location={chunk.location}
                  />
                </article>
              ))}
            </>
          ) : null}
        </div>
        {data && (
          <footer className="knowledge-dialog-footer">
            <span>Source text · Check its original context</span>
            <div>
              <Button
                variant="ghost"
                disabled={busy || !page}
                onClick={() => void load(page - 1)}
              >
                Previous
              </Button>
              <Button
                variant="ghost"
                disabled={busy || (page + 1) * 20 >= data.chunk_count}
                onClick={() => void load(page + 1)}
              >
                Next
              </Button>
            </div>
          </footer>
        )}
      </dialog>
    </>
  );
}
