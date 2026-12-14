"""Isolated Phase 00 experiment, not the production AI gateway.

At most one synthetic generation and one embedding request; no retries/fallbacks.
Run only with the Engram project still on its confirmed Free tier.
"""

import argparse
import json
import math
import sys
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from gemini_models import NoRedirect, load_key


def request_json(key: str, operation: str, payload: dict) -> dict:
    # Only these two operations can receive the credential.
    allowed = {
        "gemini-3.1-flash-lite:generateContent",
        "gemini-embedding-001:embedContent",
    }
    if operation not in allowed:
        raise ValueError("Operation not allowed")
    request = Request(
        "https://generativelanguage.googleapis.com/v1beta/models/" + operation,
        data=json.dumps(payload).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        method="POST",
    )
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError("Unexpected response")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.confirm_free_tier:
        print("BLOCKED: Confirm the Engram project is still Free tier before running.")
        return 1
    key = load_key()
    if key is None:
        return 1
    print("Synthetic-only experiment. Maximum two requests. No retries or paid fallback.")
    stage = "structured generation"
    try:
        start = perf_counter()
        generated = request_json(key, "gemini-3.1-flash-lite:generateContent", {
            "contents": [{"role": "user", "parts": [{"text": (
                "Extract these facts as JSON only: synthetic incident SYN-001 affected "
                "the payments component. Its preventive rule requires idempotency."
            )}]}],
            "generationConfig": {
                "maxOutputTokens": 1024,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "incident_id": {"type": "STRING"},
                        "component": {"type": "STRING"},
                        "requires_idempotency": {"type": "BOOLEAN"},
                    },
                    "required": ["incident_id", "component", "requires_idempotency"],
                },
            },
        })
        candidates = generated.get("candidates", [])
        if len(candidates) != 1 or candidates[0].get("finishReason") != "STOP":
            raise ValueError("Generation incomplete")
        parts = candidates[0].get("content", {}).get("parts", [])
        parsed = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
        if (not isinstance(parsed, dict)
                or set(parsed) != {"incident_id", "component", "requires_idempotency"}
                or parsed["incident_id"] != "SYN-001"
                or parsed["component"] != "payments"
                or parsed["requires_idempotency"] is not True):
            raise ValueError("Incorrect structured facts")
        print(f"PASS: gemini-3.1-flash-lite structured JSON and expected facts ({perf_counter()-start:.2f}s).")
        usage = generated.get("usageMetadata", {})
        print("Generation token usage: " + json.dumps({
            k: usage[k] for k in (
                "promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount"
            ) if k in usage
        }))

        stage = "embedding"
        start = perf_counter()
        embedded = request_json(key, "gemini-embedding-001:embedContent", {
            "model": "models/gemini-embedding-001",
            "content": {"parts": [{"text": "Synthetic lesson: payment retries require idempotency."}]},
            "taskType": "RETRIEVAL_DOCUMENT",
            "outputDimensionality": 768,
        })
        values = embedded.get("embedding", {}).get("values", [])
        if (len(values) != 768
                or not all(type(v) in (int, float) and math.isfinite(v) for v in values)
                or not any(v != 0 for v in values)):
            raise ValueError("Invalid embedding")
        norm = math.sqrt(sum(v*v for v in values))
        print(f"PASS: gemini-embedding-001 returned a nonzero vector of 768 finite values ({perf_counter()-start:.2f}s).")
        print(f"Embedding L2 norm: {norm:.6f}; retrieval normalization remains to be implemented.")
        print("Embedding token usage: not exposed by this endpoint; do not treat as zero.")
        print("PASS: Both Phase 00 Gemini smoke checks completed. This is not a quality benchmark.")
        return 0
    except HTTPError as error:
        print(f"BLOCKED: {stage} returned HTTP {error.code}. No automatic retry.")
    except (URLError, TimeoutError, OSError):
        print(f"BLOCKED: {stage} network/DNS/TLS failure or timeout. No automatic retry.")
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        print(f"FAIL: {stage} response did not pass validation. No response body printed.")
    print("Requests already attempted may consume quota. Do not repeatedly rerun on failure.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
