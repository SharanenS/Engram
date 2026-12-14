"""Phase 00 SQL-role RLS capability test, not production policies or JWT validation.

Creates a unique isolated schema inside one transaction, then always rolls it back.
Synthetic claims are supplied by the trusted test harness, not by an HTTP client.
"""

import json
import sys
from pathlib import Path
from uuid import uuid4

from supabase_connection import read_settings, failure_category


def require(condition):
    if not condition:
        raise AssertionError("RLS check failed")


def main() -> int:
    try:
        import certifi
        import psycopg
        from psycopg import sql
        settings = read_settings()
        cert = settings.get("SUPABASE_DB_SSLROOTCERT")
        if cert:
            cert = Path(cert)
            if not cert.is_absolute():
                cert = Path(__file__).resolve().parents[2] / cert
            cert = str(cert.resolve())
        else:
            cert = certifi.where()
    except (ImportError, OSError, UnicodeError, ValueError):
        print("BLOCKED: Database validation requirements/settings are not ready.")
        return 1

    schema = "phase00_rls_" + uuid4().hex
    users = [uuid4(), uuid4()]
    workspaces = [uuid4(), uuid4()]
    stage = "verified TLS connection"
    try:
        with psycopg.connect(
            host=settings["SUPABASE_DB_HOST"], port=5432, dbname=settings["SUPABASE_DB_NAME"],
            user=settings["SUPABASE_DB_USER"], password=settings["SUPABASE_DB_PASSWORD"],
            sslmode="verify-full", sslrootcert=cert, connect_timeout=10, autocommit=True,
            application_name="engram_phase00_rls",
        ) as connection:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("BEGIN")
                    cursor.execute("SET LOCAL statement_timeout = '5s'")
                    stage = "isolated fixture setup"
                    members = sql.Identifier(schema, "memberships")
                    documents = sql.Identifier(schema, "documents")
                    cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
                    cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO authenticated, anon").format(sql.Identifier(schema)))
                    cursor.execute(sql.SQL("CREATE TABLE {} (user_id uuid, workspace_id uuid, PRIMARY KEY(user_id, workspace_id))").format(members))
                    cursor.execute(sql.SQL("CREATE TABLE {} (id integer PRIMARY KEY, workspace_id uuid NOT NULL, body text NOT NULL)").format(documents))
                    for index in (0, 1):
                        cursor.execute(sql.SQL("INSERT INTO {} VALUES (%s, %s)").format(members), (users[index], workspaces[index]))
                        cursor.execute(sql.SQL("INSERT INTO {} VALUES (%s, %s, %s)").format(documents), (index+1, workspaces[index], "synthetic-"+str(index)))
                    for table in (members, documents):
                        cursor.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(table))
                        cursor.execute(sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(table))
                    cursor.execute(sql.SQL("GRANT SELECT ON {} TO authenticated").format(members))
                    cursor.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO authenticated").format(documents))
                    cursor.execute(sql.SQL("GRANT SELECT ON {} TO anon").format(documents))
                    cursor.execute(sql.SQL("CREATE POLICY own_membership ON {} FOR SELECT TO authenticated USING (user_id = (SELECT auth.uid()))").format(members))
                    predicate = sql.SQL("workspace_id IN (SELECT workspace_id FROM {} WHERE user_id = (SELECT auth.uid()))").format(members)
                    cursor.execute(sql.SQL("CREATE POLICY workspace_access ON {} TO authenticated USING ({}) WITH CHECK ({})").format(documents, predicate, predicate))

                    for index in (0, 1):
                        stage = "restricted-role isolation for synthetic identity " + ("A" if index == 0 else "B")
                        cursor.execute("SET LOCAL ROLE authenticated")
                        cursor.execute("SELECT set_config('request.jwt.claim.sub', %s, true), set_config('request.jwt.claims', %s, true)",
                                       (str(users[index]), json.dumps({"sub": str(users[index]), "role": "authenticated"})))
                        cursor.execute("SELECT current_user, rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user")
                        require(cursor.fetchone() == ("authenticated", False, False))
                        cursor.execute("SELECT row_security_active(%s::regclass)", (schema+".documents",))
                        require(cursor.fetchone() == (True,))
                        cursor.execute(sql.SQL("SELECT id FROM {} ORDER BY id").format(documents))
                        require(cursor.fetchall() == [(index+1,)])
                        cursor.execute(sql.SQL("UPDATE {} SET body = 'forbidden' WHERE id = %s").format(documents), (2-index,))
                        require(cursor.rowcount == 0)
                        cursor.execute(sql.SQL("DELETE FROM {} WHERE id = %s").format(documents), (2-index,))
                        require(cursor.rowcount == 0)
                        try:
                            with connection.transaction():
                                cursor.execute(sql.SQL("INSERT INTO {} VALUES (%s, %s, 'forbidden')").format(documents),
                                               (100+index, workspaces[1-index]))
                        except psycopg.errors.InsufficientPrivilege:
                            pass
                        else:
                            raise AssertionError("Cross-workspace insert was accepted")
                        cursor.execute(sql.SQL("UPDATE {} SET body = 'authorized' WHERE id = %s").format(documents), (index+1,))
                        require(cursor.rowcount == 1)
                        try:
                            with connection.transaction():
                                cursor.execute(sql.SQL("UPDATE {} SET workspace_id = %s WHERE id = %s").format(documents),
                                               (workspaces[1-index], index+1))
                        except psycopg.errors.InsufficientPrivilege:
                            pass
                        else:
                            raise AssertionError("Cross-workspace reassignment was accepted")
                        cursor.execute("RESET ROLE")
                        print(f"PASS: Identity {'A' if index == 0 else 'B'} sees own workspace; cross-workspace reads/writes blocked; own update works.")

                    stage = "membership revocation"
                    cursor.execute(sql.SQL("DELETE FROM {} WHERE user_id = %s").format(members), (users[0],))
                    cursor.execute("SET LOCAL ROLE authenticated")
                    cursor.execute("SELECT set_config('request.jwt.claim.sub', %s, true), set_config('request.jwt.claims', %s, true)",
                                   (str(users[0]), json.dumps({"sub": str(users[0]), "role": "authenticated"})))
                    cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(documents))
                    require(cursor.fetchone() == (0,))
                    cursor.execute("RESET ROLE")
                    print("PASS: Revoked synthetic membership loses row access.")

                    stage = "anonymous denial"
                    cursor.execute("SET LOCAL ROLE anon")
                    cursor.execute("SELECT set_config('request.jwt.claim.sub', '', true), set_config('request.jwt.claims', '{}', true)")
                    cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(documents))
                    require(cursor.fetchone() == (0,))
                    cursor.execute("RESET ROLE")
                    print("PASS: Anonymous role sees no fixture rows despite SELECT grant.")
            finally:
                connection.rollback()
            stage = "fixture rollback verification"
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regnamespace(%s)", (schema,))
                require(cursor.fetchone() == (None,))
            print("PASS: Fixture schema/tables/policies rolled back; no persistent fixture remains.")
        print("PASS: SQL-role RLS capability smoke completed.")
        print("Trusted harness simulated claims; HTTP/JWT-to-RLS integration and production policies remain untested.")
        return 0
    except psycopg.Error as error:
        print(f"BLOCKED: {stage}; SQLSTATE {error.sqlstate or 'unavailable'}; {failure_category(error)}.")
    except (AssertionError, OSError, ValueError, TypeError):
        print(f"FAIL: {stage}; no credentials or database error body printed.")
    print("Invocation transaction was rolled back/connection closed; no automatic retry.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
