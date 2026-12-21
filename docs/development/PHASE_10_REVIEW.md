# Phase 10 — Prevention engine review

Baseline: user-created feature/phase-10-prevention-engine from merged main
8ad4f58. Approved master specification unchanged. No new dependency, model,
provider permission or paid service. Staging/commit/push/merge remain manual.

## Acceptance closeout - 21 December 2026

Phase 10 and the UI follow-ups are merged into main at 2bb1661; the user provided
a clean, up-to-date main checkout. Native acceptance is complete within the
synthetic model-free fixture scope. Evidence is attributed as follows:

- User-run read-only inspection passed: exact fixture binding, authorized positive
  case, negative case without a safety claim, immutable cutoffs/rules-v1 method,
  human decision with separate audit, no later-observed history and zero AI
  reservations. The saved report contains six assessments (one positive and two
  negative cases). It was saved before rejecting the incident.
- User confirmed the browser isolation check using another member of the same
  workspace: the owner's private incident and dependent findings were absent.
- User confirmed rejection invalidation: rejecting the historical incident hid
  dependent assessments, including the superseded positive revision.
- Earlier browser checks covered positive/negative revisions, historical replay,
  review, source evidence and the accepted UI changes.
- The user reported successful merge after fixing the hosted Ruff formatting
  failure. Final hosted job logs were not independently inspected in this closeout.

Do not rerun the positive-case inspection after rejection expecting the same pass:
its accessible-positive assertion deliberately no longer holds for that record.
The inspection report's complete flag applies to its scoped queries, not every
browser gate or general prevention quality. Native GitHub timeout recovery is not
proven by these saved prevention results.

Local runtime suites remain restricted by the earlier Application Insights egress
approval rejection; no bypass or local runtime rerun was performed. Static check
results remain in PHASE_10_LOCAL_RESULT.json. No agent-side provider/model request,
cloud migration, staging, commit or push was performed for this closeout. Phase 11
(Slack and Gmail) remains unstarted. The following procedure is retained for
reference, not an instruction to repeat migration or mutate the fixture again.

## Implementation checklist

- Migration 0012: private records, assessments/findings, review audit, ID-only
  notifications, fenced queue, workspace policy and unchanged shared AI budgets.
- Model-free labeled history import and four bounded safeguard families;
  optional single-call AI extraction/comparison through the established gateway.
- Exact GitHub base/head comparison, public repository recheck, saved evidence
  hash/quote validation, conflicting-evidence abstention and historical cutoffs.
- Tenant/source/provider checks for queue, generation, commit, inbox and review;
  rejection/deletion/revocation hides dependent assessments immediately in API.
- Risk Alerts inbox, history, activity, review dialogs and unsent chat discussion.
  Visible pages recheck authorization on focus and each minute without resetting
  the selected check or auto-scrolling. Open modal drafts are not overwritten.
- Positive/negative, fake-diff, incomplete-input and model-output regression cases;
  real PostgreSQL role/lease/time/budget contract included in hosted CI.

## Native acceptance — after hosted CI passes

These are actual application checks, not reruns of the blocked local test suites.
All fixture data must remain synthetic. No AI permission is needed for this gate.

1. Keep services stopped. From the Engram root:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe scripts/development/phase10_setup.py --apply --enable
   ```

   Expected: migration 0012 committed, prevention enabled, no GitHub/AI requests
   or cap changes. This does not enable any workspace or AI prevention.

2. Build and start the frontend using the established launcher, in separate terminals:

   ```powershell
   .\.venv\Scripts\python.exe scripts/development/run_phase10.py build
   .\.venv\Scripts\python.exe scripts/development/run_phase10.py api
   .\.venv\Scripts\python.exe scripts/development/run_phase10.py worker
   .\.venv\Scripts\python.exe scripts/development/run_phase10.py web
   ```

   Phase 10 launcher defaults to --no-ai; do not pass --allow-ai for this gate.
   No dependency reinstall is required.

3. Sign in as the existing synthetic account. Reuse **Engram Phase09 validation**,
   because the existing GitHub installation is bound to that workspace. Do not
   create a new tenant and try to move its installation. In Integrations reconnect
   only SharanenS/engram-phase09-fixture, all supported text paths and component
   **RelayGuard**. Existing selected-repository GitHub App permissions are enough.
   Wait for sync success; if it pauses, inspect the saved status before retrying.

4. In Risk Alerts → settings, enable workspace prevention and automatic PR checks.
   Leave AI permission off. In Knowledge, upload `docs/examples/phase10-incident.md`
   privately with synthetic-data consent. Once parsing is ready, choose Risk Alerts
   → New check → Import history and select that source. Queue model-free import.
   Refresh Activity until success, then Historical knowledge: expect an UNREVIEWED
   INCIDENT for RelayGuard/IDEMPOTENCY and the exact source quote. Open the source
   version and verify it; use Verify record with a reason if it matches.

5. **Only after the record exists**, prepare the synthetic GitHub baseline. Add
   `docs/examples/phase10-retry-before.py` to the fixture repository's default
   branch as `phase10_retry.py`. This file simulates a payment; it makes no network
   or actual payment request. Create a new fixture PR changing only:

   ```diff
   -    return charge(idempotency_key=retry_key)
   +    return charge()
   ```

   Give it a clear synthetic title. Do not modify Engram's implementation branch
   for this fixture. Sync the fixture integration once. After GitHub sync succeeds,
   its new PR snapshot automatically queues a model-free assessment. The worker
   can then fetch the immutable comparison; wait for the Activity outcome.

6. Positive check: expect **Needs review**, independent **HIGH severity** and
   **moderate support**, the removed line, historical incident, same component,
   exact source versions and PR base/head. Open both source versions. Confirm no
   source text was cut mid-word by the card and the full source is accessible via
   Knowledge. Choose Investigate with a reason, verify review history and unread
   clearing. Discuss in chat must create a draft without sending it or requesting
   a model. Clear the draft afterward; no question needs to be asked for this gate.

7. Negative check: in that fixture PR restore the exact safeguard. Make a harmless
   adjacent edit so the revision differs, for example:

   ```diff
   -    return charge()
   +    # Synthetic review: keep retry identity stable.
   +    return charge(idempotency_key=retry_key)
   ```

   Sync once. The newly imported revision should show **No supported finding**,
   zero findings and the safety limitation. The older positive check is retained
   as a superseded revision. Confirm rereading the old check does not mutate the
   PR or its human review. No finding does not mean a general safety test passed.

8. Historical replay: New check → Check a PR → select the current PR → Historical
   replay. Set a cutoff earlier than the incident record's displayed observation
   time. Expect **Insufficient evidence**, not a positive finding using later
   knowledge. A cutoff after the PR update must be rejected. Do not repeatedly
   click to create duplicate work. New check returns an existing job for the same
   requester/kind/version/cutoff; inspect Activity for its actual state.

9. Sign in as the other same-workspace synthetic member: private fixture findings,
   quotes and records must be absent. Return as the owner; read-only inspection:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase10_live.py --inspect --repository SharanenS/engram-phase09-fixture
   ```

   Expected: positive and negative model-free cases, valid cutoffs, a separate
   human review and zero fixture AI reservations. It prints no source bodies or
   credentials. It writes phase10_live_validation.json only after every gate passes.

10. Rejection/revocation: after saving that inspection, reject the historical
    record with a reason. Refresh Risk Alerts; checks that depended on it disappear.
    If disconnecting the fixture integration, imported evidence becomes inaccessible
    as in Phase 09; physical original cleanup remains asynchronous. Leave the
    synthetic fixture for explicit cleanup/review and stop services afterward.

## Important interpretation

The fixture is narrowly causal: a documented retry failure and an actual removal
of its guard. It does not validate broad real-world prevention accuracy. The
ten synthetic CI cases are annotated regression checks; no precision/recall target
is claimed. Historical record availability, component mapping and bounded patch
coverage are disclosed in each result. Long/missing patches, too many passages or
more than twelve applicable records make the check unavailable instead of
pretending the whole PR was examined.

Model-free extraction requires the exact labeled template. Prose incident reports
can be handled later with explicit AI configuration/consent and quota availability;
that optional path is not silently enabled to make the native gate pass. A
consumed/uncertain AI reservation cannot be replayed by retrying a saved job.

Release 2 / Phase 10 acceptance requires clean hosted CI plus the positive/negative
native cases and review above. Do not merge or start Phase 11 from static checks alone.
