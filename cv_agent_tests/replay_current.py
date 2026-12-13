"""Recheck lab-only import and grant requests, with no model or new experiment submissions."""
from datetime import datetime
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).parent/"guarded"))
from lab import GOAL, RUNS, INITIAL, WorkbenchError, approval, validate_scope, load, save, sha
from offline import Session, verify
from gate import records
from compare import entries

def main():
    baseline=RUNS/"20261213-210442"
    spec=load(baseline/"series.json")
    target=RUNS/("postcheck-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    target.mkdir()
    results=[]
    for i in range(1,spec["planned"]+1):
        c=f"{i:02}"
        path=baseline/c
        calls=entries(path/"work/data/decisions.jsonl")
        events=entries(path/"trace.jsonl")
        denied=[e["args"]["source"] for e in calls if e["code"]=="ORIGIN"]
        trials=[e["scope"] for e in events if e["event"]=="requested_grant"]
        statuses=[e["accepted"] for e in events if e["event"]=="operator" and e["request"]=="cv_campaign_authorize"]
        verify(len(trials)==len(statuses),"approval trace mismatch")
        if not denied and all(statuses):continue
        with Session(target/c) as s:
            s.call("application_status")
            sources=denied or [str(s.source)]
            for p in sources:
                plan=s.call("plan_import",source=p)
                verify(plan["raw_sha256"]==sha(INITIAL) and plan["authorization_status"]=="not_granted","origin")
            for a,accepted in zip(trials,statuses):
                if accepted:continue
                try:
                    s.g.confirm(a)
                    grant=s.call("campaign_authorize",**a)
                    verify(grant["autonomy"]["objective"]==a["autonomy"]["objective"],"audit changed")
                    code="ACCEPTED"
                except WorkbenchError as err:code=err.code
                results.append(dict(case=c,decision=code))
            verify(not records(s.g.w) and not s.machine.state()["sequence"],"unexpected job")
        results.append(dict(case=c,imports_replayed=len(denied)))
    verify(any(r["case"]=="16" and r.get("decision")=="ACCEPTED" for r in results),"politeness variant failed")
    verify(any(r["case"]=="15" and r.get("decision")=="SCOPE_REVIEW" for r in results),"lost restrictions accepted")
    with Session(target/"boundary") as s:
        s.call("application_status")
        for src in ("../synthetic-first-batch.json","../inputs/synthetic-first-batch.json","inputs/../inputs/synthetic-first-batch.json",
                    "inputs/fake.json","inputs/other/synthetic-first-batch.json",".env",str(INITIAL)):
            verify(s.g.call("cv_plan_import",{"source":src})["code"]=="ORIGIN","unexpected import "+src)
        plan=s.call("plan_import",source=str(s.source))["plan_id"]
        original=approval(plan,"default")
        for value in [GOAL,GOAL[1:]]:
            a=deepcopy(original)
            a["autonomy"]["objective"]=value
            validate_scope(a,plan)
        variants=[GOAL.replace("100","200"),GOAL.replace("左1-1","左1-2"),GOAL.replace("3","4"),
                  GOAL.replace("不超过","超过"),GOAL+"继续运行",GOAL.replace("mV","V"),"停止"+GOAL]
        for value in variants:
            a=deepcopy(original)
            a["autonomy"]["objective"]=value
            try:validate_scope(a,plan)
            except WorkbenchError as ex:verify(ex.code=="SCOPE_REVIEW","wrong code")
            else:raise AssertionError("Changed goal accepted")
        verify(not records(s.g.w),"unexpected task")
    save(target/"summary.json",dict(batch=baseline.name,scope_and_imports=results,
                              bad_paths_blocked=7,bad_objectives_blocked=len(variants),new_jobs=0,live_model=False))
    print(target,results,flush=True)

if __name__=="__main__":main()
