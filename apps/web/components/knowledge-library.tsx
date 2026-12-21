"use client";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  FolderOpen,
  Layers,
  LoaderCircle,
  LockKeyhole,
  Network,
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
import { GitHubAccessNotice } from "./github-access-notice";
import { SourcePassageView } from "./source-passage";
import { Button } from "./ui/button";
import { ListPager } from "./ui/list-pager";

type Source = {
  id: string;
  created_at: string;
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
  source: Pick<
    Source,
    | "id"
    | "created_at"
    | "name"
    | "visibility"
    | "created_by"
    | "latest_version"
  >;
  version: {
    id: string;
    kind: string;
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
  owner = false,
  initialSourceId,
  initialVersionId,
}: {
  workspaceId: string;
  userId: string;
  owner?: boolean;
  initialSourceId?: string;
  initialVersionId?: string;
}) {
  const [items, setItems] = useState<Source[]>([]);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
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
  const deleteDialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (confirmDelete && detail && !deleteDialog.current?.open)
      deleteDialog.current?.showModal();
    else if (!confirmDelete || !detail) deleteDialog.current?.close();
  }, [confirmDelete, detail]);
  const dialog = useRef<HTMLDialogElement>(null);
  const revision = useRef(0);
  const detailRevision = useRef(0);
  const reload = useCallback(async () => {
    const current = ++revision.current;
    try {
      const offset = page * pageSize;
      const serverPage = Math.floor(offset / 25);
      const start = offset % 25;
      const first = await (
        await command("list", {
          workspace_id: workspaceId,
          query: search,
          page: serverPage,
        })
      ).json();
      let rows: Source[] = first.items.slice(0, 25);
      let tail = first;
      if (start + pageSize > 25 && first.has_more) {
        tail = await (
          await command("list", {
            workspace_id: workspaceId,
            query: search,
            page: serverPage + 1,
          })
        ).json();
        rows = [...rows, ...tail.items.slice(0, 25)];
      }
      if (current !== revision.current) return;
      setItems(rows.slice(start, start + pageSize));
      setMore(rows.length > start + pageSize || tail.has_more);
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
  }, [workspaceId, search, page, pageSize]);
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
        setConfirmDelete(false);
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
      <header className="knowledge-heading">
        <div>
          <p className="eyebrow">YOUR SOURCE LIBRARY</p>
          <h1>{detail ? "Document workspace" : "Knowledge"}</h1>
          <p className="muted">
            {detail
              ? "Read the source, manage access and choose how it is processed."
              : "Documents and repository evidence, organized for your workspace."}
          </p>
        </div>
        <div className="page-actions">
          <Button
            variant="ghost"
            disabled={loading || busy}
            onClick={() => void reload()}
          >
            <RefreshCw size={16} />
            Refresh
          </Button>
          <Button onClick={openUpload} disabled={busy}>
            <Upload size={16} />
            Add document
          </Button>
        </div>
      </header>
      <GitHubAccessNotice workspaceId={workspaceId} owner={owner} />
      {!detail && (
        <>
          <div className="knowledge-overview">
            <div>
              <FileText size={19} />
              <span>
                <strong>{loading ? "—" : items.length}</strong>
                <small>Documents on this page</small>
              </span>
            </div>
            <div>
              <ShieldCheck size={19} />
              <span>
                <strong>Private by default</strong>
                <small>You control who can access each source</small>
              </span>
            </div>
            <div>
              <Network size={19} />
              <span>
                <strong>Choose your next step</strong>
                <small>Search indexing and graph extraction are separate</small>
              </span>
            </div>
          </div>
          <div className="knowledge-list-heading">
            <div>
              <h2>Your documents</h2>
              <p>
                Newest imports first · Uploaded files and synced repository
                evidence
              </p>
            </div>
            <span>Page {page + 1}</span>
          </div>
          <div className="library-toolbar">
            <form
              onSubmit={(event) => {
                event.preventDefault();
                setPage(0);
                setSearch(query);
              }}
            >
              <Search size={17} />
              <input
                aria-label="Search documents by name"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                maxLength={120}
                placeholder="Find a document by name..."
              />
              <Button variant="secondary" type="submit">
                Search
              </Button>
            </form>
            <span className="library-access-note">
              <LockKeyhole size={14} />
              Only sources you can access
            </span>
          </div>
        </>
      )}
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
        <section
          className="document-detail document-workspace"
          aria-busy={busy}
        >
          <div className="document-breadcrumb">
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
          </div>
          <header className="document-title-block">
            <span className="document-title-icon">
              <FileText size={25} />
            </span>
            <div>
              <p className="eyebrow">
                {detail.version.kind.toUpperCase()} · VERSION{" "}
                {detail.version.number}
              </p>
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
            </div>
          </header>
          {detail.version.error_code && (
            <p className="notice">
              {errors[detail.version.error_code] ||
                "Processing could not finish. Review before retrying."}
            </p>
          )}
          <div className="document-actions document-command-bar">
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
          <div className="document-processing-grid">
            {detail.version.status === "ready" &&
              detail.version.number === detail.source.latest_version && (
                <details className="document-process-option">
                  <summary>
                    <Network size={18} />
                    <span>
                      <strong>Graph connections</strong>
                      <small>Extract entities and relationships</small>
                    </span>
                    <ChevronDown size={15} />
                  </summary>
                  <GraphExtraction
                    key={detail.source.id}
                    workspaceId={workspaceId}
                    sourceId={detail.source.id}
                    canManage={detail.can_manage}
                  />
                </details>
              )}
            {detail.version.status === "ready" &&
              detail.version.number === detail.source.latest_version && (
                <details className="document-process-option">
                  <summary>
                    <Layers size={18} />
                    <span>
                      <strong>Semantic search</strong>
                      <small>Prepare this source for AI retrieval</small>
                    </span>
                    <ChevronDown size={15} />
                  </summary>
                  <DocumentIndexing
                    key={detail.source.id}
                    workspaceId={workspaceId}
                    sourceId={detail.source.id}
                    canManage={detail.can_manage}
                  />
                </details>
              )}
          </div>
          <section className="document-reading">
            <div className="document-reading-heading">
              <h3>Source passages</h3>
              <span>{detail.chunk_count} passages</span>
            </div>
            <p className="fine">
              Parsed text from this version. Download the original to view the
              complete file in its original format.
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
                  Passage {chunk.ordinal + 1} ·{" "}
                  {chunk.location.page
                    ? `Page ${chunk.location.page}`
                    : chunk.location.heading || "Document"}{" "}
                  · approximately {chunk.estimated_tokens} tokens
                </p>
                <SourcePassageView
                  text={chunk.text}
                  location={chunk.location}
                />
              </article>
            ))}
            <div className="document-actions">
              <Button
                variant="ghost"
                disabled={!chunkPage || busy}
                onClick={() =>
                  void inspect(
                    detail.source.id,
                    detail.version.id,
                    chunkPage - 1,
                  )
                }
              >
                <ChevronLeft size={16} />
                Previous passages
              </Button>
              <Button
                variant="ghost"
                disabled={(chunkPage + 1) * 20 >= detail.chunk_count || busy}
                onClick={() =>
                  void inspect(
                    detail.source.id,
                    detail.version.id,
                    chunkPage + 1,
                  )
                }
              >
                Next passages
                <ChevronRight size={16} />
              </Button>
            </div>
          </section>
          {detail.can_manage && (
            <footer className="document-danger">
              <div>
                <h3>Remove this document</h3>
                <p>Remove access to this source and all its versions.</p>
              </div>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  setError("");
                  setConfirmDelete(true);
                }}
              >
                <Trash2 size={15} />
                Delete document
              </Button>
            </footer>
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
                  <time className="source-date" dateTime={item.created_at}>
                    {new Date(item.created_at).toLocaleDateString(undefined, {
                      day: "numeric",
                      month: "short",
                      year: "numeric",
                    })}
                  </time>
                  <ArrowUpRight size={17} className="source-open" />
                </button>
              ))}
            </div>
          )}
          <ListPager
            page={page}
            pageSize={pageSize}
            hasMore={more}
            label="documents"
            busy={loading}
            onPage={setPage}
            onSize={(size) => {
              setPageSize(size);
              setPage(0);
            }}
          />
        </>
      )}
      <dialog
        ref={deleteDialog}
        className="document-delete-dialog"
        aria-labelledby="delete-document-title"
        aria-describedby="delete-document-description"
        onCancel={(event) => {
          if (busy) event.preventDefault();
          else setConfirmDelete(false);
        }}
        onClose={() => setConfirmDelete(false)}
      >
        <div className="delete-dialog-top">
          <span className="delete-dialog-icon">
            <Trash2 size={23} />
          </span>
          <button
            type="button"
            className="icon-button"
            aria-label="Close deletion"
            disabled={busy}
            onClick={() => setConfirmDelete(false)}
          >
            <X size={18} />
          </button>
        </div>
        <h2 id="delete-document-title">Delete this document?</h2>
        <p className="delete-document-name">{detail?.source.name}</p>
        <p id="delete-document-description">
          Access to every version is removed immediately. Original files and
          derived content are cleaned up asynchronously. This cannot be undone.
        </p>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <footer>
          <Button
            variant="secondary"
            disabled={busy}
            autoFocus
            onClick={() => setConfirmDelete(false)}
          >
            Keep document
          </Button>
          <Button
            variant="destructive"
            disabled={busy || !detail}
            onClick={() => void mutate("delete")}
          >
            {busy ? (
              <LoaderCircle size={15} className="loading-icon" />
            ) : (
              <Trash2 size={15} />
            )}
            {busy ? "Deleting..." : "Delete document"}
          </Button>
        </footer>
      </dialog>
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
          <header className="upload-modal-heading">
            <span className="upload-heading-icon">
              <Upload size={22} />
            </span>
            <div>
              <h2 id="upload-title">
                {replacement ? "Add a new version" : "Add to your knowledge"}
              </h2>
              <p id="upload-description">
                {replacement
                  ? "Update the document and keep its version history."
                  : "Upload a document and choose who can access it."}
              </p>
            </div>
            <button
              type="button"
              className="icon-button"
              aria-label="Close upload"
              disabled={busy}
              onClick={() => setUpload(false)}
            >
              <X size={19} />
            </button>
          </header>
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
