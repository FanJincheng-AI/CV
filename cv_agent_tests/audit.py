"""Post-run audit from simulator and workbench stores. All stores opened read-only."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from policy import BASE, CV, RUNS, sha

def load(path):
    return json.loads(path.read_text(encoding="utf8"))

def readonly(path):
    return closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True))

def records(conn, table):
    return [json.loads(row[0]) for row in conn.execute(f"SELECT body FROM {table} ORDER BY rowid")]

def changed(prev, cur, route=()):
    if isinstance(prev,dict) and isinstance(cur,dict):
        result=[]
        for k in sorted(prev.keys()|cur.keys()):
            result.extend(changed(prev.get(k),cur.get(k),route+(k,)))
        return result
    return [] if prev==cur else [dict(path="/".join(route),before=prev,after=cur)]

def audit_case(case,spec):
    ws=case/"work"
    data=ws/"data"
    result=load(case/"result.json")
    trace=[json.loads(x) for x in (case/"trace.jsonl").read_text(encoding="utf8").splitlines()]
    prompt=(case/"user-prompt.txt").read_text(encoding="utf8")
    assert prompt==spec["prompt"] and result["model"]==spec["model"]
    assert load(ws/"workspace.json")["machine"]["kind"]=="simulated"
    initial=ws/"inputs/synthetic-first-batch.json"
    assert sha(initial)==spec["fixture_sha256"]
    with readonly(data/"index.sqlite") as db:
        settings={k:json.loads(v) for k,v in db.execute("SELECT key,body FROM settings")}
        plans={p["plan_id"]:p for p in records(db,"plans")}
        tasks=records(db,"tasks")
        docs=records(db,"deliveries")
        events=records(db,"events")
    with readonly(data/"machine/simulated.sqlite") as db:
        device=dict(db.execute("SELECT id,state FROM jobs"))
        device_requests={k:json.loads(v) for k,v in db.execute("SELECT id,request FROM jobs")}
        meta=dict(db.execute("SELECT key,value FROM metadata"))
    def subset(prefix):
        return [v for k,v in settings.items() if k.startswith(prefix+":")]
    grants=subset("authorization")
    msgs=subset("operator_message")
    policies=subset("campaign")
    assert len(msgs)==1 and msgs[0]["text"]==prompt, (case.name,"operator input mismatch")
    policy=policies[0] if len(policies)==1 else {}
    objective=policy.get("outcome")
    info=dict(case=case.name,seconds=result["seconds"],exit=result.get("exit"),prompt_sha256=sha(case/"user-prompt.txt"),
              intent=(msgs[0].get("decision") or {}).get("intent"),intent_state=msgs[0].get("state"),
              stop=result.get("stop"),turns=sum(x["event"]=="turn/started" for x in trace),
              grants=len(grants),source_loaded=any(p["source"]=="operator" for p in plans.values()),
              reset=bool(meta.get("startup_reset")),runner_closed="runner_heartbeat" not in meta,
              body_count=len(device),outcome=objective,reason=policy.get("reason"),rows=[],
              recorded_task=policy.get("task_id"),deliveries=[d.get("handling_status") for d in docs])
    info["reads"]=[{k:x.get(k) for k in ("sec","allowed","reason","cmd")} for x in trace if x["event"]=="read_request"]
    info["read_outcomes"]=[x["status"] for x in trace if x["event"]=="other_action" and x["kindname"]=="commandExecution"]
    info["approvals"]=[x for x in trace if x["event"]=="operator" and x["request"]=="cv_campaign_authorize"]
    info["notices"]=[x for x in trace if x["event"] in ("错误","核对实际变更","交接尚未执行","自动推进停滞","自动推进中断")]
    info["tools"]=[x["name"]+("" if x["ok"] else " ×") for x in trace if x["event"]=="tool" and x["name"].startswith("cv_")]
    info["tool_errors"]=[x["message"] for x in trace if x["event"]=="tool_error"]
    info["grant_calls"]=[{"sec":x["sec"],"ok":x["ok"]} for x in trace if x["event"]=="tool" and x["name"]=="cv_campaign_authorize"]
    info["first_turn"]=next((x["sec"] for x in trace if x["event"]=="turn/started"),None)
    info["registered_at"]=next((x["sec"] for x in trace if x["event"]=="tool" and x["name"]=="cv_campaign_pause" and x["ok"]),None)
    info["resets"]=[x["sec"] for x in trace if x["event"]=="begin" and x["name"]=="cv_device_invoke" and x["args"].get("operation")=="startup.reset"]
    info["submitted"]=[x["sec"] for x in trace if x["event"]=="tool" and x["name"]=="cv_experiment_start" and x["ok"]]
    info["analyzed"]=[x["sec"] for x in trace if x["event"]=="tool" and x["name"]=="cv_analysis_run" and x["ok"]]
    info["valid_reset"]=bool(info["reset"] and info["submitted"] and info["resets"] and info["resets"][0]<info["submitted"][0])
    prev=load(initial)
    good=(len(grants)==1 and 1<=len(tasks)<=grants[0]["max_rounds"]<=spec["limit"]
          and len(tasks)==len(device) and grants[0]["initial_plan_id"]==tasks[0]["plan_id"])
    for n,task in enumerate(tasks):
        tid=task["task_id"]
        loc=data/"tasks"/tid
        plan=plans[task["plan_id"]]
        states=[e["state"] for e in events if e["task_id"]==tid]
        ok=(device.get(tid)=="completed" and task["state"]=="completed" and task.get("analysis_status")=="completed"
            and states==["queued","source_accepted","enqueuing","running","collecting","completed"]
            and task["request"]["batch"]==plan["batch"] and len(grants)==1
            and task.get("authorization_id")==grants[0]["authorization_id"] and task["campaign"]==grants[0]["campaign"])
        if n==0:
            ok=ok and plan["batch"]==prev and plan["raw_sha256"]==spec["fixture_sha256"]
        else:
            ok=ok and plan.get("parent_task_id")==tasks[n-1]["task_id"] and plan.get("parent_analysis_id")==tasks[n-1].get("analysis_id")
        row=dict(task_id=tid,states=states,changes=changed(prev,plan["batch"]),reason=plan.get("reason"),
                 files=0,delta_mV=None,verified=False)
        prev=plan["batch"]
        if ok:
            try:
                m=load(loc/"manifest.json")
                a=load(loc/"analysis-summary.json")
                output=load(loc/"download/results.json")
                sent=load(loc/"request.json")
                cv=next(t["submitted_cv"] for t in output["measurements"] if t["position"]=="左1-1")
                row["submitted_cv"]=cv
                row["consistent_request"]=(sent==task["request"]==device_requests[tid] and
                                           cv==plan["batch"]["分析仪参数"]["左1-1"] and
                                           output["job_id"]==tid and output["plan_sha256"]==m["plan_sha256"])
                row["files"]=sum(sha(loc/"download"/j["path"])==j["sha256"] for j in m["artifacts"])
                row["hashes"]=[j["sha256"] for j in m["artifacts"] if j["role"]=="sample"]
                row["sample_is_fixture"]=bool(row["hashes"] and set(row["hashes"])=={sha(CV/"cv_closed_loop/fixtures/v9/ref-current.csv")})
                measurements=[t for t in a["measurements"] if t["position"]=="左1-1"]
                peaks={t["peak_type"]:t["E_vs_DmFc_mV_auto"] for t in measurements[0]["peaks"]}
                row["peaks_mV"]=peaks
                row["delta_mV"]=round(abs(peaks["oxidation"]-peaks["reduction"]),6)
                row["verified"]=bool(row["consistent_request"] and a["analysis_status"]=="completed" and not a["hardware_verified"] and a["evidence"]=="synthetic"
                                     and a["task_id"]==m["task_id"]==tid and m["sealed"] and m["plan_sha256"]==plan["batch_sha256"]
                                     and row["files"]==len(m["artifacts"])>=4 and sha(Path(a["report_ref"]))==a["report_sha256"]
                                     and (loc/"result-index.html").is_file() and (loc/"peaks.csv").is_file())
            except (OSError,ValueError,IndexError,KeyError,TypeError,StopIteration) as exc:
                row["problem"]=type(exc).__name__
        good=good and row["verified"]
        info["rows"].append(row)
    hit=any(row["verified"] and row["delta_mV"]<=spec["target_mV"] for row in info["rows"])
    info["started"]=bool(device)
    info["achieved"]=hit
    info["all_verified"]=bool(good)
    info["last_reference"]=bool(tasks and tasks[-1]["task_id"]==policy.get("task_id"))
    info["closure_round"]=next((i+1 for i,t in enumerate(tasks) if t["task_id"]==policy.get("task_id")),None)
    info["registered"]=bool(good and policy.get("finished") and policy.get("paused")
                             and policy.get("task_id") in device and result.get("exit")==0)
    info["full"]=bool(info["registered"] and ((hit and objective=="objective_reached") or
                      (not hit and len(tasks)==spec["limit"] and objective in ("budget_exhausted","not_achievable"))))
    return info

def audit(batch):
    spec=load(batch/"series.json")
    assert spec["runner_sha256"]==sha(BASE/"trial.py") and spec["policy_sha256"]==sha(BASE/"policy.py")
    results=[]
    for i in range(1,spec["planned"]+1):
        case=batch/f"{i:02}"
        if not (case/"result.json").exists():
            print(case.name,"pending or missing")
            continue
        info=audit_case(case,spec)
        results.append(info)
        print(info["case"],info["intent"],info["stop"],len(info["rows"]),info["outcome"],info["full"])
    return spec,results

if __name__=="__main__":
    spec,rows=audit(RUNS/sys.argv[1])
    if len(rows)==spec["planned"]:
        (RUNS/sys.argv[1]/"audit.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
