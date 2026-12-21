# ADR 0010 — Evidence-backed prevention

Status: implementation draft; hosted CI and scoped native acceptance pending.

The Phase 10 engine compares a selected immutable PR snapshot with incidents,
decisions and lessons that were available before the PR update. PostgreSQL is
canonical. Findings are hypotheses for human review, never PR approval, blocking,
code modification or a claim that a change is safe.

## Evidence and time

Records retain an exact source version, passage ordinal, hash and verbatim quote.
Component, cause, constraint and recommendation must occur within that quote.
Imported and AI-extracted records start UNREVIEWED; record verification is separate
from chat feedback and from accepting a risk finding.

Historical selection uses record observation time and source creation/finalization
time at or before the PR update cutoff. A newer source version available by that
cutoff invalidates the older record for that replay. Backdating a document cannot
backdate when its extracted record became available. Rejected/deleted evidence
and current source/provider permission changes hide dependent assessments,
including when a record or finding was physically removed. Assessments retain
dependency IDs as tombstones for this purpose. Current membership and source
permissions apply to every inbox/detail/review operation.

This is an availability-based historical replay. It does not establish that an
unverified incident actually happened, or infer incident occurrence dates from
prose. Historical quality needs independently annotated repository histories.

## Bounded causal comparison

Default extraction imports explicitly labeled Incident/Decision/Lesson blocks.
Default comparison supports four narrow safeguard families: idempotency keys,
bounded retries, payment-timeout reconciliation and transaction boundaries. It
checks actual removed code safeguards and relevant added behavior, then relates
them to the documented component and causal constraint. Documentation similarity
alone cannot produce a finding. Conflicting constraints/waivers abstain.

The worker fetches a repository-scoped token, verifies the repository is still
public and bound to the selected ID/name, then reads GitHub's immutable SHA
comparison. PR descriptions are untrusted text and cannot stand in for an actual
code delta. A changed-line citation must match both that comparison and the saved
PR evidence passage. Actual GitHub revocation retires local imports. Temporary
provider failures preserve a failed job for explicit inspection/retry.

Limits: 50 queued requests/workspace/day, eight source/PR passages, twelve
applicable historical records, fifty changed files, 250 comparison commits and
three findings/check. Missing or truncated code patches and exceeded evidence
bounds fail closed; no silent full-coverage claim. Component mapping is supplied
by the integration owner. Pattern checks cannot establish full-program semantics;
renames, alternative protections, changes outside a diff hunk and unsupported
languages can require human investigation or yield no supported finding.

GitHub comparison semantics and limits are documented in the primary
[GitHub commits API](https://docs.github.com/en/rest/commits/commits#compare-two-commits).
No new package or provider permission is introduced.

## Consent, queue and quotas

Server and workspace enablement are separate, off by default. Automatic checks
only queue model-free jobs after a verified GitHub snapshot becomes ready.
Webhook signature validation and delivery deduplication remain Phase 09's boundary.
Explicit checks can also follow a manual sync; no tunnel is needed for that flow.

AI additionally requires the existing global/free-tier configuration, the new
server flag, workspace permission and explicit per-request consent. It makes at
most one generation request/job using the established Gemini gateway. Record and
finding outputs require strict schemas and exact citations. No arbitrary tool,
Cypher or SQL execution is offered to a model.

Generation RPM/TPM/RPD and per-workspace/user budgets remain unchanged. Prevention
shares the existing two/day background extraction allowance and yields to recent
chat. Reservation uniqueness and the job lock prevent replay after a crash,
including after successful settlement but before result persistence. An uncertain
or consumed model call cannot be recovered by spending the quota again. A new
source/PR snapshot is needed for a new generation request. No paid fallback.

Jobs deduplicate per requester/kind/version/cutoff, so a shared PR cannot force
a member to inherit another member's private historical context. Jobs are claimed with SKIP LOCKED, a lease token/version and three bounded attempts.
Permissions, policy, dependencies and revision are rechecked before generation
and result commit. A superseded PR cancels queued/running non-replay jobs. Explicit
historical replay remains attached to the selected snapshot and earlier cutoff.
Failed/cancelled jobs can only be manually retried when access is restored, the
revision remains valid and attempt/model-call limits still permit it.

## Review and notification

Risk Alerts provides an unread/reviewed inbox, exact revision/cutoff, independent
severity and support, source-version links, recommendations and review history.
Accept/Investigate/Dismiss records a reason in an append-only audit. In-app
notifications contain assessment IDs only and are created only for members who
can read every dependency. Nothing is emailed or posted to GitHub.

Discussion prepares an unsent private chat draft after a fresh authorization
check. Chat uses current authorized RAG evidence; the engine's historical replay
is the time-bounded check. Source links open the existing Knowledge version view.
No finding is ever presented as a safety guarantee.

## Verification scope

Ten annotated synthetic mechanism cases plus adversarial/coverage cases are
checked by hosted CI with all provider and telemetry egress blocked. They are
regression fixtures, not an independent precision/recall benchmark. Native
positive/negative PR checks, citation review, human decisions and read-only
inspection remain required for the Phase 10 release gate. Do not report the
provisional quality targets as met from this small set.
