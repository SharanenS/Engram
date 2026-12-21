export async function prevention(action: string, body: object) {
  const response = await fetch(`/api/prevention/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok)
    throw new Error(data.error || "Prevention request unavailable.");
  return data;
}

export const riskStates: Record<string, string> = {
  findings: "Needs review",
  no_supported_findings: "No supported finding",
  insufficient_evidence: "Insufficient evidence",
  conflicting_evidence: "Conflicting evidence",
  analysis_unavailable: "Analysis unavailable",
};
export type RiskFinding = {
  id: string;
  title: string;
  mechanism: string;
  reason: string;
  recommendation: string;
  severity: string;
  strength: string;
  file: string;
  change_quote: string;
  record_quote: string;
  record_name: string;
  record_source_id: string;
  record_version_id: string;
};
export type Assessment = {
  id: string;
  job_id: string;
  created_at: string;
  source_id: string;
  version_id: string;
  name: string;
  number: number;
  revision: string;
  cutoff: string;
  component: string;
  state: string;
  limitations: string;
  method: string;
  review: string;
  unread: boolean;
  superseded: boolean;
  replay: boolean;
  findings: RiskFinding[];
  reviews: {
    id: string;
    decision: string;
    reason: string;
    created_at: string;
  }[];
};
export type RiskRecord = {
  id: string;
  name: string;
  number: number;
  constraint_text: string;
  job_id: string;
  title: string;
  component: string;
  mechanism: string;
  kind: string;
  review: string;
  quote: string;
  source_id: string;
  version_id: string;
  observed_at: string;
};
export type RiskSource = {
  id: string;
  name: string;
  version_id: string;
  github_kind: string | null;
  pr_time: string | null;
};
export type RiskJob = {
  id: string;
  created_at: string;
  name: string;
  kind: string;
  state: string;
  error_code: string | null;
  use_ai: boolean;
};
export function riskRevision(revision: string): string {
  const parts = revision.split(":");
  return `${parts[0]?.slice(0, 8)} → ${parts[1]?.slice(0, 8)}`;
}
export function riskDraft(assessment: Assessment): string {
  return `Help me investigate ${assessment.component || "this component"} at ${riskRevision(assessment.revision)}. Historical cutoff: ${assessment.cutoff}. ${assessment.findings.map((f) => `${f.title}: ${f.reason} Recommendation to review: ${f.recommendation}`).join(" ")} Treat findings as hypotheses and cite current accessible evidence.`.slice(
    0,
    1200,
  );
}
