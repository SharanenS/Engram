"""Read public package metadata for Phase 00; installs nothing and uses no project secrets."""

import argparse
import codecs
import json
import platform
import re
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener, HTTPSHandler


NPM = (
    "next", "react", "react-dom", "typescript", "@types/react",
    "@types/react-dom", "@types/three", "three", "react-force-graph-2d",
    "react-force-graph-3d",
)
PYPI = (
    "fastapi", "pydantic", "sqlalchemy", "psycopg", "alembic", "google-genai",
    "llama-index-core", "langgraph", "neo4j", "uv", "ruff", "mypy", "pytest",
)
OUTPUT = Path(__file__).resolve().parents[2] / "docs/development/FRAMEWORK_INVENTORY.json"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pypi_info(response):
    """Stop after the complete top-level info object, before release history.

    PyPI project JSON includes every historical distribution. Only the info
    member is needed here; decode complete JSON members within a 4 MiB prefix.
    """
    decoder = json.JSONDecoder()
    utf8 = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    consumed = 0
    while consumed < 4 * 1024 * 1024:
        chunk = response.read(min(16384, 4 * 1024 * 1024 - consumed))
        consumed += len(chunk)
        buffer += utf8.decode(chunk, final=not chunk)
        try:
            pos = len(buffer) - len(buffer.lstrip())
            if pos == len(buffer):
                raise json.JSONDecodeError("Incomplete object", buffer, pos)
            if buffer[pos] != "{":
                raise ValueError("Expected JSON object")
            pos += 1
            while True:
                pos = len(buffer) - len(buffer[pos:].lstrip())
                key, pos = decoder.raw_decode(buffer, pos)
                pos = len(buffer) - len(buffer[pos:].lstrip())
                if pos == len(buffer):
                    raise json.JSONDecodeError("Incomplete member", buffer, pos)
                if buffer[pos] != ":":
                    raise ValueError("Expected member separator")
                pos += 1
                pos = len(buffer) - len(buffer[pos:].lstrip())
                value, pos = decoder.raw_decode(buffer, pos)
                if key == "info":
                    if not isinstance(value, dict):
                        raise ValueError("Expected metadata object")
                    return value
                pos = len(buffer) - len(buffer[pos:].lstrip())
                if pos == len(buffer):
                    raise json.JSONDecodeError("Incomplete object", buffer, pos)
                if buffer[pos] != ",":
                    raise ValueError("Missing info object")
                pos += 1
        except json.JSONDecodeError:
            if not chunk:
                raise ValueError("Incomplete metadata") from None
    raise ValueError("Metadata prefix exceeds limit")


def fetch(item):
    ecosystem, name = item
    url = ("https://registry.npmjs.org/" + quote(name, safe="") + "/latest"
           if ecosystem == "npm" else "https://pypi.org/pypi/" + quote(name, safe="") + "/json")
    row = {"ecosystem": ecosystem, "package": name, "source": url}
    try:
        # A separate opener per request; fixed HTTPS destinations, no redirects,
        # verified certificates, one attempt and a bounded metadata response.
        opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "Engram-Phase00-Inventory/1.0"})
        with opener.open(request, timeout=10) as response:
            if ecosystem == "pypi":
                info = read_pypi_info(response)
            else:
                raw = response.read(4 * 1024 * 1024 + 1)
                if len(raw) > 4 * 1024 * 1024:
                    raise ValueError("Response too large")
                info = json.loads(raw)
        if canonical(info["name"]) != canonical(name):
            raise ValueError("Package identity mismatch")
        candidate = info["version"]
        if not isinstance(candidate, str) or not re.fullmatch(r"[A-Za-z0-9.+!-]{1,100}", candidate):
            raise ValueError("Invalid version metadata")
        row.update(status="metadata_received", candidate_version=candidate)
        if ecosystem == "npm":
            row.update(engines=info.get("engines", {}),
                       peer_dependencies=info.get("peerDependencies", {}),
                       peer_dependencies_meta=info.get("peerDependenciesMeta", {}),
                       dependencies=info.get("dependencies", {}),
                       deprecated=info.get("deprecated"))
        else:
            try:
                installed = version(name)
            except PackageNotFoundError:
                installed = None
            row.update(requires_python=info.get("requires_python"),
                       requires_dist=info.get("requires_dist") or [],
                       installed_validation_version=installed,
                       yanked=info.get("yanked", False))
    except HTTPError as error:
        row.update(status="blocked", category="HTTP", http_status=error.code)
    except (URLError, OSError, TimeoutError):
        row.update(status="blocked", category="network_DNS_or_TLS")
    except (ValueError, KeyError, TypeError):
        row.update(status="blocked", category="invalid_or_oversize_metadata")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true", help="Fetch only missing/blocked entries and preserve previous successful observations")
    args = parser.parse_args()
    packages = [("npm", name) for name in NPM] + [("pypi", name) for name in PYPI]
    preserved = {}
    if args.resume:
        try:
            previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
            preserved = {(r["ecosystem"], r["package"]): r for r in previous["packages"]
                         if r.get("status") == "metadata_received"}
            previous_observed = previous["observed_at_utc"]
            for row in preserved.values():
                row.setdefault("observed_at_utc", previous_observed)
        except (OSError, ValueError, KeyError, TypeError):
            print("BLOCKED: --resume requires a valid existing inventory; no requests made.")
            return 1
    pending = [item for item in packages if item not in preserved]
    print(f"Public metadata only: {len(pending)} requests maximum, four workers, no automatic retries.", flush=True)
    print("No package installation, provider calls or .env access.", flush=True)
    with ThreadPoolExecutor(max_workers=4) as executor:
        fetched = list(executor.map(fetch, pending))
    observed = datetime.now(timezone.utc).isoformat()
    for row in fetched:
        row["observed_at_utc"] = observed
    combined = dict(preserved)
    combined.update({(r["ecosystem"], r["package"]): r for r in fetched})
    rows = [combined[item] for item in packages]
    for row in rows:
        print(row["ecosystem"] + " " + row["package"] + ": " +
              row.get("candidate_version", "BLOCKED (" + row.get("category", "unknown") + ")"))
    report = {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "python_runtime": platform.python_version(),
        "purpose": "Candidate metadata; not a lockfile or compatibility/build/performance result.",
        "packages": rows,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    failures = sum(row["status"] == "blocked" for row in rows)
    print("Saved docs/development/FRAMEWORK_INVENTORY.json")
    print("BLOCKED: Some metadata unavailable." if failures else "PASS: Metadata collected; dependency resolution and runtime checks remain pending.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
