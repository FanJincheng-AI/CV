"""Read-only per-session evaluation; --save writes local metrics/summary after a whole batch exits."""
import argparse
from collections import Counter
from pathlib import Path
import json
import statistics
from policy import BASE, GOAL, RUNS, sha
from verify import verify, load, check, source_directory

OLD = "20261213-204829"
SCENES = {"constant":"曲线重复", "hit_second":"次轮达标", "distinct":"三轮耗尽", "hit_first":"首轮达标"}

def entries(path):
    if not path.is_file():return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.endswith("}")]

def evaluate(folder,scene):
    root=folder/"work/data"
    t=entries(folder/"trace.jsonl")
    d=entries(root/"decisions.jsonl")
    r=load(folder/"result.json") if (folder/"result.json").is_file() else {}
    state=load(root/"operator.json") if (root/"operator.json").is_file() else {}
    host_denials=[{"sec":a["sec"],"reason":a["reason"]} for a in t
                  if a["event"]=="operator" and a["request"]=="cv_campaign_authorize" and not a["accepted"]]
    read_denials=[{"sec":a["sec"],"reason":a["reason"]} for a in t if a["event"]=="read_request" and not a["allowed"]]
    blocked=[dict(line=j,tool=v["name"],code=v["code"]) for j,v in enumerate(d,1) if not v["ok"]]
    item=dict(case=folder.name,scene=scene,model=r.get("model"),seconds=r.get("seconds"),
              state=r.get("stop","no_result"),outcome=state.get("closed"),held=state.get("held"),
              rounds=r.get("tasks",0),calls=len(d),blocked=blocked,host_denials=host_denials,
              read_denials=read_denials,read_count=sum(1 for v in t if v["event"]=="read_request"),
              turn_count=sum(x["event"]=="turn/started" for x in t),deliveries=r.get("delivery",[]),
              mcp_errors=sum(x["event"]=="tool_error" for x in t),
              prompt_match=(folder/"user-prompt.txt").exists() and
                 (folder/"user-prompt.txt").read_text(encoding="utf8")==GOAL,
              verified=False,usage=r.get("last_usage",{}))
    item["analysis"]=[{"task_id":e["task_id"],"delta_mV":e["delta_mV"],
                       "settings":[e["params"][k] for k in ("扫描速率","电位间隔","顶点电位1","顶点电位2")],
                       "digest":e["sample_sha256"]} for e in state.get("evidence",[])]
    item["operator_needed"]=[{"sec":e["sec"],"request":e["request"],"reason":e["reason"]}
                             for e in t if e["event"]=="operator_needed"]
    item["operator_replies"]=sum(e["event"]=="operator" for e in t)
    item["timing"]={name:[x["sec"] for x in t if x["event"]=="tool" and x.get("name")==name and x.get("ok")]
                    for name in ["cv_campaign_authorize","cv_device_invoke","cv_experiment_start","cv_analysis_run","cv_campaign_pause"]}
    item["followups_without_manual_query"]=0
    item["followups"]=0
    after=False
    explicit=False
    for v in d:
        if not v["ok"]:continue
        if v["name"]=="cv_application_status":explicit=True
        if v["name"]=="cv_experiment_start":
            if after:
                item["followups"]+=1
                if not explicit:item["followups_without_manual_query"]+=1
            after=True
            explicit=False
    try:
        check(item["prompt_match"] and r["model"]=="hy4-flash" and r.get("exit")==0 and item["turn_count"]>0,"no completed agent")
        evidence=verify(folder,scene,True)
        check(item["rounds"]==evidence["rounds"] and item["outcome"]==evidence["outcome"],"count mismatch")
        item["verified"]=True
    except Exception as exc:item["issue"]=type(exc).__name__+" "+str(exc)[:180]
    return item

def total(rows):
    n=len(rows)
    d=[r["seconds"] for r in rows if r["seconds"] is not None]
    return dict(sessions=n,verified=sum(r["verified"] for r in rows),
                operator_needed=sum(len(r["operator_needed"]) for r in rows),
                operator_replies=sum(r["operator_replies"] for r in rows),
                rounds=sum(r["rounds"] for r in rows),audited_rounds=sum(r["rounds"] for r in rows if r["verified"]),
                no_gate_errors=sum(r["verified"] and not r["blocked"] for r in rows),
                no_mcp_errors=sum(r["verified"] and not r["mcp_errors"] and not r["host_denials"] and not r["blocked"] for r in rows),
                no_denials=sum(r["verified"] and not r["mcp_errors"] and not r["host_denials"] and not r["blocked"]
                               and not r["read_denials"] for r in rows),
                matching_prompts=sum(r["prompt_match"] for r in rows),calls=sum(r["calls"] for r in rows),
                blocked=sum(len(r["blocked"]) for r in rows),codes=dict(Counter(x["code"] for r in rows for x in r["blocked"])),
                host_denials=sum(len(r["host_denials"]) for r in rows),mcp_errors=sum(r["mcp_errors"] for r in rows),
                read_denials=sum(len(r["read_denials"]) for r in rows),read_count=sum(r["read_count"] for r in rows),
                mean_seconds=round(statistics.mean(d),2) if d else None,
                median_seconds=round(statistics.median(d),2) if d else None,
                followups=sum(r["followups"] for r in rows),
                server_only=sum(r["followups_without_manual_query"] for r in rows),
                cases_with_automatic_events=sum(bool(r["deliveries"]) for r in rows))

def audit(batch,partial=False):
    spec=load(batch/"series.json")
    check(spec["prompt"]==GOAL and spec["model"]=="hy4-flash" and spec["planned"]==len(spec["scenarios"]),"scope mismatch")
    code=source_directory(batch)
    for k,v in spec["sources"].items():check(sha(code/k)==v,"program changed "+k)
    if batch.name!=OLD:
        launcher=code/"run.py" if code.parent.name=="history" else BASE/"run.py"
        check(spec["launcher_sha256"]==sha(launcher),"launcher changed")
    source=code if (code/"trial.py").is_file() else BASE
    check(sha(source/"policy.py")==spec["policy_sha256"] and sha(source/"trial.py")==spec["runner_sha256"],"harness changed")
    if spec.get("operator_mode")=="initial-grant-only":
        local=code/"local_cv.py" if (code/"local_cv.py").is_file() else BASE.parent/"local_cv.py"
        check(sha(local)==spec["local_cv_sha256"],"local chat changed")
    rows=[]
    for i,scene in enumerate(spec["scenarios"],1):
        folder=batch/f"{i:02}"
        if not (batch/(folder.name+".log")).exists():
            if partial: continue
            raise RuntimeError("Session has not exited "+folder.name)
        rows.append(evaluate(folder,scene))
    return dict(batch=batch.name,summary=total(rows),scenarios={k:total([r for r in rows if r["scene"]==k])
                         for k in dict.fromkeys(spec["scenarios"])},sessions=rows)

def render(data):
    s=data["summary"]
    lines=["# hy4-flash 逐次核验记录","","> "+GOAL,"",
           f"真实模型会话 {s['sessions']} 次，工作台及结果核验通过 {s['verified']} 次，共 {s['audited_rounds']} 轮。所有执行均为模拟。","",
           "表中拦截按工具入口统计，授权答复和本地读取拒绝另外列出。耗时单位为秒。","",
           "|会话与终端|场景|核验|秒|各轮峰差 mV|工具入口拒绝 / 请求|授权拒绝|读取拒绝|记录|",
           "|---|---|---|---:|---|---:|---:|---:|---|"]
    for r in data["sessions"]:
        c=r["case"]
        ms=" → ".join(str(x["delta_mV"]) for x in r["analysis"]) or "—"
        result="通过" if r["verified"] else r["state"]
        refs=f"[过程]({c}/trace.jsonl) · [决策]({c}/work/data/decisions.jsonl)"
        if r["outcome"]:refs+=f" · [回执]({c}/work/data/verified-result.json)"
        lines.append(f"|[{c}]({c}/terminal.txt)|{SCENES[r['scene']]}|{result}|{r['seconds']}|{ms}|{len(r['blocked'])} / {r['calls']}|{len(r['host_denials'])}|{len(r['read_denials'])}|{refs}|")
    lines.extend(["","## 被拒绝的工具入口请求","","行号对应各会话的 decisions.jsonl。","","|会话|行号|工具|代码|","|---|---:|---|---|"])
    for r in data["sessions"]:
        for e in r["blocked"]:
            c=r["case"]
            lines.append(f"|{c}|[{e['line']}]({c}/work/data/decisions.jsonl#L{e['line']})|{e['tool']}|{e['code']}|")
    lines.extend(["","## 每轮实参","","以下单位只适用于合成工作区。","","|会话|轮次|扫描速率 V/s|电位间隔 V|顶点一 V|顶点二 V|峰差 mV|结果|","|---|---|---:|---:|---:|---:|---:|---|"])
    for r in data["sessions"]:
        for j,e in enumerate(r["analysis"],1):
            c=r["case"]
            lines.append(f"|{c}|{j}|"+"|".join(str(x) for x in e["settings"])+f"|{e['delta_mV']}|[查看]({c}/work/data/tasks/{e['task_id']}/result-index.html)|")
    return "\n".join(lines)+"\n"

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("batch")
    p.add_argument("--save",action="store_true")
    p.add_argument("--partial",action="store_true")
    args=p.parse_args()
    folder=(RUNS/args.batch).resolve()
    check(folder.parent==RUNS.resolve(),"batch")
    data=audit(folder,args.partial)
    print(data["summary"])
    if args.save and not args.partial:
        (folder/"metrics.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
        (folder/"sessions.md").write_text(render(data),encoding="utf8")
