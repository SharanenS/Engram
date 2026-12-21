"use client";

import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  Clock3,
  GitBranch,
  Info,
  LoaderCircle,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import type { Ref } from "react";
import {
  type Assessment,
  type RiskJob,
  type RiskRecord,
  riskRevision,
  riskStates,
} from "../lib/prevention";
import { SourceDocumentButton } from "./source-document-button";
import { Button } from "./ui/button";

export const reviewNames: Record<string, string> = {
  UNREVIEWED: "Not reviewed",
  ACCEPT: "Accepted",
  INVESTIGATE: "Investigating",
  DISMISS: "Dismissed",
  VERIFIED: "Verified",
  REJECTED: "Rejected",
  INVALIDATED: "Evidence unavailable",
};
export const mechanismNames: Record<string, string> = {
  IDEMPOTENCY: "Duplicate request protection",
  BOUNDED_RETRIES: "Retry limits",
  TIMEOUT_OUTCOME: "Timeout recovery",
  TRANSACTION_ATOMICITY: "Atomic data changes",
};
export const outcomeHelp: Record<string, string> = {
  findings:
    "A possible repeated failure was found. Review the change and its historical evidence before deciding.",
  no_supported_findings:
    "This bounded check found no supported warning. It does not establish that the PR is safe.",
  insufficient_evidence:
    "No applicable history was available for this check. Review its evidence cutoff and source access.",
  conflicting_evidence:
    "Historical constraints or waivers disagree. Investigate the evidence before drawing a conclusion.",
  analysis_unavailable:
    "The selected changes could not be assessed within the check's limits. No safety conclusion is available.",
};
export const jobNames: Record<string, string> = {
  queued: "Queued",
  running: "In progress",
  quota_paused: "Waiting for capacity",
  success: "Completed",
  failed: "Could not finish",
  cancelled: "Cancelled",
};
const failureHelp: Record<string, string> = {
  provider_unavailable:
    "The source provider could not be reached. Check the connection before retrying.",
  quota_paused: "Waiting for available AI capacity. There is no paid fallback.",
  provider_quota:
    "The provider limit was reached. Wait for capacity before retrying.",
  disabled:
    "AI is disabled for this request. A model-free check may still be available.",
  privacy_blocked:
    "The source failed the approved-data check. Review its content.",
  input_limit:
    "The source exceeds the current check limits. Review or narrow its scope.",
  invalid_output:
    "The result could not be validated. An already-used AI request cannot be run again.",
  capacity_paused: "Paused to preserve workspace capacity.",
  attempts_exhausted:
    "The retry limit was reached. Inspect the original issue before requesting more work.",
  access_revoked:
    "Repository access changed. Review the connection in Integrations.",
  no_supported_record:
    "No supported historical record was extracted. Use a document with labeled Incident, Decision or Lesson fields.",
};
export function sourceTitle(name: string): string {
  const pull = name.match(/-pull-(\d+)\.md$/);
  return pull ? `Pull request #${pull[1]}` : name;
}
export function displayTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Time not recorded"
    : date.toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

export function RiskCheckCard({
  item,
  active,
  busy,
  onOpen,
}: {
  item: Assessment;
  active: boolean;
  busy: boolean;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      className={`risk-card risk-check-row${active ? " selected" : ""}`}
      disabled={busy}
      onClick={onOpen}
      title={item.name}
      aria-pressed={active}
    >
      <div className={`risk-row-icon outcome-${item.state}`}>
        {item.state === "findings" ? (
          <ShieldAlert size={18} />
        ) : (
          <GitBranch size={18} />
        )}
      </div>
      <div className="risk-row-content">
        <div className="risk-row-eyebrow">
          <span className={`risk-outcome outcome-${item.state}`}>
            {riskStates[item.state] || item.state}
          </span>
          {item.unread && <span className="risk-dot" title="Unread" />}
          {item.superseded && (
            <span className="risk-mini-tag">Earlier revision</span>
          )}
          {item.replay && <span className="risk-mini-tag">Replay</span>}
        </div>
        <h2>{item.findings[0]?.title || sourceTitle(item.name)}</h2>
        <p className="risk-row-context">
          {item.component || "Unmapped component"} <span>·</span>{" "}
          {sourceTitle(item.name)} <span>·</span> Version {item.number}
        </p>
        <div className="risk-row-meta">
          <span>
            {item.findings.length}{" "}
            {item.findings.length === 1 ? "finding" : "findings"}
          </span>
          <span
            className={`risk-review-label review-${item.review.toLowerCase()}`}
          >
            {reviewNames[item.review] || item.review}
          </span>
          {item.replay ? (
            <span>Knowledge cutoff: {displayTime(item.cutoff)}</span>
          ) : (
            <time dateTime={item.created_at}>
              {displayTime(item.created_at)}
            </time>
          )}
        </div>
      </div>
      <ChevronRight className="risk-row-chevron" size={16} aria-hidden="true" />
    </button>
  );
}

export function RiskHistoryCard({
  workspaceId,
  record,
  busy,
  onReview,
}: {
  workspaceId: string;
  record: RiskRecord;
  busy: boolean;
  onReview: (decision: string) => void;
}) {
  return (
    <article className="risk-history-card">
      <header>
        <span className="risk-history-icon">
          <BookOpen size={18} />
        </span>
        <div>
          <span className="risk-history-kind">
            {record.kind.charAt(0) + record.kind.slice(1).toLowerCase()}
          </span>
          <small>{record.component}</small>
        </div>
        <span
          className={`risk-review-badge review-${record.review.toLowerCase()}`}
        >
          {record.review === "VERIFIED" && <Check size={11} />}
          {reviewNames[record.review] || record.review}
        </span>
      </header>
      <h2>{record.title}</h2>
      <span className="risk-mechanism">
        {mechanismNames[record.mechanism] ||
          record.mechanism.replaceAll("_", " ")}
      </span>
      <p className="risk-history-constraint">{record.constraint_text}</p>
      <details className="risk-evidence-disclosure">
        <summary>
          Read the source evidence <ChevronRight size={13} />
        </summary>
        <pre>{record.quote}</pre>
      </details>
      <p className="risk-history-time">
        <Clock3 size={12} /> Known since{" "}
        <time dateTime={record.observed_at}>
          {displayTime(record.observed_at)}
        </time>
      </p>
      <footer>
        <SourceDocumentButton
          workspaceId={workspaceId}
          sourceId={record.source_id}
          versionId={record.version_id}
        >
          Open source · v{record.number} <ArrowUpRight size={12} />
        </SourceDocumentButton>
        <div>
          {record.review === "VERIFIED" && (
            <Button variant="secondary" disabled>
              <Check size={13} />
              Verified
            </Button>
          )}
          {record.review !== "VERIFIED" && (
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => onReview("VERIFIED")}
            >
              {record.review === "REJECTED" ? "Review again" : "Verify record"}
            </Button>
          )}
          {record.review !== "REJECTED" && (
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => onReview("REJECTED")}
            >
              Reject record
            </Button>
          )}
        </div>
      </footer>
    </article>
  );
}

export function RiskActivityRow({
  job,
  result,
  busy,
  onResult,
  onHistory,
  onRetry,
}: {
  job: RiskJob;
  result?: Assessment;
  busy: boolean;
  onResult: () => void;
  onHistory: () => void;
  onRetry: () => void;
}) {
  const complete = job.state === "success";
  const problem = ["failed", "quota_paused", "cancelled"].includes(job.state);
  return (
    <article className={`risk-activity-row job-${job.state}`}>
      <span className="risk-activity-icon">
        {job.state === "running" ? (
          <LoaderCircle size={17} className="spin" />
        ) : complete ? (
          <Check size={17} />
        ) : problem ? (
          <ShieldAlert size={17} />
        ) : (
          <Clock3 size={17} />
        )}
      </span>
      <div className="risk-activity-content">
        <div className="risk-activity-heading">
          <h3>
            {job.kind === "extract" ? "History import" : sourceTitle(job.name)}
          </h3>
          <span className={`risk-job-badge job-${job.state}`}>
            {jobNames[job.state] || job.state.replaceAll("_", " ")}
          </span>
        </div>
        <p>
          {job.kind === "extract" ? job.name : "Pull request check"}{" "}
          <span>·</span> {job.use_ai ? "AI requested" : "No AI requests"}
        </p>
        {result && (
          <p className={`risk-activity-result outcome-${result.state}`}>
            {riskStates[result.state]} <span>·</span> {result.findings.length}{" "}
            {result.findings.length === 1 ? "finding" : "findings"}
            {result.superseded ? " · Earlier revision" : ""}
            {result.replay ? " · Historical replay" : ""}
          </p>
        )}
        {!result && complete && !job.error_code && (
          <p className="risk-activity-explanation">
            {job.kind === "extract"
              ? "Import completed. Read and review the extracted records in Historical knowledge."
              : "Processing completed. The assessment may be outside the recent inbox or no longer accessible."}
          </p>
        )}
        {job.error_code && (
          <p className="risk-activity-explanation">
            {failureHelp[job.error_code] ||
              "The check could not finish. Inspect the source and connection before retrying."}
          </p>
        )}
        <time dateTime={job.created_at}>{displayTime(job.created_at)}</time>
      </div>
      <div className="risk-activity-actions">
        {result && (
          <Button variant="ghost" disabled={busy} onClick={onResult}>
            View result <ArrowRight size={13} />
          </Button>
        )}
        {complete && job.kind === "extract" && (
          <Button variant="ghost" disabled={busy} onClick={onHistory}>
            View knowledge <ArrowRight size={13} />
          </Button>
        )}
        {problem && job.error_code !== "attempts_exhausted" && (
          <Button variant="secondary" disabled={busy} onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    </article>
  );
}

export function RiskCheckDetail({
  workspaceId,
  item,
  busy,
  headingRef,
  onClose,
  onReview,
  onDiscuss,
}: {
  workspaceId: string;
  item: Assessment;
  busy: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
  onReview: (decision: string) => void;
  onDiscuss: () => void;
}) {
  return (
    <article
      className="risk-detail risk-result-panel"
      aria-labelledby="risk-result-heading"
    >
      <header className="risk-result-heading">
        <div>
          <span className={`risk-outcome outcome-${item.state}`}>
            {riskStates[item.state]}
          </span>
          <h2 id="risk-result-heading" tabIndex={-1} ref={headingRef}>
            {item.component || "PR assessment"}
          </h2>
          <p>
            {sourceTitle(item.name)} <span>·</span> Version {item.number}
          </p>
        </div>
        <Button variant="ghost" aria-label="Close check" onClick={onClose}>
          <X size={17} />
        </Button>
      </header>
      <div className="risk-result-context">
        <SourceDocumentButton
          workspaceId={workspaceId}
          sourceId={item.source_id}
          versionId={item.version_id}
        >
          Open PR evidence <ArrowUpRight size={12} />
        </SourceDocumentButton>
        <code title={item.revision}>
          Revision {item.revision.split(":")[1]?.slice(0, 8)}
        </code>
      </div>
      <div className="risk-cutoff">
        <Clock3 size={14} />
        <div>
          <strong>
            {item.replay
              ? "Historical replay cutoff"
              : "Knowledge available by"}
          </strong>
          <time dateTime={item.cutoff}>{displayTime(item.cutoff)}</time>
        </div>
      </div>
      {item.superseded && (
        <p className="risk-older-notice">
          A newer PR snapshot exists. This assessment and its review belong to
          the earlier revision shown here.
        </p>
      )}
      {item.state !== "findings" && (
        <div className={`risk-result-explainer outcome-${item.state}`}>
          <Info size={18} />
          <p>{outcomeHelp[item.state]}</p>
        </div>
      )}
      {item.findings.map((f, index) => (
        <section className="risk-finding" key={f.id}>
          <div className="risk-finding-heading">
            <span>Finding {index + 1}</span>
            <div className="risk-badges">
              <span
                className={`risk-severity severity-${f.severity.toLowerCase()}`}
              >
                {f.severity.charAt(0) + f.severity.slice(1).toLowerCase()}{" "}
                severity
              </span>
              <span title="Evidence strength is separate from how severe an outcome could be.">
                {f.strength} support
              </span>
            </div>
          </div>
          <h3>{f.title}</h3>
          <h4>Why this was flagged</h4>
          <p>{f.reason}</p>
          <h4>The changed code</h4>
          <p className="risk-meta">{f.file}</p>
          <pre>{f.change_quote}</pre>
          <details className="risk-evidence-disclosure">
            <summary>
              Historical evidence <ChevronRight size={13} />
            </summary>
            <p className="risk-meta">{f.record_name}</p>
            <blockquote>{f.record_quote}</blockquote>
            <SourceDocumentButton
              workspaceId={workspaceId}
              sourceId={f.record_source_id}
              versionId={f.record_version_id}
            >
              Open historical source <ArrowUpRight size={12} />
            </SourceDocumentButton>
          </details>
          <h4>Recommendation to review</h4>
          <p>{f.recommendation}</p>
        </section>
      ))}
      <div className="risk-decision">
        <div>
          <h3>Review decision</h3>
          <span
            className={`risk-review-badge review-${item.review.toLowerCase()}`}
          >
            {reviewNames[item.review] || item.review}
          </span>
        </div>
        <p>
          Record your judgment of this assessment. These actions do not approve,
          block or change the PR.
        </p>
        <div className="risk-decision-options">
          {[
            {
              value: "ACCEPT",
              title: "Accept assessment",
              help: "Agree with this assessment",
              Icon: Check,
            },
            {
              value: "INVESTIGATE",
              title: "Investigate",
              help: "Follow up on the evidence",
              Icon: Search,
            },
            {
              value: "DISMISS",
              title: "Dismiss",
              help: "Set this assessment aside",
              Icon: X,
            },
          ].map(({ value, title, help, Icon }) => (
            <Button
              key={value}
              variant="secondary"
              className="risk-decision-option"
              aria-pressed={item.review === value}
              disabled={busy}
              onClick={() => onReview(value)}
            >
              <span className="decision-option-icon">
                <Icon size={18} />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{help}</small>
              </span>
            </Button>
          ))}
        </div>
        <Button
          className="risk-discuss-link"
          variant="ghost"
          disabled={busy}
          onClick={onDiscuss}
        >
          Discuss in chat <ArrowUpRight size={13} />
        </Button>
      </div>
      {item.reviews.length > 0 && (
        <details className="risk-audit">
          <summary>Review history ({item.reviews.length})</summary>
          {item.reviews.map((r) => (
            <div className="risk-audit-entry" key={r.id}>
              <span>{reviewNames[r.decision] || r.decision}</span>
              <time dateTime={r.created_at}>{displayTime(r.created_at)}</time>
              <p>{r.reason}</p>
            </div>
          ))}
        </details>
      )}
      <details className="risk-scope-details">
        <summary>Check scope and limitations</summary>
        <p>{item.limitations}</p>
        <p className="risk-meta">
          {riskRevision(item.revision)} · {item.method}
        </p>
        <SourceDocumentButton
          workspaceId={workspaceId}
          sourceId={item.source_id}
          versionId={item.version_id}
        >
          {item.name}
        </SourceDocumentButton>
      </details>
    </article>
  );
}
