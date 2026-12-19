"""Controlled synthetic graph validation. Normally one worker generation, no embeddings.

API and graph-enabled worker must already run. No retries of failed extraction,
new Auth users, paid fallback or normal user-source changes. Only this fixture's
projection is intentionally removed once to prove rebuild from PostgreSQL.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/validation"),str(ROOT / "apps/backend/src")]
os.environ["OTEL_SDK_DISABLED"]="true"
os.environ["LANGSMITH_TRACING"]="false"
os.environ["LANGCHAIN_TRACING_V2"]="false"

import httpx2  # noqa: E402
from engram.core.config import Settings  # noqa: E402
from engram.projection import ProjectionClient  # noqa: E402
from phase04_live import Validation as Helpers, ValidationBlocked, check, save  # noqa: E402

STATE = ROOT / "tmp/phase06_live_state.json"
REPORT = ROOT / "evaluation/reports/phase06_live_validation.json"


class Validation(Helpers):
    def __init__(self,config,values,state):
        self.config,self.values,self.state=config,values,state
        self.sessions={}
        self.graph_client=None
        self.client=httpx2.Client(timeout=30,trust_env=False,follow_redirects=False)
        self.report={"run_id":state["run_id"],"complete":False,"checks":[],"scope":"dedicated synthetic Phase06 workspace only"}
        if REPORT.exists():
            previous=json.loads(REPORT.read_text(encoding="utf-8"))
            check(previous["run_id"]==state["run_id"],"Saved report belongs to same run")
            self.report=previous

    def record(self,label,condition=True):
        check(condition,label)
        if label not in self.report["checks"]: self.report["checks"].append(label)
        save(REPORT,self.report)

    def facts(self):
        return self.api("A","graph/list",{"workspace_id":self.state["workspace"]})

    def wait_projection(self):
        deadline=time.monotonic()+240
        while True:
            rows=self.facts()
            if rows and all(f["projection_state"]=="success" for f in rows): return rows
            if any(f["projection_state"]=="failed" for f in rows) or time.monotonic()>deadline:
                raise ValidationBlocked("Projection incomplete; inspect worker/schema/TLS before resuming")
            time.sleep(10)

    def projection_client(self):
        if self.graph_client is None:
            self.graph_client=ProjectionClient(self.config)
        return self.graph_client

    def neo(self,query,**params):
        return self.projection_client().rows(query,**params)

    def project_event(self,event):
        return self.projection_client().apply(event)

    def close(self):
        try:
            super().close()
        finally:
            if self.graph_client is not None:
                self.graph_client.close()
                self.graph_client=None

    def cleanup(self):
        wid=self.state["workspace"]
        status=self.rpc("A","engram_rag","status",{"workspace_id":wid,"source_id":self.state["source"]})
        if status["sources"]:
            self.api("A","documents/delete",{"body":{"workspace_id":wid,"source_id":self.state["source"]}})
        self.record("Deleted canonical facts inaccessible",self.facts()==[])
        deadline=time.monotonic()+240
        while True:
            nodes=self.neo("MATCH (f:EngramFact {workspace_id:$wid}) RETURN f.deleted AS deleted",wid=wid)
            if nodes and all(n["deleted"] for n in nodes): break
            if time.monotonic()>deadline: raise ValidationBlocked("Graph deletion pending; retain state and restart worker before resume")
            time.sleep(10)
        self.record("Projection tombstones applied after deletion")
        if self.state.get("old_event"):
            self.record("Old event cannot resurrect deleted evidence",self.project_event(self.state["old_event"]) is False)
        self.report["cleanup"]="Synthetic source soft-deleted; original cleanup queued; one empty test workspace and metadata tombstones retained. Sessions closed separately."
        save(REPORT,self.report)

    def run(self):
        for who in ("A","B"):
            uid=self.login(who)
            check(self.state.get("user_"+who) in (None,uid),"Synthetic identity unchanged")
            self.state["user_"+who]=uid
        name="Engram Phase06 validation "+self.state["run_id"][:8]
        if "workspace" not in self.state:
            self.state["workspace"]=self.rpc("A","engram_workspace","create",{"name":name})["id"]
            save(STATE,self.state)
        wid=self.state["workspace"]
        snapshot=self.rpc("A","engram_workspace","snapshot")
        check(any(w["id"]==wid and w["owner_id"]==self.state["user_A"] and w["name"]==name for w in snapshot["workspaces"]),"Scoped synthetic workspace verified")
        if self.state.get("cleanup_started"):
            self.cleanup();return
        self.add_member(wid)
        if "source" not in self.state:
            self.state["source"]=self.api("A","documents/upload",wid=wid,name="phase06-graph.txt",upload=(ROOT/"docs/examples/phase06-graph.txt").read_bytes())["source_id"]
            save(STATE,self.state)
        sid=self.state["source"]
        deadline=time.monotonic()+180
        while True:
            status=self.rpc("A","engram_rag","status",{"workspace_id":wid,"source_id":sid})
            if status["sources"] and status["sources"][0]["chunks"]==1: break
            if time.monotonic()>deadline: raise ValidationBlocked("Parser incomplete; keep worker running")
            time.sleep(10)
        if not self.state.get("queued"):
            result=self.api("A","graph/extract",{"workspace_id":wid,"source_id":sid,"development_data":True})
            check(result.get("state")=="queued","One source explicitly queued for extraction")
            self.state["queued"]=True;save(STATE,self.state)
        deadline=time.monotonic()+900
        while True:
            status=self.api("A","graph/status",{"workspace_id":wid,"source_id":sid})
            if any(j["state"]=="success" for j in status["jobs"]): break
            if any(j["state"] in ("failed","cancelled") for j in status["jobs"]) or time.monotonic()>deadline:
                raise ValidationBlocked("Extraction failed/paused; inspect worker and budget before any manual retry")
            print("Waiting for explicit extraction; recent chat and daily caps may pause it.",flush=True)
            time.sleep(20)
        initial=self.facts()
        if not initial:
            self.report["extraction_case"]={"canonical_facts":0,"limitations":"Positive synthetic fixture produced no canonical facts; not a proven Neo4j failure."}
            save(REPORT,self.report)
            raise ValidationBlocked("Extraction completed with no supported facts; inspect the positive extraction case before any manual retry")
        rows=self.wait_projection()
        self.record("Canonical facts retain evidence, source version, origin and review",bool(rows) and all(f["quote"] and f["sha256"] and f["origin"]=="EXTRACTED" for f in rows))
        self.record("Another member cannot read private canonical facts",self.api("B","graph/list",{"workspace_id":wid})==[])
        expected={('PaymentService','USES','PostgreSQL'),('PaymentService','DEPENDS_ON','RetryGuard'),('RetryGuard','MITIGATES','DuplicateChargeIncident')}
        predicted={(f["subject_name"],f["predicate"],f["object_name"]) for f in rows if f["predicate"]}
        self.report["extraction_case"]={"expected_relations":len(expected),"predicted_relations":len(predicted),"exact_true_positives":len(expected&predicted),"precision":len(expected&predicted)/len(predicted) if predicted else 0,"recall":len(expected&predicted)/len(expected),"limitations":"One known synthetic example, not general extraction quality. Valid quotes do not establish relation correctness."}
        self.record("At least one annotated explicit relation recovered",bool(expected&predicted))
        chosen=rows[0]
        actual=self.neo("MATCH (f:EngramFact {workspace_id:$wid,canonical_id:$id}) RETURN properties(f) AS p",wid=wid,id=chosen["id"])[0]["p"]
        self.record("No source text/name duplicated into Neo4j",not any(k in actual for k in ("quote","text","name")))
        old={"workspace_id":wid,"fact_id":chosen["id"],"revision":actual["revision"],"payload":{
            "deleted":False,"subject":chosen["subject"],"object":chosen["object"],"subject_kind":chosen["subject_kind"],"object_kind":chosen["object_kind"],"predicate":chosen["predicate"],"source_id":sid,"version_id":chosen["version_id"],"ordinal":chosen["ordinal"],"review":chosen["review"],"origin":chosen["origin"]}}
        self.state["old_event"]=old;save(STATE,self.state)
        self.record("Duplicate projection is idempotent",self.project_event(old) is False)
        self.api("A","graph/review",{"workspace_id":wid,"fact_id":chosen["id"],"review":"REJECTED","reason":"Synthetic rejection to test projection ordering"})
        self.wait_projection()
        self.record("Older event cannot undo human rejection",self.project_event(old) is False)
        # Deliberately remove exactly one fixture projection, preserving canonical PG.
        self.neo("MATCH (f:EngramFact {workspace_id:$wid,canonical_id:$id}) DETACH DELETE f",wid=wid,id=chosen["id"])
        result=self.api("A","graph/rebuild",{"workspace_id":wid})
        self.record("Rebuild queues canonical metadata",result["count"]==len(rows))
        self.wait_projection()
        restored=self.neo("MATCH (f:EngramFact {workspace_id:$wid,canonical_id:$id}) RETURN f.deleted AS deleted",wid=wid,id=chosen["id"])
        self.record("Missing projection rebuilt from PostgreSQL with rejection intact",len(restored)==1 and restored[0]["deleted"] is True)
        self.report["usage"]=self.api("A","rag/usage",{"workspace_id":wid})
        self.state["cleanup_started"]=True;save(STATE,self.state)
        self.cleanup()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true");parser.add_argument("--confirm-free-tier",action="store_true")
    args=parser.parse_args()
    if not args.live or not args.confirm_free_tier:
        print("No requests. Requires --live --confirm-free-tier after reviewed setup.");return
    state=json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"run_id":uuid4().hex}
    if state.get("complete"): print("Completed run retained. No repeated model calls.");return
    values={}
    for line in (ROOT/".env").read_text(encoding="utf-8-sig").splitlines():
        k,sep,v=line.partition("=")
        if sep: values[k.strip()]=v.strip().strip("\"'")
    for who in ("A","B"):
        check(values.get(f"SUPABASE_TEST_{who}_EMAIL")==f"engram.phase00.{who.lower()}@example.com" and bool(values.get(f"SUPABASE_TEST_{who}_PASSWORD")),"Existing synthetic account configured")
    for key in ("ENGRAM_GRAPH_EXTRACTION_ENABLED","ENGRAM_GRAPH_PROJECTION_ENABLED","ENGRAM_AI_ENABLED","ENGRAM_AI_FREE_TIER_CONFIRMED"):
        check(values.get(key,"").lower()=="true","Required local feature flag enabled")
    config=Settings(supabase_url=values["SUPABASE_URL"],supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"],neo4j_uri=values["NEO4J_URI"],neo4j_username=values["NEO4J_USERNAME"],neo4j_password=values["NEO4J_PASSWORD"],neo4j_database=values.get("ENGRAM_NEO4J_DATABASE",""),neo4j_transport=values.get("ENGRAM_NEO4J_TRANSPORT","routed"))
    save(STATE,state);runner=Validation(config,values,state)
    try: runner.run()
    finally: runner.close()
    runner.report.update(complete=True,session_cleanup_confirmed=True)
    save(REPORT,runner.report);state["complete"]=True;save(STATE,state)
    print("PASS: Controlled graph pipeline, rebuild and tombstones verified; review extraction scores separately.")


if __name__=="__main__":
    try: main()
    except Exception as error:
        print("BLOCKED:",str(error) if isinstance(error,ValidationBlocked) else type(error).__name__,"No credentials/provider body printed. Preserve state; no automatic retry.")
        sys.exit(1)
