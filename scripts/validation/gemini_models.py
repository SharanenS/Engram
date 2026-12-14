"""Phase 00 read-only model discovery; no generation, embeddings or secret output."""

import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_key() -> str | None:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    try:
        entries = [
            line.partition("=")[2].strip()
            for line in env_path.read_text(encoding="utf-8-sig").splitlines()
            if line.partition("=")[0].strip() == "GEMINI_API_KEY"
        ]
    except (OSError, UnicodeError):
        print("BLOCKED: Cannot read the local .env file.")
        return None
    if len(entries) != 1:
        print("BLOCKED: Set exactly one GEMINI_API_KEY entry in .env.")
        return None
    key = entries[0]
    if len(key) >= 2 and key[0] in ("'", '"') and key[-1] == key[0]:
        key = key[1:-1]
    if not key or key == "your_actual_key_here" or any(c.isspace() for c in key):
        print("BLOCKED: The local API key is missing or malformed.")
        return None
    return key


def main() -> int:
    key = load_key()
    if key is None:
        return 1

    opener = build_opener(NoRedirect())
    models = []
    token = None
    try:
        for _ in range(5):
            params = {"pageSize": 100}
            if token:
                params["pageToken"] = token
            request = Request(
                "https://generativelanguage.googleapis.com/v1beta/models?"
                + urlencode(params),
                headers={"x-goog-api-key": key, "Accept": "application/json"},
            )
            with opener.open(request, timeout=10) as response:
                payload = json.load(response)
            models.extend(payload.get("models", []))
            token = payload.get("nextPageToken")
            if not token:
                break
        if token:
            print("BLOCKED: Pagination exceeded the five-request discovery limit.")
            return 1
    except HTTPError as error:
        print(f"BLOCKED: Gemini model listing returned HTTP {error.code}.")
        print("No response body or credentials printed. No automatic retry.")
        return 1
    except (URLError, TimeoutError, OSError):
        print("BLOCKED: Network/DNS/TLS connection failed or timed out.")
        return 1
    except (ValueError, TypeError, AttributeError):
        print("BLOCKED: Unexpected model-list response format.")
        return 1

    print("PASS: Authenticated model listing completed.")
    print("Discovery does not verify free eligibility, quotas or successful inference.")
    for model in models:
        name = model.get("name", "")
        if "gemini" in name and ("lite" in name or "embedding" in name):
            print(json.dumps({
                "name": name,
                "displayName": model.get("displayName"),
                "supportedGenerationMethods": model.get("supportedGenerationMethods", []),
            }, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
