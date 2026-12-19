# Engram

**Intelligence through experience.**

Engram is a chat-first GraphRAG platform for software development companies. It connects organizational knowledge to present decisions, answers questions with evidence, and identifies potential repeated failures for human review.

## Status

Planning baseline approved. Phases 00-05 are merged; Phase 05 merge is 29221f0.
Phase 06 canonical knowledge graph and controlled hosted projection/rebuild/deletion
checks passed over HTTPS. Scoped browser checks are confirmed; ready for manual
Git checkpoint, with hosted CI required before merge. See
[Phase 06 review](docs/development/PHASE_06_REVIEW.md) for setup, bounded AI use
and when local services should run or can close.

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
