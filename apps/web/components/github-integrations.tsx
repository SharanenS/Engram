"use client";
import {
  ArrowUpRight,
  FolderGit2,
  GitBranch,
  GitFork,
  Link2,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Unplug,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { githubAuthorizationURL } from "../lib/github";
import { Button } from "./ui/button";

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
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => {
      if (!document.hidden) void refresh();
    }, 30000);
    return () => clearInterval(timer);
  }, [refresh]);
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
  return (
    <div className="integration-page">
      <header className="integration-heading">
        <div>
          <p className="eyebrow">YOUR CONNECTED KNOWLEDGE</p>
          <h1>Integrations</h1>
          <p className="muted">
            Bring selected sources into your workspace, on your terms.
          </p>
        </div>
        <Button
          type="button"
          variant="ghost"
          onClick={() => void refresh()}
          disabled={!owner || busy}
        >
          <RefreshCw size={15} />
          Refresh
        </Button>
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
          Only the workspace owner can connect or manage GitHub repositories.
        </p>
      )}
      <section className="integration-provider">
        <div className="integration-provider-icon">
          <GitFork size={28} />
        </div>
        <div>
          <div className="integration-provider-title">
            <h2>GitHub</h2>
            <span className="integration-tag">READ ONLY</span>
          </div>
          <p>
            Files, commits, issues and pull-request evidence. Imported
            privately, with immutable revision context.
          </p>
        </div>
        <Button
          type="button"
          disabled={!owner || !enabled || busy}
          onClick={() => setup.current?.showModal()}
        >
          <Link2 size={15} />
          Connect repositories
        </Button>
      </section>
      {!enabled && owner && (
        <p className="fine integration-setup-hint">
          The GitHub App is not configured yet. Follow the Phase 09 setup guide
          before connecting. No GitHub password or personal access token is
          needed.
        </p>
      )}
      <div className="integration-trust">
        <ShieldCheck size={17} />
        <p>
          Only selected public or synthetic development repositories. Sync does
          not call AI; indexing remains an explicit action in Knowledge.
        </p>
      </div>
      <div className="integration-repositories">
        <div className="integration-list-heading">
          <h2>Connected repositories</h2>
          <span className="fine">
            {repos.filter((repo) => repo.active).length} active
          </span>
        </div>
        {!repos.length ? (
          <div className="integration-empty">
            <FolderGit2 size={30} strokeWidth={1.3} />
            <h3>A place for your repository knowledge</h3>
            <p>
              Connect a read-only GitHub App installation to start bringing
              selected evidence into Engram.
            </p>
          </div>
        ) : (
          repos.map((repo) => (
            <article className="integration-repository" key={repo.id}>
              <div className="integration-repository-main">
                <GitBranch size={20} />
                <div>
                  <a
                    href={`https://github.com/${repo.full_name}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {repo.full_name}
                    <ArrowUpRight size={13} />
                  </a>
                  <p>
                    {repo.prefixes.join(", ") || "All supported text paths"}
                    {repo.component ? ` · ${repo.component}` : ""}
                  </p>
                  <p>
                    {repo.sources} source records
                    {repo.last_commit
                      ? ` · ${repo.last_commit.slice(0, 8)}`
                      : ""}
                    {repo.last_synced_at
                      ? ` · Synced ${new Date(repo.last_synced_at).toLocaleString()}`
                      : ""}
                  </p>
                </div>
              </div>
              <div className="integration-repository-state">
                <span
                  className={`integration-status ${repo.active ? "" : "inactive"}`}
                >
                  {!repo.active
                    ? "Disconnected"
                    : !repo.access_current
                      ? "Access recheck needed"
                      : repo.sync_state || "Pending"}
                </span>
                {(repo.error_code || repo.reason) && (
                  <small>
                    {(repo.error_code || repo.reason)?.replaceAll("_", " ")}
                  </small>
                )}
              </div>
              <div className="integration-repository-actions">
                <Button
                  type="button"
                  variant="ghost"
                  disabled={busy || !repo.active}
                  onClick={() => void change("sync", repo)}
                >
                  <RefreshCw size={14} />
                  Sync
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={busy || !repo.active}
                  onClick={() => setRemoving(repo)}
                >
                  <Unplug size={14} />
                  Disconnect
                </Button>
              </div>
            </article>
          ))
        )}
      </div>
      <p className="fine integration-limits">
        Bounded sync: up to 20 supported text files per scope, recent
        issues/comments, and five commits/pull requests. No full-history or
        prevention-analysis claim.
      </p>
      <dialog
        className="integration-dialog"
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
