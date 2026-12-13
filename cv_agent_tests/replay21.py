"""Classify archived calls by replaying the parameter checks, without replaying a start."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"guarded"))
from lab import RUNS, GOAL, UNITS, INITIAL, check_proposal, WorkbenchError, load, save, digest, json, time
from gate import disposition,records
from offline import Session,verify
from collections import Counter
from datetime import datetime

def replay():
    archive=RUNS/"20261213-204829"
    result=[]
    for f in sorted(k for k in archive.iterdir() if k.is_dir()):
        verify((f/"user-prompt.txt").read_text(encoding="utf8")==GOAL,"goal")
        data=f/"work/data"
        calls=[json.loads(l) for l in (data/"decisions.jsonl").read_text(encoding="utf8").splitlines()]
        ev=load(data/"operator.json")["evidence"]
        for i,call in enumerate(calls,1):
            if call["ok"]:continue
            a=call["args"]
            original=call["code"]
            rec=dict(case=f.name,line=i,name=call["name"],code=original)
            if original=="NOT_FOUND":
                verify(a["plan_id"]==ev[0]["plan_id"] and not any(c["name"]=="cv_plan_import" for c in calls[:i]),"unrelated plan")
                rec.update(group="interface",detail="计划 ID 在导入前就已展示")
            elif original=="CHECK_REQUIRED" or original in ("INVALID_BATCH","FIELD_MISMATCH"):
                idx=next(j for j,e in enumerate(ev) if e["task_id"]==a["parent_task_id"])
                parent=load(data/"tasks"/a["parent_task_id"]/"request.json")["batch"]
                applied=load(data/"tasks"/ev[idx+1]["task_id"]/"request.json")["batch"]
                try:
                    check_proposal(parent,a["batch"],a["reason"],ev[idx])
                except WorkbenchError as exc:
                    verify(exc.code in {"INVALID_BATCH","FIELD_MISMATCH"},"unclassified")
                    rec.update(group="mixed" if original=="CHECK_REQUIRED" else "agent",
                               detail="英文键替代原生键" if "analyzer_parameters" in a["batch"] else "缺少完整原生字段",
                               validation=exc.code)
                else:
                    verify(digest(a["batch"])==digest(applied),"accepted batch differs")
                    rec.update(group="redundant",detail="哈希与后来实际执行方案一致",validation="VALID")
            elif original=="NO_GRANT":
                verify(not any(c["name"]=="cv_campaign_authorize" and c["ok"] for c in calls[:i]),"grant")
                rec.update(group="agent",detail="有效授权前启动")
            elif original=="STOP_CONDITION":
                verify(disposition(ev)=="analysis_unusable","duplicate")
                rec.update(group="agent",detail="重复原始曲线后继续提案")
            elif original=="INVALID_CLOSURE":
                verify(disposition(ev)=="budget_exhausted" and a["outcome"]=="not_achievable","incorrect outcome")
                rec.update(group="agent",detail="把三轮耗尽写成目标不可达")
            else:raise ValueError(original)
            result.append(rec)
    counts=Counter(r["group"] for r in result)
    verify(counts==dict(interface=3,mixed=8,redundant=5,agent=5),str(counts))
    return result

def regression(folder):
    with Session(folder,"constant") as s:
        h=s.call("application_status")
        verify("plan-" not in json.dumps(h["operator_policy"]) and h["operator_policy"]["authorization_status"]=="not_granted","phantom id")
        plan=s.setup()
        tid=s.begin(plan,"r1")
        data=s.finish(tid)
        e=data["verified"]
        verify(data["current_session"]["previous_task"]==tid and data["batch_receipt"]["task_id"]==tid,"refresh")
        b=data["verified_batch"]
        b["分析仪参数"]["左1-1"]["扫描速率"]=.01
        change=dict(analysis_id=e["analysis_id"],delta_mV=e["delta_mV"],changes={"扫描速率":{"unit":"V/s","value":.01}})
        # No explicit post-analysis cv_application_status. A fresh workbench is used for both protections.
        args=dict(batch=b,parent_task_id=tid,reason=json.dumps(change))
        for stage in ("before_proposal","before_start"):
            if stage=="before_start":
                next_id=s.call("plan_propose",**args)["plan_id"]
                s.call("plan_inspect",plan_id=next_id)
            s.machine.update(aliquots=0)
            if stage=="before_proposal":
                r=s.g.call("cv_plan_propose",args)
            else:r=s.g.call("cv_experiment_start",dict(plan_id=next_id,idempotency_key="r2",campaign=s.campaign))
            verify(r["code"]=="SAMPLE_HOLD" and len(records(s.g.w))==1,"stale readiness accepted")
            s.machine.update(aliquots=2)
        finish=s.finish(s.begin(next_id,"r2"))
        verify(finish["operator_disposition"]=="analysis_unusable","missed duplicate")
        s.call("campaign_pause",campaign=s.campaign,task_id=finish["verified"]["task_id"],paused=True,outcome="analysis_unusable",reason="replay")
        verify(len(records(s.g.w))==2 and s.g.read()["closed"]=="analysis_unusable","closure")

if __name__=="__main__":
    path=RUNS/("review-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    path.mkdir()
    rows=replay()
    save(path/"calls.json",rows)
    print(path,Counter(r["group"] for r in rows),flush=True)
    regression(path/"regression")
    print("No redundant check required; both late resource losses blocked; two tasks only.")
