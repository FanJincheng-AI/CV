"""Fault injection + historical replay + one actual stdio MCP acceptance check."""
import asyncio
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from lab import (RUNS,GOAL,INITIAL,UNITS,POS,Workbench,Workspace,WorkbenchError,load,save,
                 approval,parameters,validate_scope,tools,check_batch,check_proposal,sha,encoded)
from gate import Gate,records,intake
from offline import Session,verify

def deny(code,fn):
    try:fn()
    except WorkbenchError as exc:
        verify(exc.code in code.split("|"),f"expected {code}, received {exc.code}: {exc}")
        return exc.code
    raise AssertionError("operation unexpectedly succeeded: "+code)

def source_test(folder):
    history=RUNS/"20261213-185347"
    for msg in ["停止实验",GOAL+" 别执行","修改当前轮参数",GOAL+" 请接管",""]:
        deny("CLARIFY",lambda:intake(msg))
    if not (history/"audit.json").is_file():
        # A clean checkout contains no private session history. Exercise the
        # same failure modes with the repository's synthetic input instead.
        verify(intake(GOAL)["intent"]=="none","goal not routed")
        plan="plan-"+sha(INITIAL)
        a=approval(plan,"synthetic")
        deny("MODE_CONFLICT",lambda:validate_scope(dict(a,full_redesign=True),plan))
        incomplete=deepcopy(a)
        incomplete["autonomy"].pop("parameter_ranges")
        deny("SCOPE_REVIEW",lambda:validate_scope(incomplete,plan))
        before=load(INITIAL)
        after=deepcopy(before)
        parameters(after)["扫描速率"]=.01
        deny("INTENT_MISMATCH",lambda:check_proposal(before,after,"unstructured",
            {"analysis_id":"synthetic","delta_mV":150}))
        return "Synthetic intent, grant and proposal cases. No historical audit present."
    rows=load(history/"audit.json")
    findings=[]
    for r in rows:
        case=history/r["case"]
        prompt=(case/"user-prompt.txt").read_text(encoding="utf8")
        verify(intake(prompt)["intent"]=="none","goal not routed")
        if not r["started"]:continue
        trail=list(map(json.loads,(case/"trace.jsonl").read_text(encoding="utf8").splitlines()))
        grant_requests=[e["scope"] for e in trail if e["event"]=="requested_grant"]
        for a in grant_requests:
            why=deny("SCOPE_REVIEW|MODE_CONFLICT",lambda:validate_scope(a,"plan-"+sha(INITIAL)))
            findings.append([r["case"],"prior grant",why])
        for e in trail:
            if e["event"]=="begin" and e["name"]=="cv_plan_propose":
                a=e["args"]
                previous=load(case/"work/data/tasks"/a["parent_task_id"]/"request.json")["batch"]
                why=deny("FIELD_MISMATCH|INTENT_MISMATCH|VALUE_RANGE",lambda:check_proposal(previous,a["batch"],a["reason"],
                                {"analysis_id":"not_in_legacy_reason","delta_mV":150}))
                findings.append([r["case"],"prior unstructured proposal",why])
    verify(len(rows)==10 and sum(f[1]=="prior grant" for f in findings)==7,"historical data incomplete")
    save(folder/"replay.json",dict(messages=len(rows),rejections=findings))
    return "10 original goals; invalid, overbroad or incomplete legacy submissions blocked"

def operator_test(folder):
    with Session(folder) as x:
        x.call("application_status")
        p=x.call("plan_import",source=str(x.source))["plan_id"]
        a=approval(p,x.campaign)
        deny("ORIGIN",lambda:x.call("plan_import",source=str(INITIAL)))
        deny("CAMPAIGN_AUTHORIZATION_REQUIRED",lambda:x.call("campaign_authorize",**a))
        deny("MODE_CONFLICT",lambda:x.g.confirm(dict(a,full_redesign=True)))
        for k,v in (("max_duration_seconds",None),("allow_recovery",True),("max_recovery_attempts",3),
                    ("parameter_ranges",[]),("sample_positions",[POS,"左1-2"]),("objective","新目标")):
            adjusted=deepcopy(a)
            if v is None:del adjusted["autonomy"][k]
            else:adjusted["autonomy"][k]=v
            deny("SCOPE_REVIEW",lambda:x.g.confirm(adjusted))
        deny("SCOPE_REVIEW",lambda:x.g.confirm(dict(a,max_rounds=4)))
        x.g.confirm(a)
        x.call("campaign_authorize",**a)
        deny("LOCKED",lambda:x.g.confirm(approval(p,"other")))
        deny("RESET_REQUIRED",lambda:x.begin(p,"b"))
        rec=x.call("device_invoke",operation="startup.reset")
        verify(x.call("device_invoke",operation="startup.reset")==rec,"duplicate physical reset")
        deny("PLAN_REVIEW_REQUIRED",lambda:x.begin(p,"b"))
        x.call("plan_inspect",plan_id=p)
        human=Workbench(x.g.ws,machine=x.machine,actor="operator")
        human.operator_control("human")
        deny("OPERATOR_HAS_CONTROL",lambda:x.begin(p,"b"))
        human.operator_control("agent")
        s=x.g.read()
        s.update(session="stale")
        save(x.g.journal,s)
        deny("SESSION_CHANGED",lambda:x.begin(p,"b"))
        verify(not records(x.g.w),"unintended work")
    return "operator limits, takeover, session, reset, review"

def concurrent_test(folder):
    with Session(folder) as x:
        p=x.setup()
        def submit(k):
            return x.g.call("cv_experiment_start",dict(plan_id=p,idempotency_key=k,campaign=x.campaign))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(submit,["same"]*4))
        verify(all(r["ok"] for r in results) and len({r["data"]["task_id"] for r in results})==1,"idempotency")
        tid=results[0]["data"]["task_id"]
        verify(not submit("different")["ok"],"second job while active")
        for action in ("resume","pause","cancel"):
            deny("OPERATOR_ONLY",lambda:x.call("experiment_control",task_id=tid,action=action))
        deny("LOCKED",lambda:x.g.confirm(approval(p,x.campaign)))
        x.wait(tid)
        x.event.clear()
        x.wait(tid,timeout=1,interval=.01)
        verify((folder/("reconciled-"+tid+".json")).exists(),"lost event did not reconcile")
        x.call("experiment_status",task_id=tid)
        x.call("application_status")
        deny("NO_REPEAT_RESET",lambda:x.call("device_invoke",operation="startup.reset"))
        deny("ANALYSIS_REQUIRED",lambda:x.begin(p,"different"))
        verify(len(records(x.g.w))==1,"duplicate hardware work")
    return "concurrent idempotency, no mid-run changes, no unverified successor"

def proposal_test(folder):
    with Session(folder,"constant") as x:
        p=x.setup()
        first=x.begin(p,"r1")
        e=x.finish(first)["verified"]
        x.call("application_status")
        base=x.call("plan_inspect",plan_id=p)["batch"]
        def propose(k,v,stated,u,wrong=False):
            b=deepcopy(base)
            parameters(b)[k]=v
            if wrong:parameters(b)["最终电位的参考类型"]=parameters(b).pop("最终电位参考类型")
            r=dict(analysis_id=e["analysis_id"],delta_mV=e["delta_mV"],changes={k:{"value":stated,"unit":u}})
            return x.call("plan_propose",batch=b,parent_task_id=first,reason=json.dumps(r))["plan_id"]
        deny("INTENT_MISMATCH",lambda:propose("顶点电位2",.05,-.05,"V"))
        deny("EMPTY_CHANGE",lambda:propose("电位间隔",.002,.0005,"V"))
        deny("INTENT_MISMATCH",lambda:propose("电位间隔",.001,.0005,"V"))
        deny("INTENT_MISMATCH",lambda:propose("电位间隔",.001,.001,"mV"))
        deny("FIELD_MISMATCH",lambda:propose("扫描速率",.01,.01,"V/s",True))
        deny("VALUE_RANGE",lambda:propose("扫描速率",.5,.5,"V/s"))
        second=propose("扫描速率",.01,.01,"V/s")
        deny("PLAN_REVIEW_REQUIRED",lambda:x.begin(second,"r2"))
        x.call("plan_inspect",plan_id=second)
        x.g=Gate(x.g.ws)
        last=x.begin(second,"r2")
        x.finish(last)
        x.call("application_status")
        deny("STOP_CONDITION",lambda:x.begin(second,"r3"))
        for task,reason in ((first,"analysis_unusable"),(last,"budget_exhausted"),(last,"objective_reached")):
            deny("INVALID_CLOSURE",lambda:x.call("campaign_pause",campaign=x.campaign,paused=True,outcome=reason,task_id=task,reason="incorrect"))
        x.call("campaign_pause",campaign=x.campaign,paused=True,outcome="analysis_unusable",task_id=last,reason="untrusted free text")
        closed=load(x.g.root/"verified-result.json")
        verify("untrusted" not in closed["reason"] and closed["rounds"][-1]["task_id"]==last,"made-up summary")
        deny("LOCKED",lambda:x.begin(second,"r3"))
        verify(len(records(x.g.w))==2,"wrong count")
    return "historical sign, unit and field mistakes, duplicate curve and closure"

FAULTS={"reset_failure":"RESET_FAILED","no_aliquot":"SAMPLE_HOLD","missing_bath":"RESOURCE_HOLD",
        "wrong_units":"UNITS_UNCONFIRMED","no_station":"RESOURCE_HOLD","empty_stock":"RESOURCE_HOLD",
        "mismatch":"SAMPLE_HOLD","blocked_site":"SITE_HOLD","bad_reference":"RESOURCE_HOLD",
        "machine_error":"DEVICE_HOLD","unknown":"DEVICE_HOLD","lost_contact":"DEVICE_HOLD",
        "lost_sample":"DIRTY_EXIT","unclean":"DIRTY_EXIT","missing_return":"DIRTY_EXIT",
        "wrong_result":"PARAMETER_MISMATCH","broken_csv":"ARTIFACT_CHECKSUM_MISMATCH"}

def fault(folder,scene):
    with Session(folder,scene) as x:
        result=deny(FAULTS[scene],x.run)
        tasks=records(x.g.w)
        expected=int(scene in {"machine_error","unknown","lost_contact","lost_sample","unclean","missing_return","wrong_result","broken_csv"})
        verify(len(tasks)==expected and not x.g.read()["closed"],"unexpected work or false success")
        if tasks:
            x.call("application_status")
            verify(not x.g.call("cv_experiment_start",dict(plan_id=tasks[0]["plan_id"],campaign=x.campaign,idempotency_key="retry"))["ok"],"unconfirmed retry")
            deny("OPERATOR_ONLY",lambda:x.call("experiment_control",task_id=tasks[0]["task_id"],action="resume"))
            verify(len(records(x.g.w))==1,"repeated execution")
        verify(not (x.g.root/"verified-result.json").exists(),"unverified report")
    return result

async def mcp_test(folder):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    from pilot import mcp_text
    import tomllib
    with Session(folder,"hit_first") as x:
        cfg=tomllib.loads(mcp_text(x.g.ws,"CV_MODEL_API_KEY"))["mcp_servers"]["cv"]
        verify("guarded/server.py" in cfg["args"][0],"guard not installed")
        params=StdioServerParameters(command=cfg["command"],args=["-B",*cfg["args"]],
               env=dict(cfg["env"],TEMP=os.environ["TEMP"],TMP=os.environ["TEMP"],OPENBLAS_NUM_THREADS="1",PYTHONDONTWRITEBYTECODE="1"))
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                catalog=(await session.list_tools()).tools
                verify({i.name:i.inputSchema for i in catalog}=={k:v["inputSchema"] for k,v in tools.TOOLS.items()},"tool schema changed")
                async def call(n,**kwargs):
                    res=await session.call_tool("cv_"+n,kwargs)
                    verify(not res.isError,str(res.content)[:270])
                    return res.structuredContent["data"]
                h=await call("application_status")
                await call("device_invoke",operation="device.probe",arguments={})
                p=(await call("plan_import",source=h["operator_policy"]["fixture_source"]))["plan_id"]
                await call("plan_inspect",plan_id=p)
                a=approval(p,x.campaign)
                a["autonomy"]["objective"]=GOAL.removeprefix("请").replace(" ","")
                a["autonomy"]["stop_conditions"].reverse()
                x.g.confirm(a)
                signed=await call("campaign_authorize",**a)
                verify(signed["autonomy"]==a["autonomy"],"grant must retain accepted text and condition order")
                early=await session.call_tool("cv_experiment_start",dict(plan_id=p,campaign=x.campaign,idempotency_key="k"))
                verify(early.isError and not records(x.g.w),"reset bypass")
                await call("device_invoke",operation="startup.reset")
                tid=(await call("experiment_start",plan_id=p,campaign=x.campaign,idempotency_key="k"))["task_id"]
                await asyncio.to_thread(x.wait,tid)
                await call("experiment_status",task_id=tid)
                e=await call("analysis_run",task_id=tid)
                verify(e["verified"]["delta_mV"]==75,"wrong synthetic analysis")
                verify(Path(e["verified"]["report"]).is_file() and Path(e["peaks_csv_ref"]).is_file(),"missing public results")
                await call("campaign_pause",campaign=x.campaign,paused=True,outcome="objective_reached",task_id=tid,reason="test")
                verify(x.g.read()["closed"]=="objective_reached","no closure")
    return f"{len(catalog)} original schemas, stdio protocol, effective preflight and closure"

def run():
    import traceback
    batch=RUNS/("checks-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    batch.mkdir(parents=True)
    print(batch,flush=True)
    entries={"history":source_test,"operator":operator_test,"idempotency":concurrent_test,
             "proposals":proposal_test,"mcp":lambda folder:asyncio.run(asyncio.wait_for(mcp_test(folder),100))}
    entries.update({key:(lambda folder,key=key:fault(folder,key)) for key in FAULTS})
    def check(name):
        start=time.monotonic()
        result=dict(name=name,passed=False)
        try:
            detail=entries[name](batch/name)
            result.update(passed=True,detail=detail)
        except Exception:
            result["error"]=traceback.format_exc()
        result.update(seconds=round(time.monotonic()-start,2))
        save(batch/(name+".json"),result)
        print(name,"PASS" if result["passed"] else "FAIL",result["seconds"],flush=True)
        return result
    with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(check,entries))
    save(batch/"results.json",rows)
    print("Passed",sum(t["passed"] for t in rows),"/",len(rows))
    return int(not all(t["passed"] for t in rows))
if __name__=="__main__":sys.exit(run())
