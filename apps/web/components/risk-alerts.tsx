"use client";

import {
  Activity,
  Bell,
  BookOpen,
  Check,
  Clock3,
  GitBranch,
  Plus,
  RefreshCw,
  Search,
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
} from "../lib/prevention";
import { GitHubAccessNotice } from "./github-access-notice";
import {
  jobNames,
  mechanismNames,
  RiskActivityRow,
  RiskCheckCard,
  RiskCheckDetail,
  RiskHistoryCard,
  sourceTitle,
} from "./risk-alert-cards";
import { Button } from "./ui/button";
import { ListPager } from "./ui/list-pager";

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
  const [query, setQuery] = useState("");
  const [recordFilter, setRecordFilter] = useState("all");
  const [jobFilter, setJobFilter] = useState("all");
  const [showOlder, setShowOlder] = useState(false);
  const [listPage, setListPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const listView = JSON.stringify([
    query,
    filter,
    recordFilter,
    jobFilter,
    showOlder,
    tab,
    pageSize,
  ]);
  const previousView = useRef(listView);
  useEffect(() => {
    if (previousView.current !== listView) {
      previousView.current = listView;
      setListPage(0);
    }
  }, [listView]);
  const [loading, setLoading] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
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
      prevention("list", scope),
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
    setItems(
      [...values[0]].sort(
        (a: Assessment, b: Assessment) =>
          Date.parse(b.created_at) - Date.parse(a.created_at),
      ),
    );
    setRecords(
      [...values[1]].sort(
        (a: RiskRecord, b: RiskRecord) =>
          Date.parse(b.observed_at) - Date.parse(a.observed_at),
      ),
    );
    setJobs(
      [...values[2]].sort(
        (a: RiskJob, b: RiskJob) =>
          Date.parse(b.created_at) - Date.parse(a.created_at),
      ),
    );
    setSources(values[3]);
    setPolicy(values[4]);
    setLoading(false);
    setUpdatedAt(new Date());
    setSelected((previous) =>
      previous
        ? values[0].find((item: Assessment) => item.id === previous.id) ||
          (values[5]?.id === previous.id ? values[5] : null)
        : null,
    );
  }, [workspaceId]);
  useEffect(() => {
    setSelected(null);
    setError("");
    void load().catch(() => {
      setItems([]);
      setRecords([]);
      setJobs([]);
      setSources([]);
      setLoading(false);
      setError(
        "Risk Alerts could not load. Check your connection and sign-in, then refresh.",
      );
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
    requestAnimationFrame(() => {
      detailHeading.current?.focus({ preventScroll: true });
      if (window.matchMedia("(max-width: 1000px)").matches)
        detailHeading.current?.scrollIntoView({
          block: "start",
          behavior: "auto",
        });
    });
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
  function prepareCheck(nextKind = "analyze") {
    if (busy || !policy.enabled) return;
    setKind(nextKind);
    setSource("");
    setConsent(false);
    setAi(false);
    setCutoff("");
    setError("");
    requestDialog.current?.showModal();
  }
  function changeTab(next: string) {
    setTab(next);
    setQuery("");
    setSelected(null);
  }
  const available = sources.filter((s) =>
    kind === "analyze" ? s.github_kind === "pull" : s.github_kind !== "pull",
  );
  const recent = items.filter((item) => !item.superseded);
  const pendingReview = recent.filter(
    (item) => item.state === "findings" && item.review === "UNREVIEWED",
  ).length;
  const verifiedRecords = records.filter(
    (record) => record.review === "VERIFIED",
  ).length;
  const activeJobs = jobs.filter((job) =>
    ["queued", "running"].includes(job.state),
  ).length;
  const searchText = (value: string) =>
    value
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  const normalizedQuery = searchText(query);
  const sourceWords = (name: string) =>
    `${sourceTitle(name)} ${sourceTitle(name).replace("Pull request", "PR")} ${sourceTitle(name).replace("Pull request #", "PR")}`;
  const matches = (...values: string[]) =>
    searchText(values.join(" ")).includes(normalizedQuery);
  const visibleChecks = items.filter(
    (item) =>
      (showOlder || !item.superseded) &&
      (filter === "all" ||
        (filter === "attention" &&
          item.state === "findings" &&
          item.review === "UNREVIEWED") ||
        (filter === "findings" && item.state === "findings") ||
        (filter === "evidence" &&
          [
            "insufficient_evidence",
            "conflicting_evidence",
            "analysis_unavailable",
          ].includes(item.state)) ||
        (filter === "no_supported_findings" && item.state === filter) ||
        (filter === "unread" && item.unread) ||
        (filter === "reviewed" && item.review !== "UNREVIEWED")) &&
      matches(
        item.name,
        sourceWords(item.name),
        item.component,
        ...item.findings.map((f) => `${f.title} ${f.file}`),
      ),
  );
  const visibleRecords = records.filter(
    (record) =>
      (recordFilter === "all" || record.review === recordFilter) &&
      matches(
        record.name,
        record.title,
        record.component,
        record.mechanism,
        mechanismNames[record.mechanism] || record.mechanism,
        record.constraint_text,
      ),
  );
  const visibleJobs = jobs.filter(
    (job) =>
      (jobFilter === "all" ||
        (jobFilter === "active" && ["queued", "running"].includes(job.state)) ||
        (jobFilter === "completed" && job.state === "success") ||
        (jobFilter === "attention" &&
          ["failed", "quota_paused", "cancelled"].includes(job.state))) &&
      matches(
        job.name,
        sourceWords(job.name),
        jobNames[job.state] || job.state,
        job.kind === "extract" ? "History import" : "Pull request check",
        job.state,
      ),
  );
  const resultByJob = new Map(items.map((item) => [item.job_id, item]));
  const visibleCount =
    tab === "inbox"
      ? visibleChecks.length
      : tab === "records"
        ? visibleRecords.length
        : visibleJobs.length;
  const totalCount =
    tab === "inbox"
      ? items.length
      : tab === "records"
        ? records.length
        : jobs.length;
  const safePage = Math.min(
    listPage,
    Math.max(0, Math.ceil(visibleCount / pageSize) - 1),
  );
  const pageStart = safePage * pageSize;
  const reviewSubject = review?.record
    ? records.find((record) => record.id === review.id)?.title
    : items.find((item) => item.id === review?.id)?.name;

  return (
    <section className="risk-page risk-workspace">
      <header className="risk-page-heading">
        <div>
          <p className="eyebrow">LEARN FROM WHAT HAPPENED BEFORE</p>
          <h1>Risk Alerts</h1>
          <p>
            Understand the change. Follow the evidence. Decide what needs
            attention.
          </p>
        </div>
        <div className="risk-actions">
          <Button
            variant="ghost"
            disabled={busy || loading}
            onClick={() => void act(load)}
          >
            <RefreshCw size={14} className={busy ? "spin" : ""} />
            Refresh
          </Button>
          {owner && (
            <Button
              variant="ghost"
              aria-label="Prevention settings"
              title="Prevention settings"
              onClick={() => {
                setError("");
                setPolicyDraft({ ...policy });
                settingsDialog.current?.showModal();
              }}
            >
              <Settings2 size={17} />
            </Button>
          )}
          <Button
            disabled={busy || loading || !policy.enabled}
            onClick={() => prepareCheck()}
          >
            <Plus size={16} aria-hidden="true" /> New check
          </Button>
        </div>
      </header>
      <GitHubAccessNotice workspaceId={workspaceId} owner={owner} />
      {error &&
        !settingsDialog.current?.open &&
        !reviewDialog.current?.open &&
        !requestDialog.current?.open && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
      {notice && (
        <p className="notice risk-inline-notice" role="status">
          <Check size={15} />
          {notice}
          <button
            type="button"
            onClick={() => setNotice("")}
            aria-label="Dismiss notice"
          >
            <X size={14} />
          </button>
        </p>
      )}
      {!loading && !policy.enabled && (
        <div className="risk-callout">
          <ShieldAlert size={20} />
          <div>
            <strong>Prevention is paused</strong>
            <p>
              {owner
                ? "Enable this workspace to check changes using documented incidents and decisions."
                : "Ask the workspace owner to enable prevention."}
            </p>
          </div>
          {owner && (
            <Button
              variant="secondary"
              onClick={() => {
                setPolicyDraft({ ...policy });
                settingsDialog.current?.showModal();
              }}
            >
              Open settings
            </Button>
          )}
        </div>
      )}
      <div className="risk-overview">
        <button
          type="button"
          disabled={loading}
          onClick={() => {
            changeTab("inbox");
            setFilter("attention");
            setShowOlder(false);
          }}
        >
          <span className="risk-overview-icon">
            <ShieldAlert size={18} />
          </span>
          <span>
            <small>Awaiting review</small>
            <strong>{loading ? "—" : pendingReview}</strong>
            <span>Findings on current revisions</span>
          </span>
        </button>
        <button
          type="button"
          disabled={loading}
          onClick={() => {
            changeTab("records");
            setRecordFilter("VERIFIED");
          }}
        >
          <span className="risk-overview-icon history">
            <BookOpen size={18} />
          </span>
          <span>
            <small>Verified knowledge</small>
            <strong>{loading ? "—" : verifiedRecords}</strong>
            <span>Of {records.length} recent historical records</span>
          </span>
        </button>
        <button
          type="button"
          disabled={loading}
          onClick={() => {
            changeTab("jobs");
            setJobFilter("active");
          }}
        >
          <span className="risk-overview-icon activity">
            <Activity size={18} />
          </span>
          <span>
            <small>Checks in progress</small>
            <strong>{loading ? "—" : activeJobs}</strong>
            <span>Your queued or running requests</span>
          </span>
        </button>
      </div>

      <div className="risk-view-heading">
        <nav className="risk-tabs" aria-label="Prevention views">
          {[
            { key: "inbox", label: "Inbox", Icon: Bell, count: recent.length },
            {
              key: "records",
              label: "Historical knowledge",
              Icon: BookOpen,
              count: records.length,
            },
            {
              key: "jobs",
              label: "Activity",
              Icon: Activity,
              count: jobs.length,
            },
          ].map(({ key, label, Icon, count }) => (
            <button
              type="button"
              key={key}
              aria-pressed={tab === key}
              onClick={() => changeTab(key)}
            >
              <Icon size={15} />
              {label}
              <span className="risk-tab-count">{count}</span>
              {key === "inbox" && items.some((item) => item.unread) && (
                <span className="risk-dot" title="Unread results" />
              )}
            </button>
          ))}
        </nav>
        <span className="risk-updated">
          {updatedAt
            ? `Refreshed ${updatedAt.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`
            : "Loading recent activity..."}
        </span>
      </div>
      <div className="risk-view-intro">
        <div>
          <h2>
            {tab === "inbox"
              ? "Your review inbox"
              : tab === "records"
                ? "Knowledge behind the checks"
                : "What is happening"}
          </h2>
          <p>
            {tab === "inbox"
              ? "Open a check to review its evidence and record a decision. Findings are hypotheses, not predictions."
              : tab === "records"
                ? "Earlier incidents, decisions and lessons give checks context. Verification records a person's review of the source."
                : "Completed means processing finished. Open the result to see findings or evidence gaps."}
          </p>
        </div>
        {tab === "records" && (
          <Button
            variant="secondary"
            disabled={busy || !policy.enabled}
            onClick={() => prepareCheck("extract")}
          >
            <BookOpen size={14} />
            Import history
          </Button>
        )}
      </div>
      <div className="risk-view-toolbar">
        <label className="risk-search">
          <Search size={15} aria-hidden="true" />
          <span className="sr-only">
            Search{" "}
            {tab === "inbox"
              ? "checks"
              : tab === "records"
                ? "historical records"
                : "activity"}
          </span>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={
              tab === "inbox"
                ? "Find a PR, component or finding..."
                : tab === "records"
                  ? "Find an incident, decision or component..."
                  : "Find a request..."
            }
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label="Clear search"
            >
              <X size={13} />
            </button>
          )}
        </label>
        {tab === "inbox" ? (
          <label className="risk-filter-control">
            <span className="sr-only">Filter checks</span>
            <select
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            >
              <option value="all">All checks</option>
              <option value="attention">Awaiting review</option>
              <option value="findings">With findings</option>
              <option value="evidence">Evidence gaps</option>
              <option value="no_supported_findings">
                No supported findings
              </option>
              <option value="unread">Unread</option>
              <option value="reviewed">Reviewed</option>
            </select>
          </label>
        ) : tab === "records" ? (
          <label className="risk-filter-control">
            <span className="sr-only">Filter historical records</span>
            <select
              value={recordFilter}
              onChange={(event) => setRecordFilter(event.target.value)}
            >
              <option value="all">All records</option>
              <option value="UNREVIEWED">Not reviewed</option>
              <option value="VERIFIED">Verified</option>
              <option value="REJECTED">Rejected</option>
            </select>
          </label>
        ) : (
          <label className="risk-filter-control">
            <span className="sr-only">Filter activity</span>
            <select
              value={jobFilter}
              onChange={(event) => setJobFilter(event.target.value)}
            >
              <option value="all">All activity</option>
              <option value="active">In progress</option>
              <option value="completed">Completed</option>
              <option value="attention">Needs attention</option>
            </select>
          </label>
        )}
      </div>
      <div className="risk-view-count">
        <span>
          {visibleCount}{" "}
          {tab === "records"
            ? "records"
            : tab === "jobs"
              ? "requests"
              : "checks"}{" "}
          shown <span>·</span> Recent authorized data only
          {totalCount > visibleCount ? ` (${totalCount} loaded)` : ""}
        </span>
        {tab === "inbox" && (
          <label>
            <input
              type="checkbox"
              checked={showOlder}
              onChange={(event) => setShowOlder(event.target.checked)}
            />
            Include earlier revisions
          </label>
        )}
      </div>
      {loading ? (
        <div className="risk-loading" role="status">
          <RefreshCw className="spin" size={18} />
          Loading your recent checks...
        </div>
      ) : (
        <>
          {tab === "inbox" && (
            <div className={`risk-layout${selected ? " has-detail" : ""}`}>
              <div className="risk-list">
                {visibleChecks.length ? (
                  visibleChecks
                    .slice(pageStart, pageStart + pageSize)
                    .map((item) => (
                      <RiskCheckCard
                        key={item.id}
                        item={item}
                        active={selected?.id === item.id}
                        busy={busy}
                        onOpen={() => void act(() => open(item))}
                      />
                    ))
                ) : (
                  <div className="risk-empty">
                    <Bell size={27} />
                    <h2>
                      {items.length
                        ? "No matching checks"
                        : "Your review inbox starts here"}
                    </h2>
                    <p>
                      {items.length
                        ? "Try another filter or search. Include earlier revisions to review past assessments."
                        : "Import earlier knowledge, then check an authorized pull request. New results appear here for your review."}
                    </p>
                    {items.length ? (
                      <Button
                        variant="ghost"
                        onClick={() => {
                          setQuery("");
                          setFilter("all");
                          setShowOlder(true);
                        }}
                      >
                        Reset filters
                      </Button>
                    ) : (
                      <Button
                        variant="secondary"
                        disabled={!policy.enabled}
                        onClick={() => prepareCheck()}
                      >
                        Prepare your first check
                      </Button>
                    )}
                  </div>
                )}
              </div>
              {selected && (
                <RiskCheckDetail
                  workspaceId={workspaceId}
                  item={selected}
                  busy={busy}
                  headingRef={detailHeading}
                  onClose={() => setSelected(null)}
                  onReview={(decision) =>
                    startReview(selected.id, false, decision)
                  }
                  onDiscuss={() =>
                    void act(async () => {
                      const fresh: Assessment = await prevention("detail", {
                        workspace_id: workspaceId,
                        assessment_id: selected.id,
                      });
                      discuss(fresh);
                    })
                  }
                />
              )}
            </div>
          )}
          {tab === "records" && (
            <div className="risk-history-grid">
              {visibleRecords.length ? (
                visibleRecords
                  .slice(pageStart, pageStart + pageSize)
                  .map((record) => (
                    <RiskHistoryCard
                      workspaceId={workspaceId}
                      key={record.id}
                      record={record}
                      busy={busy}
                      onReview={(decision) =>
                        startReview(record.id, true, decision)
                      }
                    />
                  ))
              ) : (
                <div className="risk-empty">
                  <BookOpen size={27} />
                  <h2>
                    {records.length
                      ? "No matching records"
                      : "Give prevention some context"}
                  </h2>
                  <p>
                    {records.length
                      ? "Try another review filter or search term."
                      : "Upload an incident, decision or lesson in Knowledge, then import it here. Extracted records start unreviewed."}
                  </p>
                  {records.length ? (
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setQuery("");
                        setRecordFilter("all");
                      }}
                    >
                      Reset filters
                    </Button>
                  ) : (
                    <a className="risk-empty-link" href="/app/knowledge">
                      Open Knowledge
                    </a>
                  )}
                </div>
              )}
            </div>
          )}
          {tab === "jobs" && (
            <div className="risk-activity-list">
              {visibleJobs.length ? (
                visibleJobs
                  .slice(pageStart, pageStart + pageSize)
                  .map((job) => (
                    <RiskActivityRow
                      key={job.id}
                      job={job}
                      result={resultByJob.get(job.id)}
                      busy={busy}
                      onResult={() => {
                        const result = resultByJob.get(job.id);
                        if (result)
                          void act(async () => {
                            changeTab("inbox");
                            setFilter("all");
                            setShowOlder(result.superseded);
                            await open(result);
                          });
                      }}
                      onHistory={() => {
                        changeTab("records");
                        setRecordFilter("all");
                      }}
                      onRetry={() =>
                        void act(async () => {
                          await prevention("retry", {
                            workspace_id: workspaceId,
                            job_id: job.id,
                          });
                          await load();
                          setNotice(
                            "Retry queued. Existing limits still apply.",
                          );
                        })
                      }
                    />
                  ))
              ) : (
                <div className="risk-empty">
                  <Activity size={27} />
                  <h2>
                    {jobs.length
                      ? "No matching activity"
                      : "No work queued yet"}
                  </h2>
                  <p>
                    {jobs.length
                      ? "Choose another filter to see your recent requests."
                      : "Imports and PR checks will appear here as they move from queued to completed."}
                  </p>
                  {jobs.length > 0 && (
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setQuery("");
                        setJobFilter("all");
                      }}
                    >
                      Reset filters
                    </Button>
                  )}
                </div>
              )}
            </div>
          )}
        </>
      )}
      {!loading && (
        <ListPager
          page={safePage}
          pageSize={pageSize}
          total={visibleCount}
          onPage={setListPage}
          onSize={setPageSize}
          label={
            tab === "records"
              ? "records"
              : tab === "jobs"
                ? "requests"
                : "checks"
          }
        />
      )}
      <footer className="risk-footer">
        <ShieldAlert size={13} />
        <span>
          Evidence supports the conversation. People make the decision. No
          finding is a safety guarantee, and Engram never changes a PR.
        </span>
      </footer>

      <dialog
        ref={settingsDialog}
        className="integration-dialog risk-dialog prevention-settings"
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
          <header className="prevention-settings-heading">
            <div className="prevention-settings-icon">
              <ShieldAlert size={20} aria-hidden="true" />
            </div>
            <div>
              <h2 id="risk-settings-title">Prevention settings</h2>
              <p>Choose how this workspace checks for risks.</p>
            </div>
            <Button
              type="button"
              variant="ghost"
              className="prevention-settings-close"
              disabled={busy}
              onClick={() => {
                settingsDialog.current?.close();
                setError("");
              }}
              aria-label="Close settings"
            >
              <X size={18} />
            </Button>
          </header>
          <div className="prevention-settings-body">
            <label className="prevention-setting-row prevention-setting-main">
              <span>
                <strong id="prevention-enabled-title">
                  Workspace prevention
                </strong>
                <small id="prevention-enabled-help">
                  Check changes against earlier incidents and decisions.
                </small>
              </span>
              <input
                type="checkbox"
                role="switch"
                className="prevention-switch"
                aria-labelledby="prevention-enabled-title"
                aria-describedby="prevention-enabled-help"
                aria-checked={policyDraft.enabled}
                checked={policyDraft.enabled}
                disabled={busy}
                onChange={(e) =>
                  setPolicyDraft({ ...policyDraft, enabled: e.target.checked })
                }
              />
            </label>
            <div className="prevention-settings-options">
              <label className="prevention-setting-row">
                <span>
                  <strong id="prevention-auto-title">
                    Automatic PR checks
                  </strong>
                  <small id="prevention-auto-help">
                    Check new PR snapshots without making AI requests.
                  </small>
                </span>
                <input
                  type="checkbox"
                  role="switch"
                  className="prevention-switch"
                  aria-labelledby="prevention-auto-title"
                  aria-describedby="prevention-auto-help"
                  aria-checked={policyDraft.automatic}
                  checked={policyDraft.automatic}
                  disabled={busy}
                  onChange={(e) =>
                    setPolicyDraft({
                      ...policyDraft,
                      automatic: e.target.checked,
                    })
                  }
                />
              </label>
              <label className="prevention-setting-row">
                <span>
                  <strong id="prevention-ai-title">
                    Allow AI checks{" "}
                    <span className="prevention-optional">Optional</span>
                  </strong>
                  <small id="prevention-ai-help">
                    Require your consent for each request. Existing limits
                    apply.
                  </small>
                  {!policyDraft.ai_available && (
                    <small className="prevention-unavailable">
                      AI is unavailable in this session.
                    </small>
                  )}
                </span>
                <input
                  type="checkbox"
                  role="switch"
                  className="prevention-switch"
                  aria-labelledby="prevention-ai-title"
                  aria-describedby="prevention-ai-help"
                  aria-checked={policyDraft.allow_ai}
                  checked={policyDraft.allow_ai}
                  disabled={
                    busy || (!policyDraft.ai_available && !policyDraft.allow_ai)
                  }
                  onChange={(e) =>
                    setPolicyDraft({
                      ...policyDraft,
                      allow_ai: e.target.checked,
                    })
                  }
                />
              </label>
            </div>
          </div>
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <footer className="prevention-settings-footer">
            <span>Applies to this workspace</span>
            <div>
              <Button
                type="button"
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  settingsDialog.current?.close();
                  setError("");
                }}
              >
                Cancel
              </Button>
              <Button disabled={busy}>
                {busy ? "Saving..." : "Save changes"}
              </Button>
            </div>
          </footer>
        </form>
      </dialog>
      <dialog
        ref={reviewDialog}
        className={`integration-dialog risk-dialog risk-review-dialog ${review?.decision === "REJECTED" ? "is-rejection" : ""}`}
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
          <header className="risk-dialog-heading">
            <span className="risk-review-mark" aria-hidden="true">
              {review?.decision === "INVESTIGATE" ? (
                <Search size={21} />
              ) : ["ACCEPT", "VERIFIED"].includes(review?.decision || "") ? (
                <Check size={21} />
              ) : (
                <X size={21} />
              )}
            </span>
            <div className="risk-review-heading-copy">
              <p className="eyebrow">
                {review?.record ? "HISTORICAL KNOWLEDGE" : "ASSESSMENT REVIEW"}
              </p>
              <h2 id="risk-review-title">
                {review?.decision === "ACCEPT"
                  ? "Accept assessment"
                  : review?.decision === "INVESTIGATE"
                    ? "Investigate this check"
                    : review?.decision === "DISMISS"
                      ? "Dismiss assessment"
                      : review?.decision === "VERIFIED"
                        ? "Verify historical record"
                        : "Reject historical record"}
              </h2>
            </div>
            <Button
              type="button"
              variant="ghost"
              onClick={() => reviewDialog.current?.close()}
              aria-label="Close review"
            >
              <X size={18} />
            </Button>
          </header>
          <div className="risk-review-context">
            <span>
              {review?.record ? (
                <BookOpen size={17} />
              ) : (
                <GitBranch size={17} />
              )}
            </span>
            <div>
              <small>REVIEWING</small>
              <strong>{reviewSubject || "Selected source version"}</strong>
            </div>
          </div>
          <p className="risk-review-explanation">
            {review?.decision === "REJECTED"
              ? "Rejected records no longer qualify as prevention evidence. This does not delete the source document."
              : review?.decision === "VERIFIED"
                ? "Confirm that you checked this record against its original evidence."
                : "Save your judgment with a reason for future reviewers."}
          </p>
          <label htmlFor="risk-review-reason">Reason for your decision</label>
          <textarea
            id="risk-review-reason"
            autoFocus
            required
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={
              review?.decision === "REJECTED"
                ? "Explain what is incorrect or no longer applicable…"
                : "What did you verify or decide?"
            }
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
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => reviewDialog.current?.close()}
            >
              Cancel
            </Button>
            <Button
              variant={
                review?.decision === "REJECTED" ? "destructive" : "default"
              }
              disabled={busy || !reason.trim()}
            >
              {busy
                ? "Saving..."
                : review?.decision === "REJECTED"
                  ? "Reject record"
                  : review?.decision === "VERIFIED"
                    ? "Verify record"
                    : "Save decision"}
            </Button>
          </div>
        </form>
      </dialog>
      <dialog
        ref={requestDialog}
        className="integration-dialog risk-dialog risk-check-dialog"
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
          <header className="risk-check-heading">
            <div>
              <p className="eyebrow">EVIDENCE-BACKED REVIEW</p>
              <h2 id="risk-request-title">New check</h2>
            </div>
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => {
                requestDialog.current?.close();
                setError("");
              }}
              aria-label="Close request"
            >
              <X size={18} />
            </Button>
          </header>
          <div className="risk-check-body">
            <fieldset className="risk-check-kind">
              <legend className="sr-only">Check type</legend>
              <button
                type="button"
                aria-pressed={kind === "analyze"}
                disabled={busy}
                onClick={() => {
                  setKind("analyze");
                  setSource("");
                  setCutoff("");
                  setConsent(false);
                }}
              >
                <GitBranch size={19} aria-hidden="true" />
                <span>
                  <strong>Check a PR</strong>
                  <small>Compare with earlier knowledge</small>
                </span>
              </button>
              <button
                type="button"
                aria-pressed={kind === "extract"}
                disabled={busy}
                onClick={() => {
                  setKind("extract");
                  setSource("");
                  setCutoff("");
                  setConsent(false);
                }}
              >
                <BookOpen size={19} aria-hidden="true" />
                <span>
                  <strong>Import history</strong>
                  <small>Learn from a documented incident</small>
                </span>
              </button>
            </fieldset>
            <div className="risk-check-source">
              <label htmlFor="risk-source">
                {kind === "analyze" ? "Pull request" : "Historical document"}
              </label>
              <select
                id="risk-source"
                required
                disabled={busy}
                value={source}
                onChange={(e) => {
                  setSource(e.target.value);
                  setConsent(false);
                }}
                aria-describedby="risk-source-hint"
              >
                <option value="">
                  {kind === "analyze"
                    ? "Choose a PR snapshot"
                    : "Choose a source document"}
                </option>
                {available.map((s) => (
                  <option value={s.id} key={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <p id="risk-source-hint">
                {!available.length
                  ? kind === "extract"
                    ? "Upload a document in Knowledge and wait until it is ready to import."
                    : "No authorized PR snapshots are available. Connect a repository and finish syncing it first."
                  : kind === "extract"
                    ? "Use a labeled Incident, Decision or Lesson document for model-free import."
                    : "Uses the saved revision and knowledge available before its update."}
              </p>
              {!available.length && (
                <a
                  className="risk-source-empty-link"
                  href={
                    kind === "extract" ? "/app/knowledge" : "/app/integrations"
                  }
                >
                  {kind === "extract" ? "Open Knowledge" : "Open Integrations"}
                </a>
              )}
            </div>
            {kind === "analyze" && (
              <details className="risk-check-replay">
                <summary>
                  <Clock3 size={15} aria-hidden="true" />
                  <span>Historical replay</span>
                  <small>Optional</small>
                </summary>
                <div>
                  <label htmlFor="risk-cutoff">Earlier evidence cutoff</label>
                  <input
                    type="datetime-local"
                    id="risk-cutoff"
                    disabled={busy}
                    value={cutoff}
                    onChange={(e) => setCutoff(e.target.value)}
                  />
                  <p>
                    Use a time at or before the PR update. Later knowledge is
                    excluded.
                  </p>
                </div>
              </details>
            )}
            <div className="risk-check-consents">
              <label>
                <input
                  type="checkbox"
                  required
                  disabled={busy}
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                <span>
                  These sources contain only approved public, licensed or
                  synthetic development data.
                </span>
              </label>
              {policy.allow_ai && policy.ai_available && (
                <label>
                  <input
                    type="checkbox"
                    disabled={busy}
                    checked={ai}
                    onChange={(e) => setAi(e.target.checked)}
                  />
                  <span>
                    Use Gemini for this request
                    <small>
                      Sends the selected evidence to Gemini's free service.
                      Shared limits apply.
                    </small>
                  </span>
                </label>
              )}
            </div>
            {error && (
              <p className="notice error" role="alert">
                {error}
              </p>
            )}
          </div>
          <footer className="risk-check-footer">
            <span className="risk-check-execution">
              <span aria-hidden="true" />
              {ai ? "AI check · Shared limits" : "Model-free · No AI requests"}
            </span>
            <div>
              <Button
                type="button"
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  requestDialog.current?.close();
                  setError("");
                }}
              >
                Cancel
              </Button>
              <Button disabled={busy || !source || !consent}>
                {busy ? "Queuing..." : "Queue check"}
              </Button>
            </div>
          </footer>
        </form>
      </dialog>
    </section>
  );
}
