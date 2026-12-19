"""Bounded permission-filtered RRF retrieval and model-free keyword fallback."""

import json
from collections.abc import Callable
from typing import Any

from engram.ai import AIError, GeminiGateway, Rpc, privacy
from engram.rag import RagRequest, answer_from_evidence, reference

RRF_K = 60
COSINE_CUTOFF = 0.35  # Uncalibrated Phase 04 baseline; never apply this to RRF scores.


def identity(row: dict[str, Any]) -> tuple[str, int]:
    return str(row["version_id"]), int(row["ordinal"])


def reciprocal_rank_fusion(
    vector: list[dict[str, Any]], lexical: list[dict[str, Any]], *, k: int = RRF_K
) -> list[dict[str, Any]]:
    if k < 1:
        raise ValueError("Invalid RRF constant")
    combined: dict[tuple[str, int], dict[str, Any]] = {}
    for name, ranking in (("vector", vector[:20]), ("lexical", lexical[:20])):
        seen = set()
        rank = 0
        for row in ranking:
            key = identity(row)
            if key in seen:
                continue
            seen.add(key)
            rank += 1
            if key not in combined:
                combined[key] = {
                    **row,
                    "rrf_score": 0.0,
                    "vector_score": None,
                    "vector_rank": None,
                    "lexical_rank": None,
                }
            result = combined[key]
            if result["sha256"] != row["sha256"] or result["text"] != row["text"]:
                raise AIError("evidence_changed")
            result["rrf_score"] += 1 / (k + rank)
            result[name + "_rank"] = rank
            if name == "vector":
                result["vector_score"] = row["score"]
    return sorted(combined.values(), key=lambda r: (-r["rrf_score"], *identity(r)))[:30]


def eligible_seeds(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    hashes = set()
    for row in rows:
        if row["sha256"] in hashes:
            continue
        if row.get("lexical_rank") is None and (row.get("vector_score") or 0) < COSINE_CUTOFF:
            continue
        privacy(row["text"], True)
        result.append({**row, "context_role": "match"})
        hashes.add(row["sha256"])
        if len(result) == 5:
            break
    return result


def select_context(
    seeds: list[dict[str, Any]], neighbors: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    ids = set()
    hashes = set()
    for row in [*seeds, *neighbors]:
        if identity(row) in ids or row["sha256"] in hashes:
            continue
        privacy(row["text"], True)
        unique.append({**row, "context_role": row.get("context_role", "neighbor")})
        ids.add(identity(row))
        hashes.add(row["sha256"])
    selected: list[dict[str, Any]] = []
    for row in unique:
        candidate = {**row, "prompt_text": row["text"]}
        payload = [
            {"evidence_id": i + 1, "text": r["prompt_text"]}
            for i, r in enumerate([*selected, candidate])
        ]
        if len(json.dumps(payload, ensure_ascii=False).encode()) > 14000:
            continue
        selected.append(candidate)
        if len(selected) == 8:
            break
    groups: dict[str, int] = {}
    for row in selected:
        groups.setdefault(str(row["version_id"]), len(groups))
    selected.sort(key=lambda r: (groups[str(r["version_id"])], r["ordinal"]))
    by_id = {identity(r): r for r in selected}
    final = []
    for row in selected:
        prompt = row["text"]
        previous = by_id.get((str(row["version_id"]), int(row["ordinal"]) - 1))
        if (
            previous
            and previous["location"].get("page") == row["location"].get("page")
            and (previous["location"].get("heading") == row["location"].get("heading"))
        ):
            for length in range(min(1200, len(previous["text"]), len(prompt)), 39, -1):
                if previous["text"].endswith(prompt[:length]):
                    prompt = prompt[length:].lstrip()
                    break
        if prompt:
            final.append({**row, "prompt_text": prompt})
    return final


def verify_context(rows: list[dict[str, Any]], rpc: Rpc, wid: str) -> None:
    current = rpc("evidence", {"workspace_id": wid, "references": [reference(r) for r in rows]})
    if {(r["version_id"], r["ordinal"], r["sha256"]) for r in current} != {
        (r["version_id"], r["ordinal"], r["sha256"]) for r in rows
    }:
        raise AIError("evidence_changed")


def search_response(rows: list[dict[str, Any]], rpc: Rpc, wid: str, reason: str) -> dict[str, Any]:
    if not rows:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    verify_context(rows, rpc, wid)
    return {
        "state": "search_results",
        "claims": [],
        "retrieval": "keyword",
        "reason": reason,
        "evidence": [
            {
                k: r[k]
                for k in (
                    "version_id",
                    "ordinal",
                    "sha256",
                    "source_id",
                    "name",
                    "number",
                    "location",
                    "text",
                    "context_role",
                )
            }
            for r in rows
        ],
    }


def answer_hybrid(
    body: RagRequest,
    rpc: Rpc,
    gateway: GeminiGateway,
    *,
    search_only: bool = False,
    retrieval_only: bool = False,
    enrich: Callable[[list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    privacy(body.question, True if search_only else body.development_data)
    wid = str(body.workspace_id)
    payload = {
        "workspace_id": wid,
        "question": body.question,
        "filters": body.filters.model_dump(mode="json", exclude_none=True),
    }
    # This RPC authenticates membership and ACLs even when it finds no matches.
    lexical = rpc("lexical", payload)
    requested = set(lexical["requested_identifiers"])
    matched = {term for r in lexical["candidates"] for term in r["identifiers"]}
    if requested and not requested <= matched:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    vector = []
    fallback = "keyword_search" if search_only else "needs_indexing"
    if not search_only and lexical["has_vectors"]:
        try:
            query_vector = gateway.embed(
                body.question, {"workspace_id": wid, "purpose": "chat"}, query=True
            )
            vector = rpc("vector", {**payload, "vector": query_vector})
            fallback = ""
        except AIError as error:
            if str(error) not in {
                "disabled",
                "quota_paused",
                "provider_quota",
                "provider_unavailable",
            }:
                raise
            fallback = str(error)
    ranked = reciprocal_rank_fusion(vector, lexical["candidates"])
    seeds = eligible_seeds(ranked)
    if not seeds:
        if fallback not in {"", "keyword_search", "needs_indexing"}:
            raise AIError(fallback)
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    neighbors = rpc("expand", {**payload, "seeds": [reference(r) for r in seeds]})
    context = select_context(seeds, neighbors)
    if not context:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    if enrich is not None and not search_only:
        context = enrich(context)
    if retrieval_only:
        result = search_response(context, rpc, wid, "retrieval_only")
        return {**result, "retrieval": "hybrid", "reason": fallback or "retrieval_only"}
    # Never transmit never-indexed document text to AI without source consent.
    if fallback or any(not r["ai_ready"] for r in context):
        return search_response(context, rpc, wid, fallback or "needs_indexing")
    if not requested <= {term for row in context for term in row["identifiers"]}:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    try:
        result = answer_from_evidence(body.question, context, rpc, gateway, wid)
    except AIError as error:
        if str(error) not in {"disabled", "quota_paused", "provider_quota", "provider_unavailable"}:
            raise
        return search_response(context, rpc, wid, str(error))
    return {**result, "retrieval": "hybrid"}
