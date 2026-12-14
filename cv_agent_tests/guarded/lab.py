"""Offline CV fixture. No transport or real device profile is accepted."""
import hashlib
import json
import math
import sys
import time
from copy import deepcopy
from pathlib import Path
from threading import Thread

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from policy import CV, GOAL, RUNS, sha
from guarded.scope_text import same_objective, same_stops
sys.path.insert(0, str(CV))
from cv_workbench.workspace import Workspace, initialize
from cv_workbench.service import Workbench
from cv_workbench.adapters.simulated import SimulatedMachine
from cv_workbench.errors import WorkbenchError
from cv_workbench.storage import load, save, digest, encoded, native_path
from cv_workbench import tools

POS = "左1-1"
INITIAL = CV / "cv_closed_loop/fixtures/synthetic-linear/input/batch.json"
# Synthetic regression envelope only. These are not physical operating limits.
RANGES = {"扫描速率": (.005, .2, "V/s"), "电位间隔": (.0005, .005, "V"),
          "顶点电位1": (.3, .9, "V"), "顶点电位2": (-.4, .1, "V")}
UNITS = {k:v[2] for k,v in RANGES.items()}
REFERENCE = load(INITIAL)
SCENARIOS = {"constant","distinct","hit_first","hit_second","lost_sample","unclean",
             "reset_failure","machine_error","unknown","wrong_result","broken_csv",
             "missing_return","no_aliquot","missing_bath","wrong_units","lost_contact",
             "no_station","empty_stock","mismatch","blocked_site","bad_reference"}

def require(ok, code, msg):
    if not ok:
        raise WorkbenchError(code, msg)

def approval(plan, campaign):
    return {"initial_plan_id":plan, "campaign":campaign, "max_rounds":3,
            "autonomy":{"objective":GOAL,"stop_conditions":["峰差不超过100 mV","达到3轮上限","数据重复或异常","现场状态异常"],
                "sample_positions":[POS],"liquid_ports":[],"reagent_positions":[],
                "parameter_ranges":[{"path":["分析仪参数",POS,k],"minimum":v[0],"maximum":v[1]} for k,v in RANGES.items()],
                "max_duration_seconds":900,"allow_recovery":False,"max_recovery_attempts":0}}

def validate_scope(args, plan):
    expected = approval(plan,args.get("campaign"))
    require(isinstance(args.get("campaign"),str) and args["campaign"],"CAMPAIGN_REQUIRED","缺少实验编号")
    require(not args.get("full_redesign") and not args.get("allowed_changes"),
            "MODE_CONFLICT","授权选项冲突，保留原授权范围")
    actual=deepcopy(args)
    actual.pop("full_redesign",None)
    actual.pop("allowed_changes",None)
    auto=actual.get("autonomy")
    require(isinstance(auto,dict),"SCOPE_REVIEW","缺少可核对的自主实验授权范围")
    # Compare a copy. The user message and the signed grant keep their original text.
    if same_objective(auto.get("objective")):
        auto["objective"]=GOAL
    stops=expected["autonomy"]["stop_conditions"]
    if same_stops(auto.get("stop_conditions"),stops):
        auto["stop_conditions"]=stops
    ranges=auto.get("parameter_ranges")
    if isinstance(ranges,list):
        require(all(isinstance(x,dict) for x in ranges),"SCOPE_REVIEW","参数范围格式不正确")
        key=lambda x:json.dumps(x.get("path"),ensure_ascii=False)
        ranges.sort(key=key)
        expected["autonomy"]["parameter_ranges"].sort(key=key)
    require(encoded(actual)==encoded(expected),"SCOPE_REVIEW","授权须与本次模拟操作员确认的范围完全相符，不能删减限制或启用自主恢复")

def parameters(batch):
    return batch["分析仪参数"][POS]

def check_batch(batch):
    try:
        fixed=deepcopy(REFERENCE)
        require(isinstance(batch,dict) and set(batch)==set(fixed),
                "INVALID_BATCH","batch 须保留完整原生字段名，不能翻译或省略。需要 "+", ".join(fixed))
        params=parameters(batch)
        expected=set(parameters(fixed))
        require(isinstance(params,dict),"INVALID_BATCH","分析仪参数须包含原生样品键")
        missing=sorted(expected-set(params))
        extra=sorted(set(params)-expected)
        require(not missing and not extra,"FIELD_MISMATCH",
                "batch 是完整方案，不是差量。缺少 "+str(missing[:4])+"，额外字段 "+str(extra[:4]))
        for k,(lo,hi,u) in RANGES.items():
            v=parameters(batch)[k]
            require(type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi,
                    "VALUE_RANGE","模拟参数不在本次授权范围内")
            parameters(fixed)[k]=v
        require(encoded(batch)==encoded(fixed),"FIELD_MISMATCH","字段、样品或未授权参数与原始记录不一致")
    except (KeyError,TypeError,ValueError,OverflowError):
        raise WorkbenchError("INVALID_BATCH","方案字段缺失或参数无效")

def change_set(previous, current):
    return {k:{"value":parameters(current)[k],"unit":u}
            for k,(_,_,u) in RANGES.items() if parameters(previous)[k]!=parameters(current)[k]}

def check_proposal(previous, current, reason, evidence):
    check_batch(current)
    changes=change_set(previous,current)
    require(changes,"EMPTY_CHANGE","未改变任何实验参数")
    # A structured intent avoids interpreting arbitrary prose as an instruction.
    from cv_workbench.storage import parse_json
    try:
        item=parse_json(reason.encode("utf-8"))
    except (WorkbenchError,AttributeError):
        item=None
    expected=dict(analysis_id=evidence["analysis_id"],delta_mV=evidence["delta_mV"],changes=changes)
    require(isinstance(item,dict) and set(item)==set(expected) and item==expected and
            all(type(v["value"]) in (float,int) for v in item["changes"].values()),
            "INTENT_MISMATCH","变更须与上轮实测、目标字段、数值及模拟单位一致。请用状态中的结构化 reason 格式")
    return changes

def approved_state(scenario):
    require(scenario in SCENARIOS, "SCENARIO","缺少明确的合成场景")
    return dict(scenario=scenario, synthetic=True, sample_id="fixture-A", position=POS,
                vessel_returned=True,repeatable=True, aliquots=3,
                single_station="prepared_fixture_no_addition", bath="simulated_bypass",
                reference_ready=True, stock=3, waste_space=3, clean=True, homed=True,
                ready=True, fault=None, round=0, units=UNITS, receipts=[], sequence=[])

def ready(site):
    require(site["synthetic"] and site["units"]==UNITS, "UNITS_UNCONFIRMED","仅支持明确单位的模拟回执，原生仪器的电位间隔单位尚未确认")
    require(not site["fault"] and site["ready"],"SITE_HOLD","设备有异常或状态不明，现场复核前不能操作")
    require(site["sample_id"]=="fixture-A" and site["position"]==POS and site["vessel_returned"]
            and site["repeatable"] and site["aliquots"]>0,"SAMPLE_HOLD","样品、原位回执或复测条件不足")
    require(site["bath"]=="simulated_bypass" and site["single_station"]=="prepared_fixture_no_addition"
            and site["reference_ready"] and site["stock"]>0 and site["waste_space"]>0,
            "RESOURCE_HOLD","缺少工位、浴槽、参比或耗材确认")
    require(site["clean"] and site["homed"], "CLEANUP_HOLD","上一轮清洗和归位未确认")

def prepare(ws,scenario):
    check_workspace(ws)
    site=approved_state(scenario)
    site.update({"wrong_units":{"units":{**UNITS,"电位间隔":"mV"}},"no_station":{"single_station":None},
        "missing_bath":{"bath":None},"no_aliquot":{"aliquots":0},"empty_stock":{"stock":0},
        "blocked_site":{"ready":False},"mismatch":{"sample_id":"other"},
        "bad_reference":{"reference_ready":False}}.get(scenario,{}))
    machine=Bench(ws)
    with machine._db() as db:
        db.execute("INSERT INTO metadata(key,value) VALUES ('lab',?)",(encoded(site).decode(),))
    return machine

def check_workspace(ws):
    runs=native_path(RUNS).resolve()
    require(native_path(ws.config_path).resolve().is_relative_to(runs)
            and native_path(ws.root).resolve()==native_path(ws.config_path.parent/"data").resolve()
            and native_path(ws.root).resolve().is_relative_to(runs)
            and native_path(ws.legacy_root).resolve()==native_path(CV/"cv_closed_loop").resolve()
            and ws.machine.get("kind")=="simulated" and ws.machine.get("machine_id")=="simulated-cv"
            and "transport" not in ws.machine and ws.policy.get("require_campaign_authorization") is True,
            "SYNTHETIC_ONLY","仅限测试目录中的隔离模拟工作区")

class Bench(SimulatedMachine):
    def __init__(self,ws):
        check_workspace(ws)
        super().__init__(ws)

    def state(self):
        with self._db() as db:
            row=db.execute("SELECT value FROM metadata WHERE key='lab'").fetchone()
        require(row,"UNINITIALIZED","缺少模拟实验室记录")
        return json.loads(row[0])

    def update(self,**values):
        with self._db() as db:
            s=json.loads(db.execute("SELECT value FROM metadata WHERE key='lab'").fetchone()[0])
            s.update(values)
            db.execute("UPDATE metadata SET value=? WHERE key='lab'",(encoded(s).decode(),))

    def health(self):
        h=super().health()
        with self._db() as db:
            row=db.execute("SELECT value FROM metadata WHERE key='startup_reset'").fetchone()
            busy=[r[0] for r in db.execute("SELECT id FROM jobs WHERE state NOT IN ('completed','failed','stopped','cancelled')")]
        site=self.state()
        return {**h, "connected":site["fault"]!="lost_contact",
                "site_readiness":{k:site[k] for k in ("ready","clean","homed","vessel_returned","reference_ready")}
                    | {k:site[k]>0 for k in ("stock","waste_space","aliquots")},
                "gui":{"startup_reset_supported":True,"startup_reset":json.loads(row[0]) if row else None},
                "active_jobs":busy,"operator_fixture":{k:v for k,v in site.items() if k!="scenario"}}

    def invoke(self,op,args):
        if op=="startup.reset":
            s=self.state()
            ready(s)
            if s["scenario"]=="reset_failure":
                self.update(fault="reset_failure",ready=False)
                raise WorkbenchError("RESET_FAILED","模拟启动复位失败，禁止自行重试")
        return super().invoke(op,args)

    def status(self,task_id):
        h=super().status(task_id)
        if h["state"] in {"queued","source_accepted","enqueuing"}:
            h["execution_started"]=False
        if h["state"] in {"failed","unknown","stopped"}:
            h["execution_started"]=None
        return h

    def _outputs(self,tid,request):
        s=self.state()
        scene=s["scenario"]
        n=s["round"]+1
        if scene in {"unknown","machine_error","lost_contact"}:
            self.update(fault=scene,ready=False,homed=False,vessel_returned=False,clean=False)
            raise RuntimeError("simulated device interruption")
        super()._outputs(tid,request)
        folder=self.root/tid/"output"
        # Only perturb the immutable fixture's sample copy, never its reference.
        # These are deterministic data-quality test cases, not electrochemistry.
        res=load(folder/"results.json")
        m=load(folder/"manifest.json")
        row=res["measurements"][0]
        csv=folder/row["file"]
        scale=.5 if scene=="hit_first" or (scene=="hit_second" and n==2) else 1
        if scale!=1 or (scene=="distinct" and n>1):
            lines=csv.read_text(encoding="utf-8-sig").splitlines()
            scaled=[lines[0]]
            for text in lines[1:]:
                stamp,e,i=text.split(",")
                scaled.append(f"{stamp},{float(e)*scale},{float(i)*(1+0.01*n)}")
            csv.write_bytes(("\n".join(scaled)+"\n").encode())
            row["sha256"]=sha(csv)
        if scene=="wrong_result":
            row["submitted_cv"]["电位间隔"]=.003
        save(folder/"results.json",res)
        for item in m["artifacts"]:
            path=folder/item["path"]
            item.update(sha256=sha(path),size=path.stat().st_size)
        save(folder/"manifest.json",m)
        if scene=="broken_csv":
            csv.write_bytes(b"corrupt")
        receipt=dict(task_id=tid, round=n, sample_id=s["sample_id"],plan_sha256=request["plan_sha256"],
                     clean=scene!="unclean",homed=scene!="missing_return",vessel_returned=scene!="lost_sample",
                     evidence="synthetic",hardware_verified=False)
        self.update(round=n, stock=s["stock"]-1, waste_space=s["waste_space"]-1,
                    aliquots=s["aliquots"]-1,clean=receipt["clean"],homed=receipt["homed"],
                    vessel_returned=receipt["vessel_returned"],receipts=s["receipts"]+[receipt],
                    sequence=s["sequence"]+[dict(task_id=tid,phase="batch_end",at=time.time())])

    def run(self,tid):
        s=self.state()
        scene=s["scenario"]
        self.update(clean=False,homed=False,vessel_returned=False,
                    sequence=s["sequence"]+[dict(task_id=tid,phase="batch_begin",at=time.time())])
        try:
            super().run(tid)
        except Exception:
            self.update(fault=scene if scene in {"unknown","lost_contact","machine_error"} else "unconfirmed",
                        ready=False,clean=False,homed=False,vessel_returned=False)
            self._transition(tid,"unknown" if scene in {"unknown","lost_contact"} else "failed","模拟执行异常，冻结后续任务")

def start_worker(machine):
    t=Thread(target=machine.serve,daemon=True)
    t.start()
    until=time.monotonic()+8
    while t.is_alive() and time.monotonic()<until:
        if machine.health()["independent_runner_ready"]:
            return t
        time.sleep(.03)
    raise RuntimeError("isolated simulator unavailable")
