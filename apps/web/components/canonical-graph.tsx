"use client";
import { useCallback, useEffect, useState } from "react";
import { graph } from "../lib/graph";
import { rag } from "../lib/rag";
import { Button } from "./ui/button";

export function GraphExtraction({
  workspaceId,
  sourceId,
  canManage,
}: {
  workspaceId: string;
  sourceId: string;
  canManage: boolean;
}) {
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [jobs, setJobs] = useState<{ state: string; count: number }[]>([]);
  const refresh = useCallback(async () => {
    try {
      const value = await graph("status", {
        workspace_id: workspaceId,
        source_id: sourceId,
      });
      setJobs(value.jobs);
    } catch {
      setMessage("Graph status unavailable. Check your session and setup.");
    }
  }, [workspaceId, sourceId]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const pending = jobs.some((j) =>
    ["queued", "running", "quota_paused"].includes(j.state),
  );
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 15000);
    return () => clearInterval(timer);
  }, [pending, refresh]);
  return (
    <section className="index-panel">
      <h3>Knowledge extraction</h3>
      <p className="fine">
        Evidence-backed entities and relationships. AI-extracted facts start
        unreviewed. This is separate from search indexing.
      </p>
      <p className="fine" role="status">
        {jobs.length
          ? jobs
              .map((j) => `${j.count} ${j.state.replaceAll("_", " ")}`)
              .join(" · ")
          : "Not requested"}
      </p>
      {canManage && (
        <>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={approved}
              disabled={busy || pending}
              onChange={(e) => setApproved(e.target.checked)}
            />
            I approve sending this public, licensed or synthetic source to
            Gemini for knowledge extraction. It contains no confidential
            information or credentials.
          </label>
          <Button
            variant="secondary"
            disabled={
              !approved ||
              busy ||
              pending ||
              (jobs.length > 0 && jobs.every((j) => j.state === "success"))
            }
            onClick={async () => {
              setBusy(true);
              try {
                const result = await graph("extract", {
                  workspace_id: workspaceId,
                  source_id: sourceId,
                  development_data: true,
                });
                setMessage(
                  result.state === "queued"
                    ? "Extraction requested. The worker may wait for quota or recent chat activity."
                    : "Extraction is disabled or capacity is paused. Check the Phase 06 setup.",
                );
                await refresh();
              } catch (e) {
                setMessage(
                  e instanceof Error ? e.message : "Extraction unavailable.",
                );
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Requesting…" : "Extract knowledge"}
          </Button>
        </>
      )}
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
    </section>
  );
}

type Fact = {
  id: string;
  source_name: string;
  subject_name: string;
  subject_kind: string;
  object_name: string | null;
  predicate: string | null;
  quote: string;
  origin: string;
  review: string;
  version_id: string;
  ordinal: number;
  sha256: string;
  can_manage: boolean;
  projection_state: string;
};
export function CanonicalGraph({ workspaceId }: { workspaceId: string }) {
  const [facts, setFacts] = useState<Fact[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const [end, setEnd] = useState(false);
  const refresh = useCallback(async () => {
    try {
      setFacts(await graph("list", { workspace_id: workspaceId }));
      setEnd(false);
      setEvidence("");
      setError("");
    } catch (e) {
      setFacts([]);
      setEvidence("");
      setError(e instanceof Error ? e.message : "Graph unavailable.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);
  useEffect(() => {
    void refresh();
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [refresh]);
  return (
    <div className="section-page">
      <p className="eyebrow">CANONICAL KNOWLEDGE</p>
      <h1>Knowledge graph</h1>
      <p className="muted">
        Inspect extracted facts and evidence. Interactive exploration arrives in
        Phase 07.
      </p>
      <p className="notice">
        AI extraction is not human verification. A source quote proves origin,
        not that a relationship is correct. Review the original context.
      </p>
      <Button variant="ghost" onClick={() => void refresh()}>
        Refresh facts
      </Button>
      {loading && <p role="status">Loading authorized facts…</p>}
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {!loading && !facts.length && !error && (
        <div className="empty-state">
          <h2>No extracted knowledge yet</h2>
          <p>
            Open a parsed document in Knowledge and explicitly request
            extraction.
          </p>
        </div>
      )}
      {facts.map((f) => (
        <section key={f.id} className="panel graph-fact">
          <p className="eyebrow">
            {f.subject_kind} · {f.review} · {f.origin}
          </p>
          <h2>
            {f.subject_name}
            {f.predicate
              ? ` ${f.predicate.replaceAll("_", " ").toLowerCase()} ${f.object_name}`
              : ""}
          </h2>
          <p className="fine">
            {f.source_name} · Projection: {f.projection_state || "pending"}
          </p>
          <blockquote>{f.quote}</blockquote>
          <Button
            variant="ghost"
            onClick={async () => {
              try {
                const current = await rag("evidence", {
                  workspace_id: workspaceId,
                  references: [
                    {
                      version_id: f.version_id,
                      ordinal: f.ordinal,
                      sha256: f.sha256,
                    },
                  ],
                });
                if (current.length !== 1)
                  throw new Error("Evidence no longer accessible.");
                setEvidence(current[0].text);
              } catch {
                setFacts([]);
                setEvidence("");
                setError("Evidence access changed. Refresh your workspace.");
              }
            }}
          >
            Inspect source context
          </Button>
          {f.can_manage && (
            <form
              className="graph-review"
              onSubmit={async (e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                setBusy(true);
                try {
                  await graph("review", {
                    workspace_id: workspaceId,
                    fact_id: f.id,
                    review: data.get("review"),
                    reason: data.get("reason"),
                  });
                  await refresh();
                } catch (e) {
                  setError(e instanceof Error ? e.message : "Review failed.");
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label>
                Review decision
                <select name="review" defaultValue={f.review}>
                  <option value="UNREVIEWED">Unreviewed</option>
                  <option value="VERIFIED">Verified by me</option>
                  <option value="REJECTED">Rejected</option>
                </select>
              </label>
              <label>
                Reason
                <input
                  name="reason"
                  required
                  minLength={3}
                  maxLength={500}
                  placeholder="Explain your evidence-based review"
                />
              </label>
              <Button disabled={busy}>Save review</Button>
            </form>
          )}
        </section>
      ))}
      {facts.length > 0 && facts.length % 100 === 0 && !end && (
        <Button
          variant="ghost"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              const next = await graph("list", {
                workspace_id: workspaceId,
                cursor: facts.at(-1)?.id,
              });
              setFacts((current) => [...current, ...next]);
              if (!next.length) setEnd(true);
            } catch {
              setFacts([]);
              setError("Source access changed. Refresh facts.");
            } finally {
              setBusy(false);
            }
          }}
        >
          Load more facts
        </Button>
      )}
      {evidence && (
        <section className="panel">
          <h2>Current source context</h2>
          <p style={{ whiteSpace: "pre-wrap" }}>{evidence}</p>
          <Button variant="ghost" onClick={() => setEvidence("")}>
            Close context
          </Button>
        </section>
      )}
    </div>
  );
}
