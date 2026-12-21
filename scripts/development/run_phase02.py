"""Explicit local launcher: export only public Supabase settings, never setup secrets."""

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=("api", "web", "build", "worker"))
    parser.add_argument("--api-port", type=int, default=8001)
    parser.add_argument("--web-port", type=int, default=58240)
    parser.add_argument("--no-ai", action="store_true", help="Disable model calls in this runtime only")
    parser.add_argument(
        "--once", action="store_true", help="Worker: process at most one job"
    )
    parser.add_argument(
        "--retry-cleanup", help="Worker: requeue one failed cleanup job UUID"
    )
    args = parser.parse_args()
    raw = (ROOT / ".env").read_text(encoding="utf-8-sig")
    private_values = {}
    for line in raw.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            private_values[key.strip()] = value.strip().strip("\"'")
    graph_service = args.service == "worker" or (
        args.service == "api"
        and private_values.get("ENGRAM_GRAPH_READ_ENABLED", "").lower() == "true"
    )
    values = {}
    for line in raw.splitlines():
        key, separator, value = line.partition("=")
        allowed = ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY") + (
            (
                "ENGRAM_SMTP_HOST",
                "ENGRAM_SMTP_PORT",
                "ENGRAM_SMTP_USERNAME",
                "ENGRAM_SMTP_PASSWORD",
                "ENGRAM_SMTP_FROM",
            )
            if args.service == "api"
            else ()
        )
        if args.service in ("api", "worker"):
            allowed += (
                "GEMINI_API_KEY",
                "ENGRAM_AI_ENABLED",
                "ENGRAM_AI_FREE_TIER_CONFIRMED",
                "ENGRAM_GRAPH_EXTRACTION_ENABLED",
                "ENGRAM_GRAPH_READ_ENABLED",
            )
        if args.service == "worker":
            allowed += (
                "ENGRAM_WORKER_EMAIL",
                "ENGRAM_WORKER_PASSWORD",
                "ENGRAM_GRAPH_PROJECTION_ENABLED",
            )
        if graph_service:
            allowed += (
                "NEO4J_URI",
                "NEO4J_USERNAME",
                "NEO4J_PASSWORD",
                "ENGRAM_NEO4J_DATABASE",
                "ENGRAM_NEO4J_TRANSPORT",
            )
        if separator and key.strip() in allowed:
            value = value.strip()
            if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
                value = value[1:-1]
            values[key.strip()] = value
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("SUPABASE_", "GEMINI_", "NEO4J_", "ENGRAM_MIGRATION_"))
        and (args.service == "api" or not key.startswith("ENGRAM_SMTP_"))
        and (args.service == "worker" or not key.startswith("ENGRAM_WORKER_"))
        and (graph_service or not key.startswith("ENGRAM_NEO4J_"))
        and (args.service == "worker" or key != "ENGRAM_GRAPH_PROJECTION_ENABLED")
    }
    # Keep unrelated shell tracing hooks/credentials out of application processes.
    for key in list(environment):
        if key.startswith(("OTEL_", "LANGSMITH_", "LANGCHAIN_")) or key in (
            "PYTHONPATH",
            "PYTHONSTARTUP",
        ):
            environment.pop(key, None)
    environment.update(
        {
            "OTEL_SDK_DISABLED": "true",
            "LANGSMITH_TRACING": "false",
            "LANGCHAIN_TRACING_V2": "false",
        }
    )
    environment.update(
        {
            "ENGRAM_SUPABASE_URL": values["SUPABASE_URL"],
            "ENGRAM_SUPABASE_PUBLISHABLE_KEY": values["SUPABASE_PUBLISHABLE_KEY"],
            "ENGRAM_PORT": str(args.api_port),
            "ENGRAM_WEB_ORIGIN": f"http://localhost:{args.web_port}",
            "ENGRAM_API_ORIGIN": f"http://127.0.0.1:{args.api_port}",
        }
    )
    if args.service in ("api", "worker"):
        environment.update(
            {
                key: value
                for key, value in values.items()
                if key.startswith("ENGRAM_AI_")
                or key
                in ("ENGRAM_GRAPH_EXTRACTION_ENABLED", "ENGRAM_GRAPH_READ_ENABLED")
            }
        )
        environment["ENGRAM_GEMINI_API_KEY"] = values.get("GEMINI_API_KEY", "")
        environment["ENGRAM_GRAPH_READ_ENABLED"] = values.get(
            "ENGRAM_GRAPH_READ_ENABLED", "false"
        )
    else:
        for key in (
            "ENGRAM_GEMINI_API_KEY",
            "ENGRAM_AI_ENABLED",
            "ENGRAM_AI_FREE_TIER_CONFIRMED",
        ):
            environment.pop(key, None)
    if args.service == "api":
        environment.update(
            {
                key: value
                for key, value in values.items()
                if key.startswith("ENGRAM_SMTP_")
            }
        )
    if args.service == "worker":
        environment.update(
            {
                key: value
                for key, value in values.items()
                if key.startswith(("ENGRAM_WORKER_", "ENGRAM_GRAPH_PROJECTION_"))
            }
        )
    if args.service == "worker" or (
        args.service == "api"
        and values.get("ENGRAM_GRAPH_READ_ENABLED", "").lower() == "true"
    ):
        environment.update(
            {
                key: value
                for key, value in values.items()
                if key.startswith("ENGRAM_NEO4J_")
            }
        )
        for field in ("URI", "USERNAME", "PASSWORD"):
            if "NEO4J_" + field in values:
                environment["ENGRAM_NEO4J_" + field] = values["NEO4J_" + field]
    for key in list(environment):
        if key.startswith("ENGRAM_PREVENTION_"):
            environment.pop(key, None)
    if args.service in ("api", "worker"):
        for key in ("ENGRAM_PREVENTION_ENABLED", "ENGRAM_PREVENTION_AI_ENABLED"):
            environment[key] = private_values.get(key, "false")
    # GitHub credentials are server-only, never exported to the frontend build/runtime.
    for key in list(environment):
        if key.startswith("ENGRAM_GITHUB_"):
            environment.pop(key, None)
    if args.service in ("api", "worker"):
        allowed_github = {"ENGRAM_GITHUB_ENABLED", "ENGRAM_GITHUB_APP_ID", "ENGRAM_GITHUB_PRIVATE_KEY_FILE"}
        if args.service == "api":
            allowed_github.update({"ENGRAM_GITHUB_CLIENT_ID", "ENGRAM_GITHUB_CLIENT_SECRET", "ENGRAM_GITHUB_WEBHOOK_SECRET", "ENGRAM_GITHUB_INGEST_KEY"})
        environment.update({key: private_values[key] for key in allowed_github if key in private_values})
    if args.no_ai and args.service in ("api", "worker"):
        environment["ENGRAM_AI_ENABLED"] = "false"
        environment["ENGRAM_GRAPH_EXTRACTION_ENABLED"] = "false"
        environment["ENGRAM_PREVENTION_AI_ENABLED"] = "false"
        environment.pop("ENGRAM_GEMINI_API_KEY", None)
    bypass = environment.get("NO_PROXY", environment.get("no_proxy", ""))
    environment["NO_PROXY"] = environment["no_proxy"] = bypass + ",localhost,127.0.0.1"
    if args.service == "api":
        command = [str(ROOT / "apps/backend/.venv/Scripts/engram-api.exe")]
        cwd = ROOT
    elif args.service == "worker":
        command = [
            str(ROOT / "apps/backend/.venv/Scripts/python.exe"),
            "-c",
            "from engram.workers.main import main; main()",
        ]
        if args.once:
            command.append("--once")
        if args.retry_cleanup:
            command.extend(("--retry-cleanup", args.retry_cleanup))
        cwd = ROOT
    else:
        command = (
            ["node", "run-next.mjs", "build", "--webpack"]
            if args.service == "build"
            else [
                "node",
                "run-next.mjs",
                "start",
                "--hostname",
                "127.0.0.1",
                "--port",
                str(args.web_port),
            ]
        )
        cwd = ROOT / "apps/web"
    raise SystemExit(subprocess.call(command, cwd=cwd, env=environment))


if __name__ == "__main__":
    main()
