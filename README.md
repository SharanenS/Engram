# Engram

**Intelligence through experience.**

Engram is a chat-first GraphRAG platform for software development companies. It connects organizational knowledge to present decisions, answers questions with evidence, and identifies potential repeated failures for human review.

## Status

Planning baseline approved. Phases 00–01 are merged; Phase 01 PR/main CI passed. Phase 02 authentication, workspaces and app shell are ready for a manual review checkpoint and hosted checks. Settings latency is deferred to the next phase; automatic invitation emails still require SMTP setup. See [the Phase 02 review](docs/development/PHASE_02_REVIEW.md), [local development](docs/development/LOCAL_DEVELOPMENT.md), [backend setup](apps/backend/README.md) and [web setup](apps/web/README.md). Retrieval and other later-phase features are not implemented.

The fixed planning reference is **Engram_Master_Project_Specification(1).docx**, version 1.0, dated 14 December 2026. Approved decisions must not change without explicit user authorization. Unverified provider limits and technical choices must be validated as required by the specification.

## Approved direction

- Next.js, React and TypeScript frontend; FastAPI API and a separate lightweight Python worker in a modular monolith.
- Supabase PostgreSQL is authoritative, with pgvector, full-text search, Auth and private Storage.
- Neo4j AuraDB Free is a derived, rebuildable graph projection.
- Gemini free-tier generation and embeddings through a central privacy and quota gateway.
- Chat-first interface with an immersive animated 2D/3D Second Brain graph.
- Document, GitHub, Slack and Gmail knowledge sources, introduced in the approved phase sequence.
- Evidence-backed intelligence, isolated workspaces and private conversations; humans decide how to act on warnings.

## Development constraints

- Strict LKR 0 additional expenditure; Azure credits remain reserved without explicit approval.
- Public appropriately licensed or synthetic development data only.
- No automatic code changes, PR approval, rejection, merge or deployment by the product.
- Follow all 15 phases (00–14), acceptance criteria and phase approval gates.
- No automatic Git staging, commits or pushes. Review changes and run relevant checks before manual Git operations.
- Never commit secrets, credentials, local environments, dependencies or local agent instructions.

The 28-day schedule is a target, not a completion guarantee. See [PROGRESS.md](PROGRESS.md) for actual progress and [CHANGELOG.md](CHANGELOG.md) for recorded changes.
