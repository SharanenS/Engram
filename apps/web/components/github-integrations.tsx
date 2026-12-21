"use client";
import {
  ArrowUpRight,
  FolderGit2,
  GitBranch,
  GitFork,
  Link2,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Unplug,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { githubAuthorizationURL } from "../lib/github";
import { Button } from "./ui/button";
import { ListPager } from "./ui/list-pager";

const syncHelp: Record<string, string> = {
  provider_unavailable:
    "GitHub could not be reached. Sync again to recheck access.",
  rate_limited: "GitHub rate limit reached. Wait before syncing again.",
  access_revoked: "GitHub access was revoked. Authorize this connection again.",
  snapshot_changed: "The repository changed during sync. Request a fresh sync.",
  scope_too_large:
    "The selected scope exceeds the sync bounds. Narrow its paths.",
  unsafe_content: "A source could not be imported safely.",
};

const syncLabels: Record<string, string> = {
  success: "Synced",
  running: "Syncing",
  queued: "Queued",
  failed: "Sync needs attention",
  paused: "Sync paused",
};

type Repository = {
  id: string;
  full_name: string;
  active: boolean;
  reason: string | null;
  prefixes: string[];
  component: string;
  last_commit: string | null;
  last_synced_at: string | null;
  installation_id: number;
  sync_state: string | null;
  error_code: string | null;
  sources: number;
  access_current: boolean;
};
async function command(action: string, body: object) {
  const response = await fetch(`/api/github/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Integration unavailable.");
  return data;
}
export function GitHubIntegrations({
  workspaceId,
  owner,
}: {
  workspaceId: string;
  owner: boolean;
}) {
  const [repos, setRepos] = useState<Repository[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const listView = JSON.stringify([query, statusFilter, pageSize]);
  const previousView = useRef(listView);
  useEffect(() => {
    if (previousView.current !== listView) {
      previousView.current = listView;
      setPage(0);
    }
  }, [listView]);
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [installation, setInstallation] = useState("");
  const [slugs, setSlugs] = useState("");
  const [prefixes, setPrefixes] = useState("");
  const [component, setComponent] = useState("");
  const [consent, setConsent] = useState(false);
  const [removing, setRemoving] = useState<Repository | null>(null);
  const setup = useRef<HTMLDialogElement>(null);
  const disconnect = useRef<HTMLDialogElement>(null);
  const refresh = useCallback(async () => {
    if (!owner) return;
    try {
      const data = await command("list", { workspace_id: workspaceId });
      setEnabled(data.enabled);
      setRepos(data.repositories);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Integration status unavailable.",
      );
    }
  }, [workspaceId, owner]);
  const syncing = repos.some(
    (repo) =>
      repo.active && ["queued", "running"].includes(repo.sync_state || ""),
  );
  useEffect(() => {
    void refresh();
    window.addEventListener("focus", refresh);
    const timer = setInterval(
      () => {
        if (!document.hidden) void refresh();
      },
      syncing ? 5000 : 30000,
    );
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [refresh, syncing]);
  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("github");
    if (result === "connected")
      setNotice(
        "GitHub connected. The worker will sync only the selected public repositories.",
      );
    if (result === "failed")
      setError(
        "Authorization did not complete. Check App permissions, repository admin access and the selected installation before starting a new authorization.",
      );
  }, []);
  useEffect(() => {
    if (removing) disconnect.current?.showModal();
    else disconnect.current?.close();
  }, [removing]);
  function openSetup(repo?: Repository) {
    setInstallation(repo ? String(repo.installation_id) : "");
    setSlugs(repo?.full_name || "");
    setPrefixes(repo?.prefixes.filter(Boolean).join(", ") || "");
    setComponent(repo?.component || "");
    setConsent(false);
    setError("");
    setup.current?.showModal();
  }
  async function connect() {
    setBusy(true);
    setError("");
    try {
      const result = await command("begin", {
        workspace_id: workspaceId,
        installation_id: Number(installation),
        repositories: slugs
          .split(/[\n,]+/)
          .map((value) => value.trim())
          .filter(Boolean),
        prefixes: prefixes
          .split(/[\n,]+/)
          .map((value) => value.trim())
          .filter(Boolean),
        component,
        development_data: consent,
      });
      const url = githubAuthorizationURL(result.url);
      window.location.assign(url.href);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not start authorization.",
      );
      setBusy(false);
      setup.current?.close();
    }
  }
  async function change(action: "sync" | "disconnect", repo: Repository) {
    setBusy(true);
    setError("");
    try {
      await command(action, {
        workspace_id: workspaceId,
        repository_id: repo.id,
      });
      setNotice(
        action === "sync"
          ? "Sync queued. No AI indexing requested."
          : "Disconnected. Imported evidence is inaccessible; original cleanup continues in the worker.",
      );
      setRemoving(null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Integration change failed.");
    } finally {
      setBusy(false);
    }
  }
  const activeRepos = repos.filter((repo) => repo.active);
  const attention = repos.filter(
    (repo) =>
      repo.active &&
      (!repo.access_current ||
        ["failed", "paused"].includes(repo.sync_state || "")),
  );
  const visibleRepos = [...repos]
    .filter(
      (repo) =>
        (statusFilter === "all" ||
          (statusFilter === "active" && repo.active) ||
          (statusFilter === "disconnected" && !repo.active) ||
          (statusFilter === "attention" && attention.includes(repo))) &&
        `${repo.full_name} ${repo.component}`
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort(
      (a, b) =>
        (Date.parse(b.last_synced_at || "") || 0) -
        (Date.parse(a.last_synced_at || "") || 0),
    );
  const safePage = Math.min(
    page,
    Math.max(0, Math.ceil(visibleRepos.length / pageSize) - 1),
  );
  return (
    <div className="integration-page integration-workspace">
      <header className="integration-heading">
        <div>
          <p className="eyebrow">CONNECTED SOURCES</p>
          <h1>Integrations</h1>
          <p className="muted">
            Bring repository evidence into your workspace, with access you
            control.
          </p>
        </div>
        <div className="page-actions">
          <Button
            variant="ghost"
            disabled={!owner || busy}
            onClick={() => void refresh()}
          >
            <RefreshCw size={15} />
            Refresh
          </Button>
          <Button
            disabled={!owner || !enabled || busy}
            onClick={() => openSetup()}
          >
            <Plus size={16} />
            Connect GitHub
          </Button>
        </div>
      </header>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {!owner && (
        <p className="notice">
          Only the workspace owner can manage repository connections.
        </p>
      )}
      <div className="connection-overview">
        <div>
          <Link2 size={18} />
          <span>
            <strong>{activeRepos.length}</strong>
            <small>Connected repositories</small>
          </span>
        </div>
        <div>
          <RefreshCw size={18} />
          <span>
            <strong>
              {
                repos.filter(
                  (repo) =>
                    repo.active &&
                    ["queued", "running"].includes(repo.sync_state || ""),
                ).length
              }
            </strong>
            <small>Syncs in progress</small>
          </span>
        </div>
        <div>
          <ShieldCheck size={18} />
          <span>
            <strong>Read only</strong>
            <small>No repository writes or automatic AI indexing</small>
          </span>
        </div>
      </div>
      {!enabled && owner && (
        <p className="notice">
          GitHub is not configured for this server. Complete the App setup
          before connecting.
        </p>
      )}
      <div className="connection-list-heading">
        <div>
          <h2>GitHub repositories</h2>
          <p>
            Latest sync first. Reconnect a disconnected source before requesting
            another sync.
          </p>
        </div>
        <span>{visibleRepos.length} shown</span>
      </div>
      <div className="connection-toolbar">
        <label className="risk-search">
          <Search size={15} />
          <span className="sr-only">Search repositories</span>
          <input
            placeholder="Find a repository or component..."
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <label>
          <span className="sr-only">Connection status</span>
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            <option value="all">All connections</option>
            <option value="active">Connected</option>
            <option value="attention">Needs attention</option>
            <option value="disconnected">Disconnected</option>
          </select>
        </label>
      </div>
      <div className="connection-grid">
        {!visibleRepos.length ? (
          <div className="integration-empty">
            <FolderGit2 size={30} />
            <h3>
              {repos.length
                ? "No matching connections"
                : "Connect your first repository"}
            </h3>
            <p>
              {repos.length
                ? "Try another search or connection filter."
                : "Choose a public or synthetic development repository. Engram imports evidence without changing GitHub."}
            </p>
          </div>
        ) : (
          visibleRepos
            .slice(safePage * pageSize, (safePage + 1) * pageSize)
            .map((repo) => {
              const status = !repo.active
                ? "Disconnected"
                : syncLabels[repo.sync_state || ""] || "Not synced";
              const reasonCode = repo.active
                ? repo.error_code || repo.reason
                : repo.reason;
              const reason = reasonCode
                ? syncHelp[reasonCode] || reasonCode.replaceAll("_", " ")
                : null;
              const detail =
                reason?.toLowerCase() !== status.toLowerCase() ? reason : null;
              return (
                <article
                  className={`connection-card ${!repo.active ? "is-disconnected" : ""}`}
                  key={repo.id}
                >
                  <header>
                    <span className="connection-card-icon">
                      <GitBranch size={19} />
                    </span>
                    <div>
                      <a
                        href={`https://github.com/${repo.full_name}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {repo.full_name}
                        <ArrowUpRight size={12} />
                      </a>
                      <p>{repo.component || "Component not assigned"}</p>
                    </div>
                    <div className="connection-states">
                      <span
                        className={`connection-badge ${repo.active && repo.access_current && repo.sync_state === "success" ? "is-synced" : ""}`}
                      >
                        {["queued", "running"].includes(
                          repo.sync_state || "",
                        ) && (
                          <LoaderCircle size={11} className="loading-icon" />
                        )}
                        {status}
                      </span>
                      {repo.active && !repo.access_current && (
                        <small>Access recheck needed</small>
                      )}
                    </div>
                  </header>
                  {detail && <p className="connection-issue">{detail}</p>}
                  {repo.active && repo.sync_state === "queued" && (
                    <p className="connection-queue-note">
                      Waiting for the worker. Keep the Phase 10 worker running;
                      if it stays queued, check its terminal for a service
                      error.
                    </p>
                  )}
                  {repo.active && repo.sync_state === "running" && (
                    <p className="connection-queue-note">
                      The worker is processing this sync. This page checks
                      progress automatically.
                    </p>
                  )}
                  <dl>
                    <div>
                      <dt>Scope</dt>
                      <dd>
                        {repo.prefixes.filter(Boolean).join(", ") ||
                          "All supported text paths"}
                      </dd>
                    </div>
                    <div>
                      <dt>Last successful sync</dt>
                      <dd>
                        {repo.last_synced_at
                          ? new Date(repo.last_synced_at).toLocaleString()
                          : "Not synced yet"}
                      </dd>
                    </div>
                  </dl>
                  <footer>
                    <span>
                      {repo.sources} saved source records
                      {repo.last_commit
                        ? ` · Revision ${repo.last_commit.slice(0, 8)}`
                        : ""}
                    </span>
                    <div>
                      {repo.active ? (
                        <>
                          <Button
                            variant="secondary"
                            disabled={
                              busy ||
                              !owner ||
                              !enabled ||
                              ["queued", "running"].includes(
                                repo.sync_state || "",
                              )
                            }
                            onClick={() => void change("sync", repo)}
                          >
                            <RefreshCw size={13} />
                            Sync
                          </Button>
                          <Button
                            variant="ghost"
                            disabled={busy || !owner || !enabled}
                            onClick={() => setRemoving(repo)}
                          >
                            <Unplug size={13} />
                            Disconnect
                          </Button>
                        </>
                      ) : (
                        <Button
                          variant="secondary"
                          disabled={busy || !owner || !enabled}
                          onClick={() => openSetup(repo)}
                        >
                          <Link2 size={13} />
                          Reconnect
                        </Button>
                      )}
                    </div>
                  </footer>
                  {!repo.active && (
                    <p className="connection-disconnected-note">
                      Imported evidence is unavailable until this connection is
                      authorized again.
                    </p>
                  )}
                </article>
              );
            })
        )}
      </div>
      <ListPager
        page={safePage}
        pageSize={pageSize}
        total={visibleRepos.length}
        label="repositories"
        onPage={setPage}
        onSize={setPageSize}
        busy={busy}
      />
      <p className="fine integration-limits">
        Public or synthetic development data only. Sync imports up to 20
        supported files per scope and bounded recent activity. AI indexing is a
        separate action in Knowledge.
      </p>
      <dialog
        className="integration-dialog github-connect-dialog"
        ref={setup}
        aria-labelledby="github-connect-heading"
      >
        <div className="dialog-heading">
          <h2 id="github-connect-heading">Connect GitHub</h2>
          <button
            type="button"
            className="icon-button"
            aria-label="Close GitHub setup"
            onClick={() => setup.current?.close()}
          >
            <X size={20} />
          </button>
        </div>
        <p>
          Install your configured GitHub App on only the repositories you
          choose, then authorize it here. You must be an admin of each selected
          public repository.
        </p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void connect();
          }}
        >
          <label>
            Installation ID
            <input
              required
              inputMode="numeric"
              pattern="[0-9]+"
              value={installation}
              onChange={(e) => setInstallation(e.target.value)}
              placeholder="From the GitHub App installation URL"
            />
          </label>
          <label>
            Repositories
            <textarea
              required
              rows={3}
              value={slugs}
              onChange={(e) => setSlugs(e.target.value)}
              placeholder={
                "your-name/synthetic-repository\nUp to three owner/repository names"
              }
            />
          </label>
          <p className="fine">
            Keep every repository you want connected to this installation in the
            list above. Reauthorizing disconnects repositories left out.
          </p>
          <label>
            File or directory scope <span className="fine">optional</span>
            <input
              value={prefixes}
              onChange={(e) => setPrefixes(e.target.value)}
              placeholder="README.md, docs, src/example"
            />
          </label>
          <label>
            Component label <span className="fine">optional</span>
            <input
              maxLength={80}
              value={component}
              onChange={(e) => setComponent(e.target.value)}
              placeholder="Payments service"
            />
          </label>
          <label className="integration-consent">
            <input
              type="checkbox"
              required
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            <span>
              I authorize read-only sync of these public or synthetic
              development repositories. Imported sources stay private until I
              explicitly share them.
            </span>
          </label>
          <Button disabled={busy || !consent}>
            {busy ? (
              <LoaderCircle className="loading-icon" size={15} />
            ) : (
              <GitFork size={16} />
            )}
            Continue to GitHub
          </Button>
        </form>
      </dialog>
      <dialog
        className="integration-dialog"
        ref={disconnect}
        aria-labelledby="github-disconnect-heading"
        onCancel={() => setRemoving(null)}
      >
        <h2 id="github-disconnect-heading">Disconnect repository?</h2>
        <p>
          Imported evidence from <strong>{removing?.full_name}</strong> becomes
          inaccessible immediately. The worker removes retained originals and
          derived data asynchronously.
        </p>
        <div className="integration-dialog-actions">
          <Button
            type="button"
            variant="secondary"
            disabled={busy}
            onClick={() => setRemoving(null)}
          >
            Keep connected
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={busy}
            onClick={() => {
              if (removing) void change("disconnect", removing);
            }}
          >
            Disconnect
          </Button>
        </div>
      </dialog>
    </div>
  );
}
