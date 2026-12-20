"""Real PostgreSQL role/RLS contract. Claim injection is test-harness-only."""

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


def execute_static_contract(connection, statement):
    # Trusted repository SQL has no bind arguments. Passing even an empty
    # parameter map makes psycopg parse literal LIKE '%' as a placeholder.
    # Keep this option local to the fixture call; application queries stay bound.
    return connection.exec_driver_sql(statement, execution_options={"no_parameters": True})


def execute_isolated_contract(connection, statement):
    # Fixtures deliberately change global policies/quotas. Restore the shared
    # migrated baseline after each contract, including on assertion failure.
    savepoint = connection.begin_nested()
    try:
        execute_static_contract(connection, statement)
    finally:
        savepoint.rollback()


@pytest.mark.parametrize("fail", [False, True])
def test_contract_fixture_changes_rollback_without_losing_baseline(monkeypatch, fail):
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("CREATE TABLE fixture_state (value INTEGER)")
                connection.exec_driver_sql("INSERT INTO fixture_state VALUES (1)")
                if fail:

                    def change_then_fail(connection, statement):
                        connection.exec_driver_sql(statement)
                        raise RuntimeError("Synthetic contract assertion")

                    monkeypatch.setattr(
                        sys.modules[__name__], "execute_static_contract", change_then_fail
                    )
                    with pytest.raises(RuntimeError, match="Synthetic contract assertion"):
                        execute_isolated_contract(
                            connection, "INSERT INTO fixture_state VALUES (2)"
                        )
                else:
                    execute_isolated_contract(connection, "INSERT INTO fixture_state VALUES (2)")
                assert connection.exec_driver_sql(
                    "SELECT value FROM fixture_state"
                ).scalars().all() == [1]
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_static_contract_preserves_percent_literals_without_driver_parameters(monkeypatch):
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as connection:

            def reject_parameterized_execution(*args, **kwargs):
                raise AssertionError("Static fixture must use the no-parameters driver path")

            monkeypatch.setattr(engine.dialect, "do_execute", reject_parameterized_execution)
            result = execute_static_contract(connection, "SELECT 'The synthetic%', 7 % 4")
            assert tuple(result.one()) == ("The synthetic%", 3)
    finally:
        engine.dispose()


def exercise(connection):
    users = [str(uuid4()) for _ in range(3)]
    sessions = {u: str(uuid4()) for u in users}
    issued = int(time.time())
    emails = {u: f"phase02-{u}@example.com" for u in users}
    for user in users:
        connection.execute(
            text("INSERT INTO auth.users(id,email,email_confirmed_at) VALUES (:id,:email,now())"),
            {"id": user, "email": emails[user]},
        )

    def as_user(user):
        connection.exec_driver_sql("RESET ROLE")
        claims = {
            "sub": user,
            "session_id": sessions[user],
            "role": "authenticated",
            "iat": issued,
            "email": emails[user],
        }
        connection.execute(
            text("SELECT set_config('request.jwt.claims',:claims,true)"),
            {"claims": json.dumps(claims)},
        )
        connection.exec_driver_sql("SET LOCAL ROLE authenticated")

    def rpc(action, body=None):
        return connection.execute(
            text("SELECT public.engram_workspace(:action,cast(:body as jsonb))"),
            {"action": action, "body": json.dumps(body or {})},
        ).scalar_one()

    def denied(action, body):
        with pytest.raises(DBAPIError):
            with connection.begin_nested():
                rpc(action, body)

    a, b, c = users
    as_user(a)
    empty = rpc("snapshot")
    assert empty["workspaces"] == []
    assert empty["profile"]["theme"] == "dark"
    wa = rpc("create", {"name": "Synthetic A"})["id"]
    own = rpc("snapshot")
    assert own["workspaces"][0]["id"] == wa
    assert own["workspaces"][0]["name"] == "Synthetic A"
    assert own["workspaces"][0]["owner_id"] == a
    rpc("profile", {"display_name": "Synthetic A", "theme": "light"})
    assert rpc("snapshot")["profile"]["theme"] == "light"
    as_user(b)
    wb = rpc("create", {"name": "Synthetic B"})["id"]
    assert [w["id"] for w in rpc("snapshot")["workspaces"]] == [wb]
    assert connection.execute(text("SELECT id FROM workspace.workspaces")).scalars().all() == [
        __import__("uuid").UUID(wb)
    ]
    denied("rename", {"workspace_id": wa, "name": "Attack"})
    denied("members", {"workspace_id": wa})
    with pytest.raises(DBAPIError):
        with connection.begin_nested():
            connection.execute(
                text("INSERT INTO workspace.memberships(workspace_id,user_id) VALUES (:w,:u)"),
                {"w": wa, "u": b},
            )
    as_user(a)
    secret = hashlib.sha256(uuid4().bytes).hexdigest()
    rpc("invite", {"workspace_id": wa, "email": emails[b], "token_hash": secret})
    as_user(c)
    denied("accept", {"token_hash": secret})
    as_user(b)
    assert rpc("accept", {"token_hash": secret})["id"] == wa
    denied("accept", {"token_hash": secret})
    denied("invite", {"workspace_id": wa, "email": emails[c], "token_hash": "a" * 64})
    as_user(a)
    invitations = rpc("invitations", {"workspace_id": wa})
    assert len(invitations) == 1 and "token_hash" not in invitations[0]
    denied("remove_member", {"workspace_id": wa, "user_id": a})
    rpc("remove_member", {"workspace_id": wa, "user_id": b})
    as_user(b)
    denied("members", {"workspace_id": wa})
    assert len(rpc("snapshot")["workspaces"]) == 1
    rpc("revoke_session")
    denied("snapshot", {})
    as_user(a)
    rpc("revoke_all")
    denied("snapshot", {})
    connection.exec_driver_sql("RESET ROLE")
    connection.exec_driver_sql("SET LOCAL ROLE anon")
    with pytest.raises(DBAPIError):
        with connection.begin_nested():
            rpc("snapshot")
    connection.exec_driver_sql("RESET ROLE")
    return (
        "RLS reads/direct writes, tenant isolation, invite recipient/replay/owner, "
        "live membership and session revocation"
    )


def test_postgresql_tenant_contract():
    url = os.environ.get("ENGRAM_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set an isolated local PostgreSQL test URL")
    engine = create_engine(url)
    if engine.url.host not in ("localhost", "127.0.0.1") or engine.url.database != "engram_test":
        raise ValueError("Only the isolated local engram_test database is allowed")
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.exec_driver_sql(
                "CREATE SCHEMA auth; CREATE ROLE anon; CREATE ROLE authenticated;"
            )
            connection.exec_driver_sql(
                "CREATE TABLE auth.users("
                "id uuid PRIMARY KEY,email text,email_confirmed_at timestamptz);"
            )
            connection.exec_driver_sql(
                "CREATE SCHEMA storage; "
                "CREATE TABLE storage.buckets(id text PRIMARY KEY,public boolean); "
                "INSERT INTO storage.buckets VALUES ('engram-documents',false); "
                "CREATE TABLE storage.objects("
                "id uuid DEFAULT gen_random_uuid(),bucket_id text,name text); "
                "ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY; "
                "GRANT USAGE ON SCHEMA storage TO authenticated; "
                "GRANT SELECT,INSERT,DELETE ON storage.objects TO authenticated;"
            )
            connection.exec_driver_sql("""
              CREATE FUNCTION auth.jwt() RETURNS jsonb LANGUAGE sql STABLE AS
              $$ SELECT coalesce(nullif(current_setting('request.jwt.claims',true),''),
                '{}')::jsonb $$;
              CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS
              $$ SELECT (auth.jwt()->>'sub')::uuid $$;""")
            config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            exercise(connection)
            contract = (
                Path(__file__).resolve().parents[3] / "scripts/validation/phase03_documents.sql"
            )
            execute_isolated_contract(connection, contract.read_text(encoding="utf-8"))
            execute_isolated_contract(
                connection, (contract.parent / "phase04_rag.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase05_hybrid.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase06_graph.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase07_graph.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase08_chat.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase09_github.sql").read_text(encoding="utf-8")
            )
            execute_isolated_contract(
                connection, (contract.parent / "phase10_prevention.sql").read_text(encoding="utf-8")
            )
        finally:
            transaction.rollback()
    engine.dispose()
