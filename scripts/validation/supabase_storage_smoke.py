"""Phase 00 private Storage experiment with scoped policies and API-only file cleanup.

Uses only the dedicated engram-phase00-private bucket. Never deletes other data.
Policies persist briefly so Storage API requests can see them, then are removed.
"""

import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID, uuid4

from supabase_auth_smoke import AuthAPI, read_settings as auth_settings, require
from supabase_connection import read_settings as database_settings

BUCKET = "engram-phase00-private"


class StorageAPI:
    def __init__(self, auth):
        self.auth = auth
        self.requests = 0
        self.allowed = set()
        self.last_status = None

    def call(self, method, path, token=None, data=None, content_type="application/json"):
        if (method, path) not in self.allowed or self.requests >= 24:
            raise ValueError("Request not allowed or budget exhausted")
        self.requests += 1
        headers = {"apikey": self.auth.settings["SUPABASE_PUBLISHABLE_KEY"], "Content-Type": content_type}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(self.auth.settings["SUPABASE_URL"] + "/storage/v1" + path,
                      data=data, headers=headers, method=method)
        try:
            with self.auth.opener.open(req, timeout=15) as response:
                self.last_status = response.status
                return response.status, response.read(1_000_000)
        except HTTPError as error:
            self.last_status = error.code
            return error.code, error.read(100_000)


def main() -> int:
    try:
        import certifi
        import psycopg
        from psycopg import sql
        settings = auth_settings()
        db = database_settings()
        require(settings["SUPABASE_URL"].split("//")[1].split(".")[0] == db["SUPABASE_DB_USER"].split(".", 1)[1])
        cert = db.get("SUPABASE_DB_SSLROOTCERT")
        if cert:
            cert = Path(cert)
            if not cert.is_absolute():
                cert = Path(__file__).resolve().parents[2] / cert
            cert = str(cert.resolve())
        else:
            cert = certifi.where()
        auth = AuthAPI(settings)
        storage = StorageAPI(auth)
    except (ImportError, OSError, ValueError, AssertionError, IndexError):
        print("BLOCKED: Check validation requirements and matching Auth/database settings.")
        return 1

    sessions = {}
    paths = {}
    attempted_paths = set()
    policies = []
    connection = None
    failed = False
    stage = "private bucket inspection"
    run = uuid4().hex
    print("Synthetic fixture run: " + run + ".")
    payload = ("Engram synthetic Phase 00 Storage probe " + run).encode()
    try:
        connection = psycopg.connect(
            host=db["SUPABASE_DB_HOST"], port=5432, dbname=db["SUPABASE_DB_NAME"],
            user=db["SUPABASE_DB_USER"], password=db["SUPABASE_DB_PASSWORD"],
            sslmode="verify-full", sslrootcert=cert, connect_timeout=10, autocommit=True,
            application_name="engram_phase00_storage",
        )
        # Writes below only create/drop specifically named test policies.
        with connection.cursor() as cursor:
            cursor.execute("SELECT public FROM storage.buckets WHERE id = %s", (BUCKET,))
            require(cursor.fetchone() == (False,))
        print("PASS: Dedicated test bucket exists and is private.")
        stage = "synthetic sign-in"
        for label in ("A", "B"):
            status, session = auth.call("POST", "/token?grant_type=password", {
                "email": settings[f"SUPABASE_TEST_{label}_EMAIL"],
                "password": settings[f"SUPABASE_TEST_{label}_PASSWORD"],
            })
            require(status == 200)
            sessions[label] = session
            status, user = auth.call("GET", "/user", token=session["access_token"])
            require(status == 200 and user.get("email") == settings[f"SUPABASE_TEST_{label}_EMAIL"])
            owner = str(UUID(user["id"]))
            paths[label] = f"{owner}/{run}/probe.txt"
        require(paths["A"] != paths["B"])

        stage = "scoped temporary policy setup"
        predicate = sql.SQL("bucket_id = {} AND split_part(name, '/', 1) = (SELECT auth.uid())::text AND split_part(name, '/', 2) = {}").format(sql.Literal(BUCKET), sql.Literal(run))
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '5s'")
                for command in ("SELECT", "INSERT", "DELETE"):
                    policy = "phase00_" + run + "_" + command.lower()
                    clause = "WITH CHECK" if command == "INSERT" else "USING"
                    cursor.execute(sql.SQL("CREATE POLICY {} ON storage.objects FOR {} TO authenticated {} ({})").format(
                        sql.Identifier(policy), sql.SQL(command), sql.SQL(clause), predicate))
                    policies.append(policy)
        # These policies grant access only within this run and each authenticated UID.
        object_paths = {label: "/object/" + BUCKET + "/" + path for label, path in paths.items()}
        bad_path = paths["A"].replace("probe.txt", "forbidden.txt")
        download_paths = {label: "/object/authenticated/" + BUCKET + "/" + path for label, path in paths.items()}
        storage.allowed = {("POST", path) for path in object_paths.values()}
        storage.allowed |= {("GET", path) for path in download_paths.values()}
        storage.allowed |= {("POST", "/object/"+BUCKET+"/"+bad_path), ("DELETE", "/object/"+BUCKET),
                            ("GET", "/object/public/"+BUCKET+"/"+paths["A"])}
        for label in ("A", "B"):
            stage = f"owner {label} upload/download"
            attempted_paths.add((label, paths[label]))
            status, _ = storage.call("POST", object_paths[label], sessions[label]["access_token"], payload, "text/plain")
            require(status in (200, 201))
            status, body = storage.call("GET", download_paths[label], sessions[label]["access_token"])
            require(status == 200 and body == payload)
            print(f"PASS: User {label} uploaded and downloaded own synthetic file.")
        for reader, owner in (("A", "B"), ("B", "A")):
            stage = "cross-user download denial"
            status, body = storage.call("GET", download_paths[owner], sessions[reader]["access_token"])
            require(status in (400, 401, 403, 404) and body != payload)
        print("PASS: Cross-user downloads denied in both directions.")
        stage = "anonymous and public-URL denial"
        for path in (download_paths["A"], "/object/public/"+BUCKET+"/"+paths["A"]):
            status, body = storage.call("GET", path)
            require(status in (400, 401, 403, 404) and body != payload)
        print("PASS: Anonymous and public-URL reads denied.")
        stage = "cross-user upload denial"
        attempted_paths.add(("A", bad_path))
        status, _ = storage.call("POST", "/object/"+BUCKET+"/"+bad_path, sessions["B"]["access_token"], payload, "text/plain")
        require(status in (400, 401, 403))
        print("PASS: User B cannot upload into user A's path.")
        stage = "cross-user deletion denial"
        status, _ = storage.call("DELETE", "/object/"+BUCKET, sessions["B"]["access_token"],
                                 json.dumps({"prefixes": [paths["A"]]}).encode())
        require(status in (200, 400, 401, 403, 404))
        status, body = storage.call("GET", download_paths["A"], sessions["A"]["access_token"])
        require(status == 200 and body == payload)
        print("PASS: User B cannot delete user A's file; owner still downloads it.")
    except (psycopg.Error, OSError, ValueError, AssertionError, KeyError, TypeError, AttributeError):
        print(f"FAIL/BLOCKED: {stage}; last Storage HTTP status {storage.last_status}.")
        print("No credentials, tokens, file contents or provider error bodies printed.")
        failed = True
    finally:
        # File deletion MUST use Storage API, never direct storage.objects deletion.
        for label, path in sorted(attempted_paths):
            try:
                status, _ = storage.call("DELETE", "/object/"+BUCKET, sessions[label]["access_token"],
                                         json.dumps({"prefixes": [path]}).encode())
                require(status == 200)
            except (OSError, ValueError, AssertionError, KeyError, TypeError):
                print("BLOCKED: A test file's API cleanup is unconfirmed; inspect dedicated test bucket.")
                failed = True
        if connection is not None:
            try:
                with connection.cursor() as cursor:
                    for _, path in attempted_paths:
                        cursor.execute("SELECT count(*) FROM storage.objects WHERE bucket_id = %s AND name = %s", (BUCKET, path))
                        require(cursor.fetchone() == (0,))
                print("PASS: Test-object metadata absence confirmed after API cleanup.")
            except (psycopg.Error, AssertionError, TypeError):
                print("BLOCKED: Test-object absence is unconfirmed; preserve bucket for inspection.")
                failed = True
            finally:
                try:
                    with connection.transaction():
                        with connection.cursor() as cursor:
                            cursor.execute("SET LOCAL statement_timeout = '5s'")
                            for policy in policies:
                                cursor.execute(sql.SQL("DROP POLICY IF EXISTS {} ON storage.objects").format(sql.Identifier(policy)))
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT count(*) FROM pg_policies WHERE schemaname='storage' AND tablename='objects' AND policyname = ANY(%s)", (policies,))
                        require(cursor.fetchone() == (0,))
                    print("PASS: Test-policy cleanup confirmed.")
                except (psycopg.Error, AssertionError, TypeError):
                    print("BLOCKED: Test-policy cleanup is unconfirmed; inspect policies for the printed fixture run.")
                    failed = True
                connection.close()
        for session in sessions.values():
            try:
                status, _ = auth.call("POST", "/logout?scope=local", token=session["access_token"])
                require(status in (200, 204))
            except (OSError, ValueError, AssertionError, KeyError, TypeError):
                print("BLOCKED: A synthetic test session's logout is unconfirmed.")
                failed = True
    print(f"Requests attempted: Auth {auth.requests}, Storage {storage.requests}; no automatic retries.")
    if failed:
        return 1
    print("PASS: Private Storage smoke completed; empty test bucket remains for manual deletion.")
    print("This tests prototype UID-scoped policies, not the final workspace/source authorization model.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
