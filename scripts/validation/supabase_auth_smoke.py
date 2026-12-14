"""Synthetic Phase 00 Auth experiment. No email sends or secret output."""

import argparse
import json
import re
import secrets
import ssl
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from gemini_models import NoRedirect


def read_settings() -> dict[str, str]:
    required = {
        "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_TEST_A_EMAIL", "SUPABASE_TEST_A_PASSWORD",
        "SUPABASE_TEST_B_EMAIL", "SUPABASE_TEST_B_PASSWORD",
    }
    settings = {}
    for line in (Path(__file__).resolve().parents[2] / ".env").read_text(
        encoding="utf-8-sig"
    ).splitlines():
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or name not in required:
            continue
        if name in settings:
            raise ValueError("Duplicate setting")
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        settings[name] = value
    if set(settings) != required or not all(settings.values()):
        raise ValueError("Missing setting")
    settings["SUPABASE_URL"] = settings["SUPABASE_URL"].rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9]{20}\.supabase\.co", settings["SUPABASE_URL"]):
        raise ValueError("Unexpected API host")
    if not settings["SUPABASE_PUBLISHABLE_KEY"].startswith("sb_publishable_"):
        raise ValueError("Publishable key required")
    for label in ("A", "B"):
        if settings[f"SUPABASE_TEST_{label}_EMAIL"] != f"engram.phase00.{label.lower()}@example.com":
            raise ValueError("Dedicated synthetic users required")
    return settings


class AuthAPI:
    def __init__(self, settings):
        import certifi
        self.settings = settings
        self.requests = 0
        self.opener = build_opener(
            NoRedirect(), HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where()))
        )

    def call(self, method, path, payload=None, token=None):
        allowed = {"/token?grant_type=password", "/token?grant_type=refresh_token", "/user", "/logout?scope=local"}
        if path not in allowed or self.requests >= 16:
            raise ValueError("Request not allowed or budget exhausted")
        self.requests += 1
        headers = {
            "apikey": self.settings["SUPABASE_PUBLISHABLE_KEY"],
            "Content-Type": "application/json", "Accept": "application/json",
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        request = Request(
            self.settings["SUPABASE_URL"] + "/auth/v1" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers=headers, method=method,
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                body = response.read(1_000_000)
                return response.status, json.loads(body) if body else {}
        except HTTPError as error:
            try:
                body = json.loads(error.read(100_000))
            except (ValueError, UnicodeError):
                body = {}
            return error.code, body


def require(condition):
    if not condition:
        raise AssertionError("Validation failed")


def malformed_token_rejected(status, body):
    # Supabase Auth may reject malformed JWTs as 403 bad_jwt, not only 401.
    # An unrelated denial or a successful response is not evidence of JWT rejection.
    return (
        status in (401, 403)
        and isinstance(body, dict)
        and body.get("error_code", body.get("code")) == "bad_jwt"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnose-invalid-token", action="store_true")
    args = parser.parse_args()
    try:
        settings = read_settings()
        api = AuthAPI(settings)
    except (OSError, UnicodeError, ValueError, ImportError):
        print("BLOCKED: Check the six Auth settings in .env and install validation requirements.")
        return 1
    if args.diagnose_invalid_token:
        # One request; no sign-in, refresh or test-session creation.
        try:
            status, body = api.call("GET", "/user", token="invalid-phase00-token")
            code = body.get("error_code", body.get("code")) if isinstance(body, dict) else None
            known = {"bad_jwt", "no_authorization", "session_not_found", "user_not_found"}
            print(f"Malformed-token diagnostic HTTP status: {status}.")
            print("Provider category: " + (code if isinstance(code, str) and code in known else "not recognized or not supplied") + ".")
            print("Diagnostic observation only; full Auth suite has not passed.")
            return 0
        except (OSError, ValueError, TypeError):
            print("BLOCKED: Diagnostic request failed; no response body printed.")
            return 1
    sessions = {}
    failed = False
    stage = "synthetic sign-in and identity"
    try:
        ids = {}
        for label in ("A", "B"):
            status, session = api.call("POST", "/token?grant_type=password", {
                "email": settings[f"SUPABASE_TEST_{label}_EMAIL"],
                "password": settings[f"SUPABASE_TEST_{label}_PASSWORD"],
            })
            require(status == 200 and isinstance(session, dict))
            sessions[label] = session
            require(isinstance(session.get("access_token"), str) and session.get("access_token"))
            require(isinstance(session.get("refresh_token"), str) and session.get("refresh_token"))
            status, user = api.call("GET", "/user", token=session["access_token"])
            require(status == 200 and user.get("email") == settings[f"SUPABASE_TEST_{label}_EMAIL"])
            require(user.get("id") and user["id"] == session.get("user", {}).get("id"))
            ids[label] = user["id"]
            print(f"PASS: Synthetic user {label} signed in and server identity matched.")
        require(ids["A"] != ids["B"])
        print("PASS: A and B are distinct authenticated users.")

        stage = "invalid password rejection"
        status, error = api.call("POST", "/token?grant_type=password", {
            "email": settings["SUPABASE_TEST_A_EMAIL"], "password": secrets.token_urlsafe(48),
        })
        require(status == 400 and error.get("error_code", error.get("code")) == "invalid_credentials")
        print("PASS: Incorrect password rejected as invalid credentials.")

        stage = "malformed access token rejection"
        status, error = api.call("GET", "/user", token="invalid-phase00-token")
        require(malformed_token_rejected(status, error))
        print(f"PASS: Malformed access token rejected (HTTP {status}, bad_jwt).")

        stage = "session refresh"
        status, refreshed = api.call("POST", "/token?grant_type=refresh_token", {
            "refresh_token": sessions["A"]["refresh_token"],
        })
        require(status == 200 and refreshed.get("user", {}).get("id") == ids["A"])
        sessions["A"] = refreshed
        require(refreshed.get("access_token") and refreshed.get("refresh_token"))
        print("PASS: Refresh returned a session for the same user.")

        stage = "logout and refresh revocation"
        status, _ = api.call("POST", "/logout?scope=local", token=refreshed["access_token"])
        require(status in (200, 204))
        status, error = api.call("POST", "/token?grant_type=refresh_token", {
            "refresh_token": refreshed["refresh_token"],
        })
        require(status in (400, 401) and error.get("error_code", error.get("code")) in {
            "refresh_token_not_found", "session_not_found", "refresh_token_already_used",
        })
        sessions.pop("A")
        print("PASS: Logout revoked the session's refresh capability.")
    except (AssertionError, ValueError, TypeError, AttributeError, KeyError):
        print(f"FAIL: {stage}. No credentials, tokens or response bodies printed.")
        failed = True
    except (URLError, OSError, TimeoutError):
        print(f"BLOCKED: Network/TLS failure during {stage}. No automatic retry.")
        failed = True
    finally:
        for label, session in sessions.items():
            try:
                status, _ = api.call("POST", "/logout?scope=local", token=session.get("access_token"))
                if status not in (200, 204):
                    raise ValueError("Cleanup failed")
            except (ValueError, OSError, TypeError, AttributeError):
                print(f"BLOCKED: Session cleanup for synthetic user {label} not confirmed.")
                failed = True
        print(f"Auth requests attempted: {api.requests}; no automatic retries.")
    if failed:
        return 1
    print("PASS: Auth smoke checks and test-session cleanup completed.")
    print("Existing access JWTs may remain valid until expiry; immediate application revocation is untested.")
    print("Email verification/reset delivery, RLS and private Storage remain untested.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
