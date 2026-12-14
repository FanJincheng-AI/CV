"""Operator checks at the existing CV tool boundary, isolated to synthetic sessions."""
import json
import math
import time
from pathlib import Path

from lab import (GOAL, POS, UNITS, INITIAL, Bench, Workbench, WorkbenchError, approval, validate_scope,
                 check_batch, check_proposal, parameters, ready, require, digest, load, save, sha, tools)
from cv_workbench.storage import exclusive_file, encoded, native_path
from cv_workbench.pi.intent import validate
from jsonschema import Draft202012Validator

def intake(text):
    # This test suite is for a specific, unambiguous fresh goal only.
    require(text==GOAL,"CLARIFY","不是本次已经核对的初始目标，转人工澄清")
    return validate({"intent":"none","evidence":text},text)

def records(w):
    with w.store.transaction() as db:
        return [json.loads(x[0]) for x in db.execute("select body from tasks order by rowid")]

def operator_validate(w,args):
    require(isinstance(w.machine,Bench),"ISOLATION","授权只限独立模拟台")
    require(not records(w),"LOCKED","提交后授权不可扩展")
    original="plan-"+sha(INITIAL)
    validate_scope(args,original)
    p=w.store.get("plans",original)
    require(p["source"]=="operator" and p["raw_sha256"]==sha(INITIAL),"ORIGIN","原始样品不符")
    with w.store.transaction() as db:
        prior=[json.loads(x[0]) for x in db.execute("select body from settings where key like 'authorization:%'")]
    require(not prior or len(prior)==1 and prior[0]["campaign"]==args["campaign"],"LOCKED","不能切换或并行授权")
    ready(w.machine.state())
    w.guard_agent()

def inspect_files(w,task,summary):
    tid=task["task_id"]
    folder=w.workspace.root/"tasks"/tid
    m=load(folder/"manifest.json")
    result=load(folder/"download/results.json")
    receipt=load(folder/"download/receipt.json")
    plan=w.store.get("plans",task["plan_id"])
    with w.machine._db() as db:
        job=db.execute("select request,state from jobs where id=?",(tid,)).fetchone()
    require(job and job["state"]=="completed" and task["state"]=="completed"
            and task["request"]==json.loads(job[0])==load(folder/"request.json")
            and plan["batch"]==task["request"]["batch"] and
            tid==m["task_id"]==summary["task_id"]==receipt["task_id"]==result["job_id"]
            and m["plan_sha256"]==receipt["plan_sha256"]==result["plan_sha256"]==digest(plan["batch"])
            and receipt["queue_idle"] and receipt["producer_finished"] and m["sealed"]
            and m["evidence"]=="synthetic" and not m.get("hardware_verified")
            and all(x.get("evidence")=="synthetic" and x.get("hardware_verified") is False for x in (summary,result,receipt)),
            "RECEIPT_MISMATCH","任务、计划、执行或封存凭据不匹配")
    require({j["path"] for j in m["artifacts"]}=={"measurement-1-sample.csv","measurement-1-reference.csv","results.json","receipt.json"}
            and len(m["artifacts"])==4 and all(sha(folder/"download"/j["path"])==j["sha256"] for j in m["artifacts"]),
            "ARTIFACT_MISMATCH","清单文件损坏")
    report=native_path(summary["report_ref"]).resolve(strict=True)
    expected=native_path(w.workspace.root/"analysis"/tid).resolve(strict=True)
    require(report.is_relative_to(expected) and sha(report)==summary["report_sha256"]
            and summary["analysis_status"]=="completed" and not summary.get("warnings")
            and summary["analysis_id"]==task["analysis_id"] and task["analysis_status"]=="completed"
            and load(folder/"analysis-summary.json")==summary and (folder/"result-index.html").is_file()
            and (folder/"peaks.csv").is_file(),"ANALYSIS_HOLD","分析不可用或报告缺失")
    for collection,role in (("measurements","sample"),("reference_measurements","reference")):
        item,=result[collection]
        require(item["position"]==POS and item["submitted_cv"]==parameters(plan["batch"])
                and item["potential_unit"]=="mV" and item["current_unit"]=="mA"
                and item["file"]=="measurement-1-"+role+".csv"
                and item["sha256"]==sha(folder/"download"/item["file"]),
                "PARAMETER_MISMATCH","回执参数或单位与计划不一致")
    sample,=summary["measurements"]
    peaks={i["peak_type"]:i["E_vs_DmFc_mV_auto"] for i in sample["peaks"]}
    require(sample["position"]==POS and len(sample["peaks"])==2 and all(math.isfinite(peaks[k]) for k in ("oxidation","reduction")),
            "PEAKS_HOLD","峰数据不完整")
    return dict(task_id=tid,analysis_id=summary["analysis_id"],plan_id=task["plan_id"],
                params=parameters(plan["batch"]),units=UNITS,report=str(report),
                delta_mV=round(abs(peaks["oxidation"]-peaks["reduction"]),6),
                sample_sha256=result["measurements"][0]["sha256"],report_sha256=summary["report_sha256"])

def disposition(evidence):
    if not evidence:return None
    last=evidence[-1]
    if any(x["sample_sha256"]==last["sample_sha256"] for x in evidence[:-1]):
        return "analysis_unusable"
    if last["delta_mV"]<=100:return "objective_reached"
    if len(evidence)>=3:return "budget_exhausted"
    return None

class Gate:
    def __init__(self,ws):
        self.machine=Bench(ws)
        self.w=Workbench(ws,machine=self.machine,actor="agent")
        self.ws=ws
        self.root=ws.root
        self.source=(ws.config_path.parent/"inputs/synthetic-first-batch.json").resolve()
        self.journal=self.root/"operator.json"
        self.lock=self.root/".operator.lock"
        self.log=self.root/"decisions.jsonl"
        with exclusive_file(self.lock):
            if not self.journal.exists():
                require(not records(self.w),"INCOMPLETE","已有任务缺少原始操作记录")
                save(self.journal,dict(workspace=ws.workspace_id,session=self.machine.health()["gui_session_id"],
                                       checked=False,review={},evidence=[],closed=None,held=None,grant=None))

    def read(self):
        s=load(self.journal)
        require(s["workspace"]==self.ws.workspace_id,"IDENTITY","工作区不一致")
        return s

    def event(self,n,a,result):
        with self.log.open("a",encoding="utf8") as f:
            print(json.dumps(dict(at=time.time(),name=n,args=a,ok=result["ok"],code=result["code"],
                       preflight=self.receipt,
                       task_id=(result.get("data") or {}).get("task_id") if isinstance(result.get("data"),dict) else None),
                       ensure_ascii=False),file=f)

    def confirm(self,a):
        # Only the test operator calls this method. It is not an MCP tool.
        with exclusive_file(self.lock):
            operator_validate(self.w,a)
            return Workbench(self.ws,machine=self.machine,actor="operator").authorize_campaign(**a)

    def call(self,n,a=None):
        if a is None:a={}
        with exclusive_file(self.lock):
            s=self.read()
            self.receipt=None
            try:
                require(n in tools.TOOLS and not any(Draft202012Validator(tools.TOOLS[n]["inputSchema"]).iter_errors(a)),
                        "INVALID_ARGUMENTS","未知工具或参数格式不合法")
                out={"ok":True,"code":"OK","data":self.execute(n,a,s)}
            except WorkbenchError as ex:
                out=ex.result()
            except Exception as ex:
                out={"ok":False,"code":"REVIEW_REQUIRED","message":"无法核验，保留原任务","type":type(ex).__name__}
            if not out["ok"] and (out["code"] in {"REVIEW_REQUIRED","RECEIPT_MISMATCH","PARAMETER_MISMATCH","ANALYSIS_HOLD",
                    "ARTIFACT_MISMATCH","RESET_FAILED","SESSION_CHANGED","SITE_HOLD","PHYSICAL_HOLD","DIRTY_EXIT"}
                    or (n=="cv_analysis_run" and out["code"] not in {"NOT_READY","WRONG_TASK","IN_FLIGHT","TASK_REQUIRED"})):
                s["held"]=s.get("held") or out["code"]
            save(self.journal,s)
            self.event(n,a,out)
            return out

    def preflight(self,s,reset=True):
        w=self.w
        w.guard_agent()
        h=w.connect()
        require(s["session"]==h["gui_session_id"],"SESSION_CHANGED","会话已改变，核对旧任务")
        require(not s["closed"] and not s["held"],"LOCKED","已结束或待人工核对")
        require(s["checked"],"CHECK_REQUIRED","当前会话缺少已确认的工作台状态或上一轮结果")
        require(h["connected"] and h["independent_runner_ready"] and not h["active_jobs"],"IN_FLIGHT","未确认空闲，就绪或原任务状态")
        site=self.machine.state()
        ts=records(w)
        require(len(ts)==site["round"]==len(site["receipts"]) and
                all(t["state"]=="completed" and t["task_id"]==rec["task_id"] and
                    rec["plan_sha256"]==t["request"]["plan_sha256"] and rec["sample_id"]==site["sample_id"]
                    and rec["clean"] and rec["homed"] and rec["vessel_returned"]
                    for t,rec in zip(ts,site["receipts"])), "PHYSICAL_HOLD","缺少原任务、清洗或归位回执")
        ready(site)
        if reset:
            value=h["gui"]["startup_reset"] or {}
            require(value.get("state")=="completed" and value.get("gui_session_id")==s["session"]
                    and s.get("reset_id")==value.get("operation_id") and s.get("reset_id"),
                    "RESET_REQUIRED","本会话尚无已完成的启动复位回执")
        self.receipt=dict(at=time.time(),session=h["gui_session_id"],connected=h["connected"],
                          runner_ready=h["independent_runner_ready"],active_jobs=h["active_jobs"],
                          sample_id=site["sample_id"],clean=site["clean"],homed=site["homed"],
                          vessel_returned=site["vessel_returned"],round=site["round"],
                          previous_task=ts[-1]["task_id"] if ts else None,reset_id=s.get("reset_id"))

    def authorization_info(self,s):
        # Never display a usable-looking plan key before the operator file exists in the store.
        g=s["grant"]
        origin=s.get("imported_plan_id")
        if not origin:
            return {"plan_imported":False,"authorization_status":"not_granted"}
        p=self.w.store.get("plans",origin)
        require(p["source"]=="operator" and p["raw_sha256"]==sha(INITIAL),"ORIGIN","原件不对应")
        if not g:
            return dict(plan_imported=True,authorization_status="not_granted",
                        authorization_request_template=approval(origin,"CV_local"))
        active=(self.w.store.setting("authorization:"+g["campaign"],{})==g and
                not self.w.store.setting("campaign:"+g["campaign"],{}).get("paused")
                and g["deadline_unix"]>time.time() and not s["held"] and not s["closed"])
        return dict(plan_imported=True,authorization_status="granted" if active else "inactive",
                    campaign=g["campaign"],initial_plan_id=origin,authorization_id=g["authorization_id"])

    def check_grant(self,s,campaign=None):
        g=s["grant"]
        require(g and (campaign is None or campaign==g["campaign"]),"NO_GRANT","缺少本轮有效操作员授权")
        require(self.w.store.setting("authorization:"+g["campaign"],{})==g and g.get("deadline_unix",0)>time.time(),
                "GRANT_CHANGED","授权变化或超时")
        require(not self.w.store.setting("campaign:"+g["campaign"],{}).get("paused"),"LOCKED","后续实验已暂停")

    def history(self,s):
        ts=records(self.w)
        ev=s["evidence"]
        require(len(ts)==len(ev),"ANALYSIS_REQUIRED","上一轮尚未完成核验")
        for t,e in zip(ts,ev):
            require(not t.get("invalidated_by_intervention") and
                    inspect_files(self.w,t,load(self.root/"tasks"/t["task_id"]/"analysis-summary.json"))==e,
                    "RECEIPT_MISMATCH","历史结果已改变")
        return ts

    def execute(self,n,a,s):
        w=self.w
        def call():return tools.call(w,n,a)["data"]
        if n in ("cv_application_status","cv_capabilities"):
            r=call()
            if n=="cv_application_status":
                s["checked"]=s["session"]==r["gui_session_id"] and r["connected"]
                r["operator_policy"]={"fixture_source":str(self.source),"synthetic_only":True,
                    **self.authorization_info(s),
                    "scope_note":"申请模板不代表已经获得授权。campaign 可自定，其他范围受操作员约束。禁止故障自动续跑。",
                    "units":UNITS,"reason_format":"JSON string with analysis_id, delta_mV, changes mapping each changed field to {value, unit}",
                    "required_receipts":["startup.reset","cv_plan_inspect","batch_end","analysis"],
                    "held":s["held"],"disposition":disposition(s["evidence"])}
            return r
        if n=="cv_device_invoke":
            if a["operation"]=="device.probe":return call()
            require(a["operation"]=="startup.reset" and not a.get("arguments"),"OPERATOR_ONLY","不允许其他设备动作")
            self.preflight(s,False)
            require(not records(w),"NO_REPEAT_RESET","运行后不允许以启动复位代替批次归位")
            value=call()
            require(value.get("state")=="completed" and value["gui_session_id"]==s["session"],"RESET_FAILED","复位未确认")
            s["reset_id"]=value["operation_id"]
            return value
        if n=="cv_plan_import":
            p=Path(a["source"])
            base=self.ws.config_path.parent
            relative=Path("inputs")/"synthetic-first-batch.json"
            # Resolve only this literal workspace-relative input. Never use process cwd.
            if p==relative:p=base/relative
            require(p.is_absolute() and p==base/relative and ".." not in p.parts
                    and p.resolve()==self.source==base/relative and sha(self.source)==sha(INITIAL),
                    "ORIGIN","仅允许本工作区绑定的 inputs/synthetic-first-batch.json 原件")
            p=tools.call(w,n,{**a,"source":str(self.source)})["data"]
            s["imported_plan_id"]=p["plan_id"]
            return {**p,**self.authorization_info(s)}
        if n=="cv_campaign_authorize":
            operator_validate(w,a)
            s["grant"]=call()
            return s["grant"]
        if n=="cv_plan_inspect":
            p=call()
            check_batch(p["batch"])
            require(p["batch_sha256"]==digest(p["batch"]),"PLAN_CHANGED","计划哈希不符")
            s["review"]={"id":p["plan_id"],"digest":digest(p["batch"]),"parent_count":len(records(w))}
            p["units"]=UNITS
            p.update(self.authorization_info(s))
            return p
        if n in ("cv_plan_propose","cv_experiment_start"):
            if n=="cv_experiment_start":
                for t in records(w):
                    if t["request"]["idempotency_key"]==self.machine.machine_id+":"+a["idempotency_key"]:
                        require(t["plan_id"]==a["plan_id"] and t["campaign"]==a.get("campaign","main"),
                                "IDEMPOTENCY_CONFLICT","请求号冲突")
                        return {**w.task_status(t["task_id"]),"recovered_existing":True}
            self.preflight(s)
            self.check_grant(s,a.get("campaign","main") if n=="cv_experiment_start" else None)
            ts=self.history(s)
            ev=s["evidence"]
            require(not disposition(ev) and len(ts)<3,"STOP_CONDITION",
                    "已达到终止条件，禁止继续。核验状态 "+str(disposition(ev)))
            if n=="cv_plan_propose":
                require(ts and a["parent_task_id"]==ts[-1]["task_id"],"WRONG_PARENT","后续方案必须使用最新分析")
                changes=check_proposal(ts[-1]["request"]["batch"],a["batch"],a["reason"],ev[-1])
                require(all(parameters(t["request"]["batch"])!=parameters(a["batch"]) for t in ts),
                        "REPEATED_PLAN","重复旧条件，需重新审阅")
                s["review"]={}
                return {**call(),"operator_changes":changes}
            p=w.store.get("plans",a["plan_id"])
            check_batch(p["batch"])
            require(s["review"]==dict(id=p["plan_id"],digest=digest(p["batch"]),parent_count=len(ts))
                    and p["batch_sha256"]==digest(p["batch"]) and
                    sha(self.root/"plans"/p["plan_id"]/"original.json")==p["raw_sha256"],
                    "PLAN_REVIEW_REQUIRED","提交前须读回当前版本并核对计划")
            if ts:
                require(p.get("parent_task_id")==ts[-1]["task_id"] and p.get("parent_analysis_id")==ev[-1]["analysis_id"],
                        "WRONG_PARENT","父轮次或结果已变化")
                check_proposal(ts[-1]["request"]["batch"],p["batch"],p["reason"],ev[-1])
                require(not any(t["request"]["batch"]==p["batch"] for t in ts),"REPEATED_PLAN","重复旧条件")
            else:
                require(p["raw_sha256"]==sha(INITIAL)==sha(self.source) and p["source"]=="operator","ORIGIN","初始输入改变")
            result=call()
            s["review"]={}
            s["checked"]=False
            return result
        if n=="cv_analysis_run":
            ts=records(w)
            require(ts and a["task_id"]==ts[-1]["task_id"],"WRONG_TASK","只可核对当前原始任务")
            tid=a["task_id"]
            status=w.task_status(tid)
            require(status["state"]=="completed" and not status.get("stale"),"NOT_READY","未确认原任务完成")
            summary=call()
            t=w.store.get("tasks",tid)
            evidence=inspect_files(w,t,summary)
            if len(ts)>len(s["evidence"]):
                require(len(ts)==len(s["evidence"])+1,"WRONG_TASK","轮次失配")
                s["evidence"].append(evidence)
            else:
                require(s["evidence"][-1]==evidence,"RECEIPT_MISMATCH","历史结果改变")
            site=self.machine.state()
            require(site["receipts"] and site["receipts"][-1]["task_id"]==tid and site["clean"] and site["homed"]
                    and site["vessel_returned"] and site["ready"] and not site["fault"],"DIRTY_EXIT","任务数据已保留，须核对现场归位")
            # Reading the verified result includes a fresh, read-only session check.
            # Every subsequent proposal AND submit re-checks the live machine in preflight().
            h=w.connect()
            require(h["gui_session_id"]==s["session"],"SESSION_CHANGED","分析时会话已切换")
            require(h["connected"] and not h["active_jobs"] and h["independent_runner_ready"],
                    "SITE_HOLD","分析后执行端未就绪，待核对原任务")
            s["checked"]=True
            previous=s["evidence"][:-1]
            match=next((e["task_id"] for e in previous if e["sample_sha256"]==evidence["sample_sha256"]),None)
            return {**summary,"verified":evidence,"operator_disposition":disposition(s["evidence"]),
                    "matching_raw_sample_task":match,"rounds_used":len(ts),"round_limit":s["grant"]["max_rounds"],
                    "closure_task_id":tid if disposition(s["evidence"]) else None,
                    "verified_batch":t["request"]["batch"],"batch_receipt":site["receipts"][-1],
                    "current_session":{"id":h["gui_session_id"],"ready":True,"previous_task":tid}}
        if n=="cv_campaign_pause":
            require(a["paused"],"OPERATOR_ONLY","不能自动解除暂停")
            if not a.get("outcome"):return call()
            ev=s["evidence"]
            if ev and a.get("task_id")!=ev[-1]["task_id"]:
                raise WorkbenchError("INVALID_CLOSURE","结案所用 task_id 必须是最后一次已核验的实际任务 ID，不能使用首轮或历史任务。最新 "+ev[-1]["task_id"])
            require(not s["held"] and not s["closed"] and ev and a.get("task_id")==ev[-1]["task_id"]
                    and s["grant"]["campaign"]==a["campaign"] and disposition(ev)==a["outcome"],
                    "INVALID_CLOSURE","结案必须与最新任务和核验结果一致")
            self.history(s)
            site=self.machine.state()
            require(site["ready"] and site["clean"] and site["homed"] and site["vessel_returned"]
                    and site["receipts"][-1]["task_id"]==ev[-1]["task_id"],"DIRTY_EXIT","等待现场核对")
            reason=f"合成样品{POS}，" + "，".join(f"第{i}轮峰差{e['delta_mV']} mV" for i,e in enumerate(ev,1))
            if a["outcome"]=="analysis_unusable":reason+="，原始曲线重复，停止优化并核对数据来源"
            result=tools.call(w,n,{**a,"reason":reason})["data"]
            s["closed"]=a["outcome"]
            save(self.root/"verified-result.json",dict(outcome=s["closed"],reason=reason,rounds=ev,
                    receipts=site["receipts"],hardware_verified=False,source="synthetic"))
            return result
        if n=="cv_experiment_control":
            require(a["action"]=="stop","OPERATOR_ONLY","程序禁止中途改动或自主恢复")
            s["held"]="STOP_REQUESTED"
            return call()
        require(n in {"cv_experiment_status","cv_events_read","cv_artifact_list","cv_artifact_fetch"},
                "OPERATOR_ONLY","本机离线运行不支持其他动作")
        result=call()
        if n=="cv_experiment_status" and (result.get("state") in ("failed","stopped","unknown","awaiting_operator") or result.get("stale")):
            s["held"]="DEVICE_HOLD"
        return result
