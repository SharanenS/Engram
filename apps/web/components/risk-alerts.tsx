"use client";

import {
  ArrowUpRight,
  Bell,
  Check,
  Clock3,
  RefreshCw,
  Settings2,
  ShieldAlert,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  type Assessment,
  prevention,
  type RiskJob,
  type RiskRecord,
  type RiskSource,
  riskDraft,
  riskRevision,
  riskStates,
} from "../lib/prevention";
import { sourceVersionLink } from "../lib/source-preview";
import { Button } from "./ui/button";

type Policy = {
  enabled: boolean;
  automatic: boolean;
  allow_ai: boolean;
  ai_available: boolean;
};
type Review = { id: string; record: boolean; decision: string };

export function RiskAlerts({
  workspaceId,
  owner,
}: {
  workspaceId: string;
  owner: boolean;
}) {
  const router = useRouter();
  const [items, setItems] = useState<Assessment[]>([]);
  const [records, setRecords] = useState<RiskRecord[]>([]);
  const [jobs, setJobs] = useState<RiskJob[]>([]);
  const [sources, setSources] = useState<RiskSource[]>([]);
  const [policy, setPolicy] = useState<Policy>({
    enabled: false,
    automatic: false,
    allow_ai: false,
    ai_available: false,
  });
  const [policyDraft, setPolicyDraft] = useState<Policy>(policy);
  const [tab, setTab] = useState("inbox");
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState<Assessment | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [review, setReview] = useState<Review | null>(null);
  const [reason, setReason] = useState("");
  const [kind, setKind] = useState("analyze");
  const [source, setSource] = useState("");
  const [consent, setConsent] = useState(false);
  const [ai, setAi] = useState(false);
  const [cutoff, setCutoff] = useState("");
  const settingsDialog = useRef<HTMLDialogElement>(null);
  const reviewDialog = useRef<HTMLDialogElement>(null);
  const requestDialog = useRef<HTMLDialogElement>(null);
  const ticket = useRef(0);
  const openAssessment = useRef("");
  useEffect(() => {
    openAssessment.current = selected?.id || "";
  }, [selected?.id]);
  const load = useCallback(async () => {
    const current = ++ticket.current;
    const scope = { workspace_id: workspaceId };
    const openId = openAssessment.current;
    const values = await Promise.all([
      prevention("list", { ...scope, filter }),
      prevention("records", scope),
      prevention("jobs", scope),
      prevention("sources", scope),
      prevention("policy", scope),
      openId
        ? prevention("detail", { ...scope, assessment_id: openId }).catch(
            () => null,
          )
        : Promise.resolve(null),
    ]);
    if (current !== ticket.current) return;
    setItems(values[0]);
    setRecords(values[1]);
    setJobs(values[2]);
    setSources(values[3]);
    setPolicy(values[4]);
    setSelected((previous) =>
      previous
        ? values[0].find((item: Assessment) => item.id === previous.id) ||
          (values[5]?.id === previous.id ? values[5] : null)
        : null,
    );
  }, [workspaceId, filter]);
  useEffect(() => {
    setSelected(null);
    setError("");
    void load().catch(() => {
      setItems([]);
      setRecords([]);
      setJobs([]);
      setSources([]);
      setError("Risk Alerts is unavailable. Check the API and Phase 10 setup.");
    });
    return () => {
      ticket.current++;
    };
  }, [load]);

  useEffect(() => {
    const refresh = () => {
      if (
        document.visibilityState !== "visible" ||
        settingsDialog.current?.open ||
        reviewDialog.current?.open ||
        requestDialog.current?.open
      )
        return;
      void load().catch(() => {
        setItems([]);
        setSelected(null);
        setRecords([]);
        setJobs([]);
        setSources([]);
        setError(
          "Access could not be rechecked. Refresh after checking your session and services.",
        );
      });
    };
    const timer = setInterval(refresh, 60000);
    window.addEventListener("focus", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [load]);

  async function act(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await work();
    } catch (e) {
      setSelected(null);
      setError(e instanceof Error ? e.message : "Request unavailable.");
    } finally {
      setBusy(false);
    }
  }
  function startReview(id: string, record: boolean, decision: string) {
    setReason("");
    setReview({ id, record, decision });
    reviewDialog.current?.showModal();
  }
  async function open(item: Assessment) {
    const fresh: Assessment = await prevention("detail", {
      workspace_id: workspaceId,
      assessment_id: item.id,
    });
    setSelected(fresh);
    await prevention("read", {
      workspace_id: workspaceId,
      assessment_id: item.id,
    });
    setItems((previous) =>
      previous.map((a) => (a.id === item.id ? { ...a, unread: false } : a)),
    );
  }
  function discuss(item: Assessment) {
    try {
      sessionStorage.setItem(
        `engram.risk-draft:${workspaceId}`,
        JSON.stringify({
          question: riskDraft(item),
          source_ids: [
            ...new Set([
              item.source_id,
              ...item.findings.map((f) => f.record_source_id),
            ]),
          ],
        }),
      );
      router.push("/app");
    } catch {
      setError(
        "Could not prepare the chat draft. Open AI Assistant and reference this finding.",
      );
    }
  }
  const available = sources.filter((s) =>
    kind === "analyze" ? s.github_kind === "pull" : s.github_kind !== "pull",
  );
  return (
    <section className="risk-page">
      <header className="risk-page-heading">
        <div>
          <p className="eyebrow">PREVENTION ENGINE</p>
          <h1>Risk Alerts</h1>
          <p>Learn from earlier failures. Review what could happen again.</p>
        </div>
        <div className="risk-actions">
          <Button
            variant="ghost"
            disabled={busy}
            onClick={() => void act(load)}
          >
            <RefreshCw size={15} /> Refresh
          </Button>
          {owner && (
            <Button
              variant="ghost"
              onClick={() => {
                setError("");
                setPolicyDraft({ ...policy });
                settingsDialog.current?.showModal();
              }}
              aria-label="Prevention settings"
            >
              <Settings2 size={18} />
            </Button>
          )}
          <Button
            disabled={busy || !policy.enabled}
            onClick={() => {
              setSource("");
              setConsent(false);
              setAi(false);
              setCutoff("");
              requestDialog.current?.showModal();
            }}
          >
            New check
          </Button>
        </div>
      </header>
      {error &&
        !settingsDialog.current?.open &&
        !reviewDialog.current?.open &&
        !requestDialog.current?.open && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {!policy.enabled && (
        <div className="risk-callout">
          <ShieldAlert size={20} />
          <div>
            <strong>Prevention is paused</strong>
            <p>
              {owner
                ? "Enable this workspace in settings, then import a documented incident or decision before checking a new PR."
                : "Ask the workspace owner to enable prevention."}
            </p>
          </div>
        </div>
      )}
      <nav className="risk-tabs" aria-label="Prevention views">
        {[
          ["inbox", "Inbox"],
          ["records", "Historical knowledge"],
          ["jobs", "Activity"],
        ].map(([key, label]) => (
          <button
            type="button"
            key={key}
            aria-pressed={tab === key}
            onClick={() => {
              setTab(key);
              setSelected(null);
            }}
          >
            {label}
            {key === "inbox" && items.some((a) => a.unread) && (
              <span className="risk-dot" />
            )}
          </button>
        ))}
      </nav>
      {tab === "inbox" && (
        <>
          <div className="risk-filter">
            <span>{items.length} recent checks</span>
            <label>
              Show{" "}
              <select
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              >
                <option value="all">All checks</option>
                <option value="unread">Unread</option>
                <option value="reviewed">Reviewed</option>
              </select>
            </label>
          </div>
          <div className={`risk-layout${selected ? " has-detail" : ""}`}>
            <div className="risk-list">
              {items.length === 0 && (
                <div className="risk-empty">
                  <Bell size={27} />
                  <h2>No checks in this view</h2>
                  <p>
                    Checks appear after an authorized PR sync or an explicit
                    request. An empty inbox does not mean changes are safe.
                  </p>
                </div>
              )}
              {items.map((item) => (
                <button
                  type="button"
                  className={`risk-card${selected?.id === item.id ? " selected" : ""}`}
                  key={item.id}
                  disabled={busy}
                  onClick={() => void act(() => open(item))}
                >
                  <div className="risk-card-top">
                    <span className="risk-status">
                      {riskStates[item.state] || item.state}
                    </span>
                    {item.unread && (
                      <span className="risk-dot" title="Unread" />
                    )}
                    <small>{item.review.replaceAll("_", " ")}</small>
                  </div>
                  <h2>{item.component || item.name}</h2>
                  <p>{item.findings[0]?.title || item.name}</p>
                  <code>{riskRevision(item.revision)}</code>
                  <small>
                    {item.superseded ? "Superseded revision · " : ""}
                    {item.replay ? "Historical replay · " : ""}
                    {item.findings.length} findings
                  </small>
                </button>
              ))}
            </div>
            {selected && (
              <article className="risk-detail">
                <div className="risk-detail-top">
                  <div>
                    <span className="eyebrow">
                      {riskStates[selected.state]}
                    </span>
                    <h2>{selected.component || "PR check"}</h2>
                  </div>
                  <Button
                    variant="ghost"
                    onClick={() => setSelected(null)}
                    aria-label="Close check"
                  >
                    <X size={18} />
                  </Button>
                </div>
                <a
                  href={sourceVersionLink(
                    selected.source_id,
                    selected.version_id,
                  )}
                >
                  {selected.name} <ArrowUpRight size={13} />
                </a>
                <p className="risk-meta">
                  {riskRevision(selected.revision)} · Version {selected.number}
                  <br />
                  <Clock3 size={12} /> Evidence available by{" "}
                  {new Date(selected.cutoff).toLocaleString()} ·{" "}
                  {selected.method}
                </p>
                {selected.superseded && (
                  <p className="notice">
                    A newer PR snapshot exists. This check describes the
                    revision above.
                  </p>
                )}
                {selected.findings.map((f) => (
                  <section className="risk-finding" key={f.id}>
                    <div className="risk-badges">
                      <span
                        className={`risk-severity severity-${f.severity.toLowerCase()}`}
                      >
                        {f.severity} severity
                      </span>
                      <span>{f.strength} support</span>
                    </div>
                    <h3>{f.title}</h3>
                    <p>{f.reason}</p>
                    <p className="risk-meta">Changed file · {f.file}</p>
                    <pre>{f.change_quote}</pre>
                    <details>
                      <summary>Historical evidence · {f.record_name}</summary>
                      <blockquote>{f.record_quote}</blockquote>
                      <a
                        href={sourceVersionLink(
                          f.record_source_id,
                          f.record_version_id,
                        )}
                      >
                        Open exact source version <ArrowUpRight size={13} />
                      </a>
                    </details>
                    <h4>Recommendation to review</h4>
                    <p>{f.recommendation}</p>
                  </section>
                ))}
                <p className="risk-limitations">{selected.limitations}</p>
                <div className="risk-actions">
                  {["ACCEPT", "INVESTIGATE", "DISMISS"].map((value) => (
                    <Button
                      key={value}
                      variant={
                        value === "INVESTIGATE" ? "default" : "secondary"
                      }
                      disabled={busy}
                      onClick={() => startReview(selected.id, false, value)}
                    >
                      {value.charAt(0) + value.slice(1).toLowerCase()}
                    </Button>
                  ))}
                  <Button
                    variant="ghost"
                    onClick={() =>
                      void act(async () => {
                        const fresh: Assessment = await prevention("detail", {
                          workspace_id: workspaceId,
                          assessment_id: selected.id,
                        });
                        discuss(fresh);
                      })
                    }
                  >
                    Discuss in chat
                  </Button>
                </div>
                {selected.reviews.length > 0 && (
                  <details className="risk-audit">
                    <summary>
                      Review history ({selected.reviews.length})
                    </summary>
                    {selected.reviews.map((r) => (
                      <p key={r.id}>
                        <strong>{r.decision}</strong> ·{" "}
                        {new Date(r.created_at).toLocaleString()}
                        <br />
                        {r.reason}
                      </p>
                    ))}
                  </details>
                )}
              </article>
            )}
          </div>
        </>
      )}
      {tab === "records" && (
        <div className="risk-records">
          <p className="risk-meta">
            Documented mechanisms and constraints. Extracted records start
            unreviewed; feedback on a chat answer does not verify them.
          </p>
          {records.length === 0 && (
            <div className="risk-empty">
              <h2>No historical knowledge yet</h2>
              <p>
                Upload a synthetic incident or decision in Knowledge, then
                choose New check → Import history.
              </p>
            </div>
          )}
          {records.map((record) => (
            <article className="risk-record" key={record.id}>
              <div className="risk-card-top">
                <span>
                  {record.kind} · {record.component}
                </span>
                <small>{record.review}</small>
              </div>
              <h2>{record.title}</h2>
              <p className="risk-meta">
                {record.mechanism.replaceAll("_", " ")} · Observed{" "}
                {new Date(record.observed_at).toLocaleString()}
              </p>
              <details>
                <summary>Source evidence</summary>
                <pre>{record.quote}</pre>
              </details>
              <div className="risk-actions">
                <a
                  href={sourceVersionLink(record.source_id, record.version_id)}
                >
                  Open source <ArrowUpRight size={13} />
                </a>
                <Button
                  variant="ghost"
                  disabled={busy}
                  onClick={() => startReview(record.id, true, "VERIFIED")}
                >
                  <Check size={14} /> Verify record
                </Button>
                <Button
                  variant="ghost"
                  disabled={busy}
                  onClick={() => startReview(record.id, true, "REJECTED")}
                >
                  Reject
                </Button>
              </div>
            </article>
          ))}
        </div>
      )}
      {tab === "jobs" && (
        <div className="risk-records">
          <p className="risk-meta">
            Bounded jobs. Model calls require explicit opt-in; unavailable
            checks make no safety claim.
          </p>
          {jobs.length === 0 && (
            <div className="risk-empty">No recent activity.</div>
          )}
          {jobs.map((job) => (
            <article className="risk-job" key={job.id}>
              <div>
                <strong>{job.name}</strong>
                <p>
                  {job.kind === "extract"
                    ? "Historical extraction"
                    : "PR assessment"}{" "}
                  · {job.use_ai ? "Opt-in AI" : "Model-free"}
                </p>
              </div>
              <span>
                {job.state.replaceAll("_", " ")}
                {job.error_code && (
                  <small>{job.error_code.replaceAll("_", " ")}</small>
                )}
              </span>
              {["failed", "quota_paused", "cancelled"].includes(job.state) && (
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() =>
                    void act(async () => {
                      await prevention("retry", {
                        workspace_id: workspaceId,
                        job_id: job.id,
                      });
                      await load();
                      setNotice("Retry queued. Existing limits still apply.");
                    })
                  }
                >
                  Retry
                </Button>
              )}
            </article>
          ))}
        </div>
      )}
      <footer className="risk-footer">
        Findings require human judgment. No finding is a safety guarantee.
        Engram never changes, approves or blocks a PR.
      </footer>

      <dialog
        ref={settingsDialog}
        className="integration-dialog risk-dialog"
        aria-labelledby="risk-settings-title"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void act(async () => {
              await prevention("policy", {
                workspace_id: workspaceId,
                enabled: policyDraft.enabled,
                automatic: policyDraft.automatic,
                use_ai: policyDraft.allow_ai,
              });
              settingsDialog.current?.close();
              await load();
              setNotice("Workspace prevention settings saved.");
            });
          }}
        >
          <header>
            <h2 id="risk-settings-title">Prevention settings</h2>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                settingsDialog.current?.close();
                setError("");
              }}
              aria-label="Close settings"
            >
              <X size={18} />
            </Button>
          </header>
          <label>
            <input
              type="checkbox"
              checked={policyDraft.enabled}
              onChange={(e) =>
                setPolicyDraft({ ...policyDraft, enabled: e.target.checked })
              }
            />{" "}
            Enable this workspace
          </label>
          <label>
            <input
              type="checkbox"
              checked={policyDraft.automatic}
              onChange={(e) =>
                setPolicyDraft({ ...policyDraft, automatic: e.target.checked })
              }
            />{" "}
            Check new PR snapshots automatically
          </label>
          <p>
            Automatic checks are model-free and use existing authorized public
            or synthetic sources.
          </p>
          <label>
            <input
              type="checkbox"
              checked={policyDraft.allow_ai}
              disabled={!policyDraft.ai_available && !policyDraft.allow_ai}
              onChange={(e) =>
                setPolicyDraft({ ...policyDraft, allow_ai: e.target.checked })
              }
            />{" "}
            Permit explicitly requested AI checks
          </label>
          <p>
            AI remains off unless server configuration and each request also
            allow it. Existing shared quotas are unchanged.
          </p>
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <div className="integration-dialog-actions">
            <Button disabled={busy}>Save settings</Button>
          </div>
        </form>
      </dialog>
      <dialog
        ref={reviewDialog}
        className="integration-dialog risk-dialog"
        aria-labelledby="risk-review-title"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!review || !reason.trim()) return;
            void act(async () => {
              await prevention(review.record ? "record_review" : "review", {
                workspace_id: workspaceId,
                [review.record ? "record_id" : "assessment_id"]: review.id,
                review: review.decision,
                reason: reason.trim(),
              });
              reviewDialog.current?.close();
              await load();
              setNotice("Review saved in the audit history.");
            });
          }}
        >
          <header>
            <h2 id="risk-review-title">
              {review?.decision.replaceAll("_", " ")}
            </h2>
            <Button
              type="button"
              variant="ghost"
              onClick={() => reviewDialog.current?.close()}
              aria-label="Close review"
            >
              <X size={18} />
            </Button>
          </header>
          <label htmlFor="risk-review-reason">Reason</label>
          <textarea
            id="risk-review-reason"
            autoFocus
            required
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="What did you verify or decide?"
          />
          <p>
            {review?.record
              ? "Review applies to this record and source version only."
              : "Review records your judgment. It makes no changes to GitHub."}
          </p>
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <div className="integration-dialog-actions">
            <Button disabled={busy || !reason.trim()}>Save review</Button>
          </div>
        </form>
      </dialog>
      <dialog
        ref={requestDialog}
        className="integration-dialog risk-dialog"
        aria-labelledby="risk-request-title"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const chosen = available.find((s) => s.id === source);
            if (!chosen || !consent) return;
            if (
              kind === "analyze" &&
              cutoff &&
              chosen.pr_time &&
              new Date(cutoff).getTime() > new Date(chosen.pr_time).getTime()
            ) {
              setError(
                "Historical cutoff must be at or before the PR update time.",
              );
              return;
            }
            void act(async () => {
              await prevention(kind, {
                workspace_id: workspaceId,
                source_id: chosen.id,
                version_id: chosen.version_id,
                development_data: true,
                use_ai: ai,
                ...(cutoff && kind === "analyze"
                  ? { replay: true, cutoff: new Date(cutoff).toISOString() }
                  : {}),
              });
              requestDialog.current?.close();
              await load();
              setTab("jobs");
              setNotice(
                "Request recorded. The worker processes it once; activity shows its outcome.",
              );
            });
          }}
        >
          <header>
            <h2 id="risk-request-title">New check</h2>
            <Button
              type="button"
              variant="ghost"
              onClick={() => requestDialog.current?.close()}
              aria-label="Close request"
            >
              <X size={18} />
            </Button>
          </header>
          <label htmlFor="risk-kind">Action</label>
          <select
            id="risk-kind"
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setSource("");
              setCutoff("");
            }}
          >
            <option value="analyze">Check a PR</option>
            <option value="extract">Import history</option>
          </select>
          <label htmlFor="risk-source">Source</label>
          <select
            id="risk-source"
            required
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            <option value="">Choose an authorized source</option>
            {available.map((s) => (
              <option value={s.id} key={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <p>
            {kind === "extract"
              ? "Model-free import reads explicit Incident, Decision or Lesson blocks using the documented template. Other prose needs opt-in extraction."
              : "Uses the immutable PR revision. Only historical knowledge observed before its update time can contribute."}
          </p>
          {kind === "analyze" && (
            <details>
              <summary>Historical replay</summary>
              <label htmlFor="risk-cutoff">
                Earlier evidence cutoff (optional)
              </label>
              <input
                type="datetime-local"
                id="risk-cutoff"
                value={cutoff}
                onChange={(e) => setCutoff(e.target.value)}
              />
              <p>
                Use a time at or before the PR update. Later-learned knowledge
                is excluded.
              </p>
            </details>
          )}
          <label className="integration-consent">
            <input
              type="checkbox"
              required
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />{" "}
            These sources contain only approved public, licensed or synthetic
            development data.
          </label>
          {policy.allow_ai && policy.ai_available && (
            <label className="integration-consent">
              <input
                type="checkbox"
                checked={ai}
                onChange={(e) => setAi(e.target.checked)}
              />{" "}
              Send the bounded source evidence to Gemini's free service for this
              request. Shared quotas apply.
            </label>
          )}
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <div className="integration-dialog-actions">
            <Button disabled={busy || !source || !consent}>
              {ai ? "Queue AI check" : "Queue model-free check"}
            </Button>
          </div>
        </form>
      </dialog>
    </section>
  );
}
