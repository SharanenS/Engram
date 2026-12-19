# Phase 08 — private conversational intelligence

Status: user accepted the scoped Phase 08 functional/browser checkpoint on 20 December 2026, on feature/phase-08-agentic-rag from Phase 07 merge 8df5885. Native migration 0010 and the model-free Auth/API/history/SSE check passed. The corrected browser interface was accepted by the user; hosted CI/audit remains a merge gate. The master specification remains unchanged. No agent-side Gemini call
has been made; Git staging/commit/push remain manual.

## Developed

- Private persisted conversation history with independent threads, bounded
  contextual follow-ups, rename/title search/delete and current evidence redaction.
- Fixed read-only LangGraph retrieval/evaluation/refinement workflow, optional
  three-to-five-part decomposition, identifier-only checkpoints and safe resume.
- Atomic duplicate-request admission, cancellation, fresh-request regeneration,
  validated result streaming and actual completed-stage progress.
- Existing private Knowledge sources can be attached explicitly. Feedback remains
  private, and reviewed quote contribution requires explicit manual sharing.

See ../decisions/0008-private-conversational-workflows.md for limits and tradeoffs.
The one-generation ceiling is lower than the approved four-call maximum. Complex
mode is optional; five embeddings may pause on the existing conservative cap.
No limits, credentials, provider accounts or paid services were changed.

## Dependencies and offline checks

User native uv lock/sync passed: 110 resolved packages; LangGraph 1.3.3,
langgraph-checkpoint 4.4.1, langchain-core 1.9.5. The exact dependency lock remains
authoritative. Existing Phase 00 verified version was reused; no new frontend
dependency was added. LangSmith is a transitive dependency, not an enabled service.

Local SQL checks already passed migration order 0002–0010 and isolated Phase 02–08
contracts, including same-workspace private-chat denial, raw-table denial,
duplicate/concurrent admission, feedback, historical evidence deletion/redaction,
attachment access loss and cascade deletion. Embedded PostgreSQL is a local
capability check; hosted CI tests native PostgreSQL separately.

Final local checks passed: 220 backend tests (one native PostgreSQL test skipped), 17 frontend tests, strict backend/frontend typing, backend lint/formatting and the production build. Frontend lint exits successfully with 31 CSS specificity warnings and no errors. The secret scan covered 255 Git-visible files with no leaks. See PHASE_08_LOCAL_RESULT.json. Live answer quality is not inferred from fake model tests or an empty-corpus pilot. Formatting-only normalization of existing CRLF files changed no runtime logic.

## One-time native setup — services stopped

Dependency installation already passed; do not repeat it.

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase08_setup.py --apply
```

This applies migration 0010 and reloads PostgREST metadata. No Gemini requests,
account changes, quota changes or graph schema changes. Then use separate terminals:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase08.py api
.\.venv\Scripts\python.exe scripts/development/run_phase08.py web
.\.venv\Scripts\python.exe scripts/development/run_phase08.py worker
```

Web: http://localhost:58240/app ; API: http://127.0.0.1:8001/health/live . The worker
is only needed for document parsing/indexing/projection or outstanding cleanup.
API/web are sufficient for conversation-only checks. All may stop with Ctrl+C
between sessions. In-flight provider outcomes remain uncertain; no automatic
replay occurs on restart.

## Model-free native check

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase08_live.py --live
```

Uses only existing synthetic A/B accounts. It creates a named empty synthetic
workspace, temporarily adds B as a member without email, and checks private chat
CRUD, title rename, keyword-only abstention/SSE, saved history, duplicate request
IDs and feedback. It verifies no AI reservations, deletes the exact synthetic
conversation/checkpoints and removes test membership. No upload, embedding,
generation or extraction requests. One empty synthetic workspace remains. A
completed run does not repeat requests; preserve ignored tmp state on failure.
No report is claimed before the user runs this command.

## Browser acceptance

1. Create two conversations; use Search documents for a synthetic topic. Switch
   threads and refresh: each private history must persist independently. Rename,
   search its title and delete one thread. No model call is required.
2. Upload a synthetic private document in Knowledge (worker needed for parsing).
   In chat's Scope & filters select it and click Attach selected private sources.
   Shared/other-user sources must be rejected as attachments. Clear/update any
   attachment that becomes inaccessible; never silently widen source scope.
3. Optional minimal live grounded check: use one already indexed synthetic source,
   keep complex mode off, explicitly confirm public/synthetic consent, ask a direct
   question, then one follow-up. At most one query embedding and one answer call
   per turn; do not send repeated variations. Read source citations and refresh
   history. Stop on a quota or provider error rather than retrying blindly.
4. Try Stop during a turn. It stops subsequent workflow stages and preserves the
   draft; a sent provider request may still count. Saved interrupted uncertain
   stages must not replay. Eligible pre-provider/retrieved runs expose Resume
   safely; current access is checked again before any resumed generation.
5. Regenerate with current evidence restores a draft; it must not send without
   confirmation. Helpful/Not helpful changes feedback, not knowledge verification.
6. Delete or revoke the source supporting a saved answer, then return to chat.
   History must redact unavailable evidence; opening old citations must fail
   closed. Switch workspace/session: no previous private thread/context survives.
7. Review copy-for-contribution: copying checks source access, then instructs a
   reviewed Knowledge upload with explicit workspace visibility. It shares nothing
   automatically. Graph explorer/chat draft handoff must still work.

Complex mode is tested with mocked providers locally; use it live only for a
specific unresolved acceptance need. It is not necessary to spend five embeddings
on routine manual checks. Full answer-quality/holdout benchmarks remain separate.

## Release gate

Phase 08 is the planned Release 1 / v0.1 checkpoint, not an automatic deployment.
Native checks, browser acceptance and hosted CI/dependency/secret checks must pass
before manual merge/release. Public hosting and commercial data remain separate
validation work. PR descriptions remain three to five short lines.


## Native runtime result

User-run phase08_setup.py --apply committed migration 0010 with unchanged AI limits. The subsequent phase08_live.py --live completed all scoped checks: same-workspace member private-history denial, listing isolation, rename, real workflow progress/SSE, unanswerable abstention, duplicate request protection, persisted history and feedback. Zero AI reservations were observed in the dedicated workspace. The exact synthetic conversation was deleted and its history/checkpoints became inaccessible; temporary membership was removed, and an empty synthetic workspace remains. This is a functional check, not answer-quality evaluation. Do not repeat the completed pilot. Browser acceptance and hosted CI/audit remain pending.


## Assistant interface revision after user review

User rejected the initial dense toolbar/composer and reported attachment/input overlap.
The legacy `.composer button` rule imposed a 30-pixel width on text buttons. Replaced
that composer with isolated styles and an explicit viewport-height conversation
container, so only messages scroll. Added a centered welcome/input, quiet header,
private Chats drawer, title actions menu, paperclip document/filter dialog and
collapsed Options menu. AI consent stays explicit and unchecked, with a short label
and expandable full privacy terms. Multi-part/graph controls are hidden until needed.

A new chat can be typed immediately. A private conversation is created only on an
explicit first send or attachment action; the first send continues with that ID
without remounting/losing the draft. New chat/history selection reset the client view.
Search documents never uses multi-part AI settings. No backend migration or model
request was made for this UI revision. Existing 17 frontend tests and strict types
passed; a server-rendered initial-state probe confirmed an immediately available
textarea, no forced conversation selector, isolated composer class and unchecked
consent. Actual visual/browser acceptance of the revised layout remains pending.

Updated controls for browser review: **Chats** opens private searchable history;
**New chat** opens an empty draft; **…** renames/deletes the current conversation.
The paperclip opens **Documents & filters**, including private attachment selection.
The composer mode menu chooses **Ask assistant** or **Search documents**. **Options**
contains graph connections and optional multi-part questions. No options submit a
request automatically; suggested prompts only fill the draft.


## Follow-up inspection and turn-control repairs

User browser feedback identified a rename menu staying open, new requests scrolling
to the oldest message, feedback lacking visible acknowledgement, regeneration using
an error-styled draft message, and browser-native delete confirmation. These were
repaired with menu closure after successful rename, a semantic end-of-conversation
scroll anchor, selected/checkmarked feedback with Saving/Saved states, a neutral
focused draft notice and a themed in-page delete dialog. Feedback/pagination refresh
must not reset reading position. UI regression checks cover append/result anchoring,
older-message/feedback stability and precise quota-fallback notices.

A user-run read-only phase08_chat_diagnostic.py --inspect established the second
manual ask was search_results with reason quota_paused and zero claims, following
an answered turn with one claim. Recent scoped reservations were one successful
generation and two successful query embeddings. This does not establish a follow-up
resolution failure or a successful grounded follow-up answer: generation was paused
by the existing budget gate. The revised history now exposes that fallback reason
instead of presenting document matches as an attempted AI answer. Caps are unchanged;
no model replay or quota increase was performed. Do not rerun the completed pilot.

The new diagnostic prints only synthetic outcome codes/counts inside a read-only
transaction, scoped to the saved fixture workspace and synthetic owner; no question,
source text, token or credential is emitted. Revised browser acceptance remains
pending; a full live follow-up answer was not observed because of the quota pause.


## User acceptance and manual Git checkpoint

On 20 December 2026 the user confirmed the corrected interface and controls are
all good. Recorded acceptance covers the scoped functional/browser checkpoint;
220 backend tests (one native database skip), 20 frontend tests, strict typing,
local SQL contracts, native migration/runtime checks and final production build
provide the separately documented verification. The first manual grounded ask
succeeded; the second was quota-paused before generation. No successful live
follow-up answer or general reasoning-quality improvement is claimed. Existing
caps remain unchanged. No further AI requests or pilot reruns are required for
this checkpoint. Hosted CI/native database/dependency/secret checks must pass
before manual merge; Release 1 tagging/deployment is not automatic.

The manually created synthetic fixture is retained as docs/examples/phase08-chat-check.txt.txt,
matching the uploaded filename used during review. The native helper's dedicated
conversation/checkpoints were deleted as recorded. User browser fixture cleanup
observations do not prove all asynchronous storage/projection deletion is finished.
API/web/worker may stop between sessions; durable cleanup resumes with the worker.
