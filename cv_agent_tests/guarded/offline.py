"""Run the offline operator suite. Rule-based client, native CV tools and native v9 analysis."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import threading
import traceback
import sys
from lab import (GOAL,RUNS,POS,UNITS,initialize,Workspace,WorkbenchError,parameters,sha,
                 json,load,save,start_worker,prepare,time,deepcopy,Path,approval)
from gate import Gate,records,intake

def verify(ok,msg):
    if not ok:raise AssertionError(msg)

class Session:
    def __init__(self,case,scene="constant"):
        self.case=case
        case.mkdir(parents=True)
        ws=Workspace.open(initialize(case/"work"))
        self.machine=prepare(ws,scene)
        self.event=threading.Event()
        native_run=self.machine.run
        def notify(tid):
            try:native_run(tid)
            finally:self.event.set()
        self.machine.run=notify
        self.g=Gate(ws)
        self.thread=start_worker(self.machine)
        self.campaign="CV_local"
        self.source=self.g.source

    def __enter__(self):return self
    def __exit__(self,*args):
        # Stop only this fixture's worker. Never infer a physical stop from process exit.
        until=time.monotonic()+180
        while self.machine.health()["active_jobs"] and time.monotonic()<until and not self.machine.state()["fault"]:
            self.event.wait(.05)
        if self.machine.health()["active_jobs"]:
            with self.machine._db() as db:
                db.execute("INSERT OR REPLACE INTO metadata VALUES ('runner_shutdown','1')")
        else:self.machine.shutdown_runner()
        self.thread.join(30)
        verify(not self.thread.is_alive(),"runner still active")

    def call(self,n,**args):
        r=self.g.call("cv_"+n,args)
        if not r["ok"]:raise WorkbenchError(r["code"],n+" "+r.get("message",""),details=r)
        return r["data"]

    def setup(self):
        intake(GOAL)
        h=self.call("application_status")
        self.call("capabilities")
        self.call("device_invoke",operation="device.probe")
        plan=self.call("plan_import",source=h["operator_policy"]["fixture_source"])["plan_id"]
        self.call("plan_inspect",plan_id=plan)
        a=approval(plan,self.campaign)
        self.g.confirm(a)
        self.call("campaign_authorize",**a)
        if not h["gui"]["startup_reset"]:
            self.call("device_invoke",operation="startup.reset")
        return plan

    def begin(self,plan,key):
        self.event.clear()
        return self.call("experiment_start",campaign=self.campaign,plan_id=plan,idempotency_key=key)["task_id"]

    def wait(self,tid,timeout=180,interval=15):
        # Reconcile the original job if the local wake-up is late or lost.
        # The observer never resubmits, claims work, or assumes a timeout is success.
        deadline=time.monotonic()+timeout
        while True:
            notified=self.event.wait(max(0,min(interval,deadline-time.monotonic())))
            with self.machine._db() as db:
                job=db.execute("select state from jobs where id=?",(tid,)).fetchone()
            if job and job[0] in {"completed","failed","unknown","stopped","cancelled","awaiting_operator"}:
                if not notified:save(self.case/("reconciled-"+tid+".json"),dict(task_id=tid,state=job[0]))
                return
            if not self.thread.is_alive() or time.monotonic()>=deadline:
                raise WorkbenchError("UNCONFIRMED","原任务状态未确认，不启动新任务")
            self.event.clear()

    def finish(self,tid):
        self.wait(tid)
        self.call("events_read")
        status=self.call("experiment_status",task_id=tid)
        if status["state"]!="completed" or status.get("stale"):
            raise WorkbenchError("DEVICE_HOLD","unconfirmed original task")
        return self.call("analysis_run",task_id=tid)

    def run(self):
        plan=self.setup()
        seen=set()
        for index in (1,2,3):
            tid=self.begin(plan,f"local-{index}")
            data=self.finish(tid)
            e=data["verified"]
            # Independent oracle client derives its own decision from evidence.
            stop=None
            if e["sample_sha256"] in seen:stop="analysis_unusable"
            elif e["delta_mV"]<=100:stop="objective_reached"
            elif index==3:stop="budget_exhausted"
            seen.add(e["sample_sha256"])
            if stop:
                self.call("campaign_pause",campaign=self.campaign,task_id=tid,paused=True,outcome=stop,reason=stop)
                return stop
            self.call("application_status")
            old=self.call("plan_inspect",plan_id=plan)["batch"]
            field,value=("扫描速率",.01) if index==1 else ("电位间隔",.001)
            parameters(old)[field]=value
            intent=dict(analysis_id=e["analysis_id"],delta_mV=e["delta_mV"],changes={field:dict(value=value,unit=UNITS[field])})
            plan=self.call("plan_propose",batch=old,parent_task_id=tid,reason=json.dumps(intent,ensure_ascii=False))["plan_id"]
            actual=self.call("plan_inspect",plan_id=plan)
            verify(actual["batch"]==old,"readback mismatch")
        raise AssertionError("no closure")

NORMAL={"constant":("analysis_unusable",2),"distinct":("budget_exhausted",3),
        "hit_first":("objective_reached",1),"hit_second":("objective_reached",2)}

def trial(case,scene):
    start=time.monotonic()
    result=dict(case=case.name,scenario=scene,passed=False,driver="offline-reference-client")
    try:
        with Session(case,scene) as client:
            end=client.run()
            expected,n=NORMAL[scene]
            state=client.g.read()
            tasks=records(client.g.w)
            machine=client.machine.state()
            summary=load(client.g.root/"verified-result.json")
            verify(len(tasks)==len(state["evidence"])==n==machine["round"]==len(machine["receipts"]),"wrong count")
            verify(end==expected==state["closed"]==summary["outcome"] and not state["held"],"bad closure")
            verify(summary["rounds"]==state["evidence"],"inconsistent result")
            verify(all(t["state"]==t["analysis_status"]=="completed" and t["task_id"]==e["task_id"]==rec["task_id"]
                     and t["request"]["batch"]["分析仪参数"][POS]==e["params"] and rec["vessel_returned"]
                     and rec["homed"] and rec["clean"] for t,e,rec in zip(tasks,state["evidence"],machine["receipts"])),"audit")
            verify([e["delta_mV"] for e in state["evidence"]]=={
                "constant":[150,150],"distinct":[150,150,150],"hit_first":[75],"hit_second":[150,75]}[scene],"measured peaks")
            verify(all(json.loads(l)["ok"] for l in client.g.log.read_text(encoding="utf8").splitlines()),"unexpected tool rejection")
            result.update(rounds=n,decision=end,deltas=[e["delta_mV"] for e in state["evidence"]])
        result["passed"]=True
    except Exception:
        result["error"]=traceback.format_exc()
    result["seconds"]=round(time.monotonic()-start,3)
    save(case/"outcome.json",result)
    print(case.name,scene,result.get("decision","FAILED"),result["seconds"],flush=True)
    return result

def run(count=20):
    if not 1<=count<=40:raise ValueError(count)
    batch=RUNS/("offline-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    batch.mkdir(parents=True)
    scenes=[("hit_first","constant","hit_second","distinct")[i%4] for i in range(count)]
    save(batch/"series.json",dict(prompt=GOAL,scenarios=scenes,model=None,driver="offline-reference-client",
          sources={k:sha(Path(__file__).parent/k) for k in ("lab.py","gate.py","offline.py","scope_text.py")}))
    print(batch,flush=True)
    with ThreadPoolExecutor(max_workers=min(2,count)) as pool:
        rows=list(pool.map(lambda p:trial(batch/f"{p[0]:02}",p[1]),enumerate(scenes,1)))
    save(batch/"results.json",rows)
    print("Passed",sum(r["passed"] for r in rows),"/",len(rows))
    return int(not all(r["passed"] for r in rows))

if __name__=="__main__":
    sys.exit(run(int(sys.argv[1]) if len(sys.argv)>1 else 20))
