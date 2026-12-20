"use client";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  FolderOpen,
  LoaderCircle,
  LockKeyhole,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  Users,
  X,
} from "lucide-react";
import {
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { GraphExtraction } from "./canonical-graph";
import { DocumentIndexing } from "./document-indexing";
import { Button } from "./ui/button";

type Source = {
  id: string;
  name: string;
  visibility: "private" | "workspace";
  created_by: string;
  status: string;
  kind: string;
  byte_size: number;
  latest_version: number;
  error_code: string | null;
  quota_paused: boolean;
};
type Detail = {
  source: Source;
  version: {
    id: string;
    number: number;
    status: string;
    error_code: string | null;
    parser_version: string | null;
    original_name: string | null;
  };
  versions: { id: string; number: number; status: string }[];
  chunks: {
    ordinal: number;
    text: string;
    location: Record<string, string | number>;
    estimated_tokens: number;
  }[];
  chunk_count: number;
  can_manage: boolean;
  can_retry: boolean;
};
const errors: Record<string, string> = {
  unsupported:
    "Unsupported active content or embedded resources were blocked. Upload a safe copy.",
  permission_revoked:
    "The job stopped because its requester no longer has workspace access.",
  secret_detected:
    "Potential credentials detected. Upload a redacted version; this content cannot be sent to AI.",
  no_text: "No readable text found. Scanned PDF/OCR is not supported yet.",
  encrypted: "Encrypted PDFs are not supported.",
  parser_limits: "The document exceeded safe parsing limits.",
  invalid_document: "This document could not be parsed safely.",
  hash_mismatch: "The original did not match its accepted fingerprint.",
  storage_unavailable:
    "Private storage is unavailable; bounded retry will follow.",
  upload_incomplete: "The upload did not finish. Upload the file again.",
  attempts_exhausted:
    "Automatic attempts exhausted. Review the document before retrying.",
  capacity_pause: "Processing paused to preserve storage headroom.",
};

class DocumentRequestError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}
async function command(action: string, body: object) {
  const result = await fetch(`/api/documents/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!result.ok) {
    const data = await result.json();
    throw new DocumentRequestError(
      data.error || "Request unavailable.",
      result.status,
    );
  }
  return result;
}

export function KnowledgeLibrary({
  workspaceId,
  userId,
  initialSourceId,
  initialVersionId,
}: {
  workspaceId: string;
  userId: string;
  initialSourceId?: string;
  initialVersionId?: string;
}) {
  const [items, setItems] = useState<Source[]>([]);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [more, setMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<Detail | null>(null);
  const [chunkPage, setChunkPage] = useState(0);
  const [selected, setSelected] = useState<{
    id: string;
    version?: string;
  } | null>(null);
  const [upload, setUpload] = useState(false);
  const [replacement, setReplacement] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [confirmation, setConfirmation] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [visibility, setVisibility] = useState("private");
  const dialog = useRef<HTMLDialogElement>(null);
  const revision = useRef(0);
  const detailRevision = useRef(0);
  const reload = useCallback(async () => {
    const current = ++revision.current;
    try {
      const result = await (
        await command("list", {
          workspace_id: workspaceId,
          query: search,
          page,
        })
      ).json();
      if (current !== revision.current) return;
      setItems(result.items.slice(0, 25));
      setMore(result.has_more);
      setError("");
    } catch (e) {
      if (current === revision.current) {
        if (
          e instanceof DocumentRequestError &&
          [401, 403].includes(e.status)
        ) {
          setItems([]);
          setBusy(false);
          setDetail(null);
          setSelected(null);
          detailRevision.current++;
        }
        setError(e instanceof Error ? e.message : "Library unavailable.");
      }
    } finally {
      if (current === revision.current) setLoading(false);
    }
  }, [workspaceId, search, page]);
  useEffect(() => {
    setLoading(true);
    void reload();
    return () => {
      revision.current++;
    };
  }, [reload]);
  useEffect(() => {
    if (
      !items.some(
        (item) =>
          ["uploading", "queued", "processing"].includes(item.status) &&
          !item.quota_paused,
      )
    )
      return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void reload();
    }, 5000);
    return () => clearInterval(timer);
  }, [items, reload]);
  const inspect = useCallback(
    async (id: string, version?: string, p = 0) => {
      const current = ++detailRevision.current;
      setBusy(true);
      setError("");
      try {
        const data = await (
          await command("detail", {
            workspace_id: workspaceId,
            source_id: id,
            version_id: version,
            page: p,
          })
        ).json();
        if (current !== detailRevision.current) return;
        setSelected({ id, version });
        setDetail(data);
        setChunkPage(p);
      } catch (e) {
        if (current === detailRevision.current) {
          if (
            e instanceof DocumentRequestError &&
            [401, 403].includes(e.status)
          ) {
            setItems([]);
            setSelected(null);
          }
          setError(e instanceof Error ? e.message : "Document unavailable.");
          setDetail(null);
        }
      } finally {
        if (current === detailRevision.current) setBusy(false);
      }
    },
    [workspaceId],
  );
  useEffect(() => {
    if (initialSourceId) void inspect(initialSourceId, initialVersionId);
  }, [initialSourceId, initialVersionId, inspect]);
  useEffect(() => {
    if (
      !selected ||
      !detail ||
      detail.version.error_code === "capacity_pause" ||
      !["queued", "processing", "uploading"].includes(detail.version.status)
    )
      return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible")
        void inspect(selected.id, selected.version, chunkPage);
    }, 5000);
    return () => clearInterval(timer);
  }, [selected, detail, chunkPage, inspect]);
  useEffect(() => {
    if (upload) dialog.current?.showModal();
    else dialog.current?.close();
  }, [upload]);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !confirmation || busy) return;
    if (file.size > 10485760 || file.size === 0) {
      setError("Choose a non-empty file of 10 MB or less.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await fetch("/api/documents/upload", {
        method: "POST",
        headers: {
          "Content-Type": "application/octet-stream",
          "x-engram-workspace": workspaceId,
          "x-engram-filename": encodeURIComponent(file.name),
          "x-engram-visibility": visibility,
          "x-engram-development-data": "true",
          ...(replacement ? { "x-engram-source": replacement } : {}),
        },
        body: file,
      });
      const data = await result.json();
      if (!result.ok) throw new Error(data.error);
      setNotice(
        data.reused
          ? "Unchanged content reused. No new version or processing job was created."
          : "Private upload accepted. Parsing is queued; the worker must be running.",
      );
      setUpload(false);
      await reload();
      await inspect(data.source_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }
  async function mutate(action: string, extra: object = {}) {
    if (!detail || busy) return;
    setBusy(true);
    setError("");
    try {
      await command(action, {
        workspace_id: workspaceId,
        source_id: detail.source.id,
        ...extra,
      });
      if (action === "delete") {
        detailRevision.current++;
        setDetail(null);
        setSelected(null);
        setNotice(
          "Access removed immediately. Private originals are queued for cleanup by the worker.",
        );
      } else await inspect(detail.source.id);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed.");
    } finally {
      setBusy(false);
      setConfirmDelete(false);
    }
  }
  function openUpload() {
    setReplacement(undefined);
    setVisibility("private");
    setFile(null);
    setConfirmation(false);
    setError("");
    setUpload(true);
  }
  return (
    <>
      <div className="library-overview">
        <div className="library-overview-icon">
          <FolderOpen size={24} />
        </div>
        <div>
          <strong>A home for your team's knowledge</strong>
          <p>
            Keep documents organized, follow their versions and control who can
            access them.
          </p>
        </div>
        <span className="library-security">
          <ShieldCheck size={15} /> Private by default
        </span>
      </div>
      <div className="library-toolbar">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(0);
            setSearch(query);
          }}
        >
          <Search size={17} />
          <input
            aria-label="Search documents by name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            maxLength={120}
            placeholder="Search documents"
          />
          <Button variant="secondary" type="submit">
            Search
          </Button>
        </form>
        <Button onClick={openUpload}>
          <Upload size={16} />
          Upload document
        </Button>
      </div>
      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="notice error">
          {error}
        </p>
      )}
      {detail ? (
        <section className="panel document-detail" aria-busy={busy}>
          <Button
            variant="ghost"
            onClick={() => {
              detailRevision.current++;
              setBusy(false);
              setDetail(null);
              setSelected(null);
            }}
          >
            <ArrowLeft size={16} />
            Back to library
          </Button>
          <h2>{detail.source.name}</h2>
          <p className="muted">
            {detail.source.visibility === "private"
              ? "Private to you"
              : "Shared with this workspace"}{" "}
            ·{" "}
            {detail.version.status === "ready"
              ? "Parsed · Semantic indexing is a separate step"
              : detail.version.status}
          </p>
          {detail.version.error_code && (
            <p className="notice">
              {errors[detail.version.error_code] ||
                "Processing could not finish. Review before retrying."}
            </p>
          )}
          <div className="document-actions">
            <label>
              Version
              <select
                value={detail.version.id}
                onChange={(e) => void inspect(detail.source.id, e.target.value)}
              >
                {detail.versions.map((v) => (
                  <option key={v.id} value={v.id}>
                    Version {v.number} · {v.status}
                  </option>
                ))}
              </select>
            </label>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={async () => {
                try {
                  const result = await command("original", {
                    workspace_id: workspaceId,
                    source_id: detail.source.id,
                    version_id: detail.version.id,
                  });
                  const url = URL.createObjectURL(await result.blob());
                  const a = document.createElement("a");
                  a.href = url;
                  a.download =
                    detail.version.original_name || detail.source.name;
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(url), 1000);
                } catch (e) {
                  setError(
                    e instanceof Error ? e.message : "Original unavailable.",
                  );
                }
              }}
            >
              <Download size={16} />
              Original
            </Button>
            {detail.can_retry && (
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => void mutate("retry")}
              >
                <RefreshCw size={16} />
                Retry
              </Button>
            )}
            {detail.can_manage && (
              <Button
                variant="secondary"
                onClick={() => {
                  setReplacement(detail.source.id);
                  setVisibility(detail.source.visibility);
                  setFile(null);
                  setConfirmation(false);
                  setError("");
                  setUpload(true);
                }}
              >
                Upload new version
              </Button>
            )}
            {detail.source.created_by === userId && (
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() =>
                  void mutate("visibility", {
                    visibility:
                      detail.source.visibility === "private"
                        ? "workspace"
                        : "private",
                  })
                }
              >
                {detail.source.visibility === "private"
                  ? "Share with workspace"
                  : "Make private"}
              </Button>
            )}
          </div>
          {detail.version.status === "ready" &&
            detail.version.number === detail.source.latest_version && (
              <GraphExtraction
                workspaceId={workspaceId}
                sourceId={detail.source.id}
                canManage={detail.can_manage}
              />
            )}
          {detail.version.status === "ready" &&
            detail.version.number === detail.source.latest_version && (
              <DocumentIndexing
                key={detail.source.id}
                workspaceId={workspaceId}
                sourceId={detail.source.id}
                canManage={detail.can_manage}
              />
            )}
          <h3>Extracted chunks · {detail.chunk_count}</h3>
          <p className="fine">
            Locations refer to normalized text within each page or section.
            Token counts are estimates, not measured Gemini usage.
          </p>
          {!detail.chunks.length && (
            <p className="muted">
              {detail.version.status === "ready"
                ? "No chunks available."
                : "Chunks appear after successful parsing."}
            </p>
          )}
          {detail.chunks.map((chunk) => (
            <article key={chunk.ordinal} className="document-chunk">
              <p className="fine">
                Chunk {chunk.ordinal + 1} ·{" "}
                {chunk.location.page
                  ? `Page ${chunk.location.page}`
                  : chunk.location.heading || "Document"}{" "}
                · approximately {chunk.estimated_tokens} tokens
              </p>
              <pre>{chunk.text}</pre>
            </article>
          ))}
          <div className="document-actions">
            <Button
              variant="ghost"
              disabled={!chunkPage || busy}
              onClick={() =>
                void inspect(detail.source.id, detail.version.id, chunkPage - 1)
              }
            >
              <ChevronLeft size={16} />
              Previous chunks
            </Button>
            <Button
              variant="ghost"
              disabled={(chunkPage + 1) * 20 >= detail.chunk_count || busy}
              onClick={() =>
                void inspect(detail.source.id, detail.version.id, chunkPage + 1)
              }
            >
              Next chunks
              <ChevronRight size={16} />
            </Button>
          </div>
          {detail.can_manage && (
            <div className="delete-confirm">
              <Button
                variant="destructive"
                disabled={busy}
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 size={16} />
                Delete document
              </Button>
              {confirmDelete && (
                <fieldset className="delete-confirmation">
                  <legend>Confirm deletion</legend>
                  <p>
                    This removes access to every version immediately, then
                    cleans originals and chunks. Continue?
                  </p>
                  <Button
                    variant="destructive"
                    disabled={busy}
                    onClick={() => void mutate("delete")}
                  >
                    Confirm deletion
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => setConfirmDelete(false)}
                  >
                    Cancel
                  </Button>
                </fieldset>
              )}
            </div>
          )}
        </section>
      ) : (
        <>
          {loading ? (
            <p role="status" className="page-loading">
              <LoaderCircle size={18} className="loading-icon" />
              Loading documents…
            </p>
          ) : !items.length ? (
            <div className="empty-state library-empty">
              <span className="library-empty-icon">
                <FolderOpen size={32} />
              </span>
              <h2>
                {search
                  ? "No matching documents"
                  : "Your knowledge starts here"}
              </h2>
              <p>
                Upload public or synthetic documents. Files remain private
                unless you explicitly share them with this workspace.
              </p>
              {!search && (
                <Button onClick={openUpload}>
                  <Upload size={16} /> Upload your first document
                </Button>
              )}
              <span className="library-formats">
                PDF <span> / </span> DOCX <span> / </span> Markdown{" "}
                <span> / </span> TXT
              </span>
            </div>
          ) : (
            <div className="source-list">
              {items.map((item) => (
                <button
                  type="button"
                  key={item.id}
                  className="source-card"
                  onClick={() => void inspect(item.id)}
                  disabled={busy}
                >
                  <span className={`source-file-icon file-${item.kind}`}>
                    <FileText size={23} />
                    <span>{item.kind.toUpperCase()}</span>
                  </span>
                  <span className="source-description">
                    <strong>{item.name}</strong>
                    <small>
                      {item.kind.toUpperCase()} ·{" "}
                      {(item.byte_size / 1024).toFixed(1)} KB · Version{" "}
                      {item.latest_version} ·{" "}
                      {item.visibility === "private" ? "Private" : "Workspace"}
                    </small>
                  </span>
                  <span className={`source-status status-${item.status}`}>
                    {item.quota_paused
                      ? "Capacity paused"
                      : item.status === "ready"
                        ? "Parsed"
                        : item.status}
                  </span>
                  <ArrowUpRight size={17} className="source-open" />
                </button>
              ))}
            </div>
          )}
          <div className="document-actions">
            <Button
              variant="ghost"
              disabled={!page || loading}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft size={16} />
              Previous
            </Button>
            <span className="fine">Page {page + 1}</span>
            <Button
              variant="ghost"
              disabled={!more || loading}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
              <ChevronRight size={16} />
            </Button>
            <Button
              variant="ghost"
              disabled={loading}
              onClick={() => void reload()}
            >
              <RefreshCw size={16} />
              Refresh
            </Button>
          </div>
        </>
      )}
      <dialog
        ref={dialog}
        className="upload-dialog"
        onCancel={(event) => {
          if (busy) event.preventDefault();
          else setUpload(false);
        }}
        onClose={() => setUpload(false)}
        aria-labelledby="upload-title"
        aria-describedby="upload-description"
      >
        <form onSubmit={send}>
          <div className="dialog-heading">
            <span className="upload-heading-icon">
              <Upload size={22} />
            </span>
            <button
              type="button"
              className="icon-button"
              aria-label="Close upload"
              disabled={busy}
              onClick={() => setUpload(false)}
            >
              <X size={19} />
            </button>
          </div>
          <div className="upload-introduction">
            <p className="eyebrow">YOUR KNOWLEDGE, CONNECTED</p>
            <h2 id="upload-title">
              {replacement ? "Add a new version" : "Add to your knowledge"}
            </h2>
            <p id="upload-description" className="muted">
              {replacement
                ? "Keep the history. Bring your document up to date."
                : "Give your documents a secure place in your workspace."}
            </p>
          </div>
          <label className={`upload-zone${file ? " has-file" : ""}`}>
            <input
              className="upload-file-input"
              type="file"
              accept=".pdf,.docx,.md,.txt"
              required
              disabled={busy}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <span className="upload-zone-icon">
              {file ? <FileText size={26} /> : <Upload size={26} />}
            </span>
            <strong>{file?.name || "Choose a document"}</strong>
            <span>
              {file
                ? `${(file.size / 1024).toFixed(1)} KB · Click to choose another file`
                : "Browse files on your device"}
            </span>
            <span className="upload-format-note">
              PDF, DOCX, Markdown or TXT · Up to 10 MB
            </span>
            {file && (
              <span className="upload-file-check">
                <Check size={15} />
              </span>
            )}
          </label>
          {!replacement && (
            <fieldset className="upload-visibility">
              <legend>Who can access this document?</legend>
              <label className="visibility-option">
                <input
                  type="radio"
                  name="visibility"
                  value="private"
                  checked={visibility === "private"}
                  disabled={busy}
                  onChange={() => setVisibility("private")}
                />
                <LockKeyhole size={19} />
                <span>
                  <strong>Only me</strong>
                  <small>Keep it in your private library</small>
                </span>
              </label>
              <label className="visibility-option">
                <input
                  type="radio"
                  name="visibility"
                  value="workspace"
                  checked={visibility === "workspace"}
                  disabled={busy}
                  onChange={() => setVisibility("workspace")}
                />
                <Users size={19} />
                <span>
                  <strong>Workspace</strong>
                  <small>Available to workspace members</small>
                </span>
              </label>
            </fieldset>
          )}
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={confirmation}
              required
              onChange={(e) => setConfirmation(e.target.checked)}
            />
            I confirm this is public, appropriately licensed or synthetic
            development data without confidential information.
          </label>
          {error && (
            <p role="alert" className="notice error">
              {error}
            </p>
          )}
          <div className="upload-dialog-footer">
            <span>
              <ShieldCheck size={14} /> Stored securely
            </span>
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => setUpload(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={busy || !file || !confirmation}>
              {busy ? (
                <>
                  <LoaderCircle size={16} className="loading-icon" />
                  Uploading…
                </>
              ) : (
                <>
                  <Upload size={16} />
                  {replacement ? "Upload version" : "Upload document"}
                </>
              )}
            </Button>
          </div>
        </form>
      </dialog>
    </>
  );
}
