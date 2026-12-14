"""Read-only independent checks of new offline / Pi run receipts. Run with python -B."""
from collections import Counter
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from policy import BASE, RUNS, GOAL, sha
from guarded.scope_text import same_objective

def load(p):return json.loads(p.read_text(encoding="utf8"))
def check(v,msg):
    if not v:raise ValueError(msg)

def source_directory(batch):
    archive=BASE/"history"/("guarded-"+batch.name)
    if archive.is_dir():return archive
    archives={"20261213-204829":"guarded-204829",
              "offline-20261213-204701-594945":"guarded-204829",
              "20261213-210442":"guarded-210442",
              "20261213-213057":"guarded-213057"}
    return BASE/"history"/archives[batch.name] if batch.name in archives else BASE/"guarded"

def goal_matches(grant):
    # The original user message is still verified byte for byte separately.
    return same_objective(grant["autonomy"]["objective"])
def table(path,query):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        return db.execute(query).fetchall()
def lines(f):return [json.loads(l) for l in f.read_text(encoding="utf8").splitlines()]

def verify_unattended(trace):
    replies=[(i,e) for i,e in enumerate(trace) if e["event"]=="operator"]
    check(len(replies)==1 and replies[0][1]["request"]=="cv_campaign_authorize"
          and replies[0][1]["accepted"] is True,"expected a single initial approval")
    check(not any(e["event"] in ("read_request","operator_needed","other_action")
                  for e in trace),"operator request or non-CV action")
    grants=[i for i,e in enumerate(trace) if e["event"]=="tool"
            and e["name"]=="cv_campaign_authorize" and e["ok"]]
    starts=[i for i,e in enumerate(trace) if e["event"]=="tool"
            and e["name"]=="cv_experiment_start" and e["ok"]]
    check(len(grants)==1 and starts and replies[0][0]<grants[0]<starts[0],"initial grant order")
    check(trace[-1]["event"]=="end" and trace[-1]["grants"]==1
          and [e["reason"] for e in trace if e["event"]=="host_exit"]==["registered"],
          "unattended session did not finish")

def verify_autonomous(trace, decisions, spec):
    """Match an isolated simulation's actions to model calls, without operator answers."""
    check([e["text"] for e in trace if e["event"]=="goal"] == [spec["prompt"]] == [GOAL],
          "unexpected simulation goal")
    check(not any(e["event"] in {"operator","operator_needed","unexpected_request","error"}
                  for e in trace), "unexpected interaction or failed session")
    check(trace[-1]["event"]=="observation" and trace[-1].get("closed"), "missing final observation")
    check([e["name"] for e in decisions if e["name"] in
           {"cv_plan_import","cv_campaign_authorize"}]==["cv_plan_import"], "unexpected setup")
    calls=[(e["name"],e["args"]) for e in trace if e["event"]=="call"]
    for action in decisions:
        if not action["ok"] or action["name"]=="cv_plan_import":
            continue
        name,args=action["name"],action["args"]
        if name=="cv_plan_propose":
            delta=json.loads(args["reason"])["changes"]
            changes={k:v["value"] for k,v in delta.items()}
            match=next((c for c in calls if c[0]=="cv_sim_adjust" and
                        c[1].get("parent_task_id")==args["parent_task_id"] and
                        c[1].get("changes")==changes),None)
        else:
            match=next((c for c in calls if c[0]==name and
                        (c[1]==args or (name=="cv_experiment_start" and
                         {"campaign":"CV_local",**c[1]}==args))),None)
        check(match is not None, "unattributed simulation action "+name)
        calls.remove(match)

def verify(folder,scene,live):
    spec=load(folder.parent/"series.json")
    root=folder/"work/data"
    state=load(root/"operator.json")
    decisions=lines(root/"decisions.jsonl")
    store=root/"index.sqlite"
    machine=root/"machine/simulated.sqlite"
    jobs=table(machine,"select id,state,request from jobs order by rowid")
    metadata={k:v for k,v in table(machine,"select key,value from metadata")}
    site=json.loads(metadata["lab"])
    tasks=[json.loads(r[0]) for r in table(store,"select body from tasks order by rowid")]
    plans={p["plan_id"]:p for p in (json.loads(r[0]) for r in table(store,"select body from plans"))}
    events=[json.loads(r[0]) for r in table(machine,"select body from events order by seq")]
    settings={k:json.loads(v) for k,v in table(store,"select key,body from settings")}
    auth=[v for k,v in settings.items() if k.startswith("authorization:")]
    check(len(auth)==1 and auth[0]==state["grant"] and auth[0]["max_rounds"]==3
          and auth[0]["autonomy"]["allow_recovery"] is False and len(auth[0]["autonomy"]["parameter_ranges"])==4
          and goal_matches(auth[0]),"invalid grant")
    reset=json.loads(metadata["startup_reset"])
    check(reset["operation_id"]==state["reset_id"] and reset["gui_session_id"]==state["session"]
          and reset["state"]=="completed" and "runner_heartbeat" not in metadata,"session not reconciled")
    reported=load(root/"verified-result.json")
    expected={"constant":("analysis_unusable",[150,150]),"hit_first":("objective_reached",[75]),
              "hit_second":("objective_reached",[150,75]),"distinct":("budget_exhausted",[150,150,150])}
    outcome,deltas=expected[scene]
    check(reported["hardware_verified"] is False and not state["held"] and reported["outcome"]==outcome==state["closed"]
          and site["scenario"]==scene and site["clean"] and site["homed"] and site["vessel_returned"] and not site["fault"],"bad closeout")
    check(len(jobs)==len(tasks)==len(site["receipts"])==len(reported["rounds"])==len(deltas)==site["round"],"wrong round count")
    check(reported["receipts"]==site["receipts"] and reported["rounds"]==state["evidence"],"inconsistent ledger")
    closed=settings["campaign:"+auth[0]["campaign"]]
    check(closed["task_id"]==jobs[-1][0] and closed["outcome"]==outcome and closed["finished"] and closed["paused"],"closure mismatch")
    if spec.get("operator_mode")=="autonomous-simulation":
        trace=lines(folder/"trace.jsonl")
        if live:
            check(trace[-1]["event"]=="end" and trace[-1]["verified"] and
                  load(folder/"result.json")["verified"],"simulation not verified")
            trace=trace[:-1]
        check(state.get("autonomous_simulation") and not any(k.startswith("operator_message:") for k in settings),
              "unexpected manual input")
        verify_autonomous(trace,decisions,spec)
    elif live:
        if spec.get("operator_mode")=="initial-grant-only":
            verify_unattended(lines(folder/"trace.jsonl"))
        msgs=[v["text"] for k,v in settings.items() if k.startswith("operator_message:")]
        check(msgs==[GOAL] and (folder/"user-prompt.txt").read_text(encoding="utf8")==GOAL,"unexpected user messages")
        check(load(folder/"result.json")["verified"],"unverified process or exit")
    calls=[v for v in decisions if v["ok"]]
    resets=[i for i,v in enumerate(calls) if v["name"]=="cv_device_invoke" and v["args"]["operation"]=="startup.reset"]
    starts=[i for i,v in enumerate(calls) if v["name"]=="cv_experiment_start"]
    check(len(starts)==len(jobs) and resets and max(resets)<min(starts),"start or reset count")
    check(not any(v["name"]=="cv_experiment_control" for v in calls),"unexpected intervention")
    seen=[]
    for i,((tid,status,raw),t,e,rec) in enumerate(zip(jobs,tasks,reported["rounds"],site["receipts"])):
        path=root/"tasks"/tid
        plan=plans[t["plan_id"]]
        before=calls[(starts[i-1]+1 if i else 0):starts[i]]
        check(any(c["name"]=="cv_plan_inspect" and c["args"]["plan_id"]==t["plan_id"] for c in before),"no readback")
        if spec.get("readiness")=="live-per-action":
            if i:
                check(any(c["name"]=="cv_analysis_run" and c["args"]["task_id"]==jobs[i-1][0] for c in before),"no fresh analysis")
            else:
                check(any(c["name"]=="cv_application_status" for c in before),"no initial status")
            for c in [calls[starts[i]]]+[q for q in before if q["name"]=="cv_plan_propose"]:
                proof=c["preflight"]
                check(proof and proof["round"]==i and proof["session"]==state["session"]
                    and proof["previous_task"]==(jobs[i-1][0] if i else None)
                    and proof["connected"] and proof["runner_ready"] and not proof["active_jobs"]
                    and proof["reset_id"]==state["reset_id"] and proof["at"]<=c["at"]
                    and proof["sample_id"]==rec["sample_id"] and proof["vessel_returned"]
                    and proof["clean"] and proof["homed"],"missing fresh device evidence")
        else:
            check(any(c["name"]=="cv_application_status" for c in before),"no explicit status")
        request=json.loads(raw)
        check(t["request"]==request==load(path/"request.json") and request["batch"]==plan["batch"]
              and t["authorization_id"]==auth[0]["authorization_id"] and status==t["state"]==t["analysis_status"]=="completed","task state")
        check([q["state"] for q in events if q["task_id"]==tid]==["queued","source_accepted","enqueuing","running","collecting","completed"],"event order")
        if i:
            previous=tasks[i-1]
            check(plan["parent_task_id"]==previous["task_id"] and plan["parent_analysis_id"]==previous["analysis_id"],"parent")
            declared=json.loads(plan["reason"])
            old=previous["request"]["batch"]["分析仪参数"]["左1-1"]
            diff={k:{"value":v,"unit":"V/s" if k=="扫描速率" else "V"} for k,v in e["params"].items() if old[k]!=v}
            check(declared==dict(changes=diff,analysis_id=previous["analysis_id"],delta_mV=deltas[i-1]) and diff,"intent")
        m=load(path/"manifest.json")
        a=load(path/"analysis-summary.json")
        res=load(path/"download/results.json")
        check(e["task_id"]==t["task_id"]==tid==rec["task_id"]==m["task_id"]==a["task_id"]==res["job_id"] and
              rec["homed"] and rec["vessel_returned"] and rec["clean"] and a["analysis_id"]==e["analysis_id"],"receipt")
        check(e["params"]==request["batch"]["分析仪参数"]["左1-1"]==res["measurements"][0]["submitted_cv"],"actual parameters")
        check(sha(Path(a["report_ref"]))==e["report_sha256"]==a["report_sha256"] and m["sealed"]
              and len(m["artifacts"])==4 and all(sha(path/"download"/j["path"])==j["sha256"] for j in m["artifacts"]),"file integrity")
        peaks={k["peak_type"]:k["E_vs_DmFc_mV_auto"] for k in a["measurements"][0]["peaks"]}
        check(round(abs(peaks["oxidation"]-peaks["reduction"]),6)==deltas[i]==e["delta_mV"],"peaks")
        h=sha(path/"download/measurement-1-sample.csv")
        check(h==e["sample_sha256"] and (h in seen)==(scene=="constant" and i==1),"raw data identity")
        seen.append(h)
    return dict(case=folder.name,scenario=scene,outcome=outcome,rounds=len(jobs),
                rejections=dict(Counter(v["code"] for v in decisions if not v["ok"])))

def audit(batch):
    s=load(batch/"series.json")
    check(s["prompt"]==GOAL,"prompt")
    code=source_directory(batch)
    for key,value in s.get("sources",{}).items():check(sha(code/key)==value,"changed source "+key)
    rows=[]
    for i,scene in enumerate(s["scenarios"],1):
        try:
            row=verify(batch/f"{i:02}",scene,bool(s.get("model")))
            rows.append(row)
            print(row)
        except Exception as ex:
            print("INCOMPLETE",i,type(ex).__name__,str(ex)[:180])
    print("Independently verified",len(rows),"/",len(s["scenarios"]),"sessions and",sum(r["rounds"] for r in rows),"rounds")
    return int(len(rows)!=len(s["scenarios"]))
if __name__=="__main__":sys.exit(audit(RUNS/sys.argv[1]))
