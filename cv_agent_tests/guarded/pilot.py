"""Optional live model, isolated simulated CV. No autonomous authority for the model."""
import functools
import json
import sys
from pathlib import Path
from lab import (CV, GOAL, RUNS, INITIAL, Bench, Workspace, WorkbenchError, load, save,
                 prepare, start_worker, sha, require)
from gate import operator_validate,intake
from verify import lines,verify_unattended
import trial
from cv_workbench import service
from cv_workbench.pi import config, intent

def mcp_text(ws,key_env=None):
    native=(CV/"cv_workbench/run.py").resolve().as_posix()
    target=Path(__file__).with_name("server.py").resolve().as_posix()
    text=original_config(ws,key_env)
    require(text.count(native)==1,"CONFIG","未定位到模拟工作区的 MCP 入口")
    return text.replace(native,target)

def approve(w,args,original):
    try:
        require(sha(INITIAL)==original,"ORIGIN","原始文件已变化")
        operator_validate(w,args)
        return True,"bounded_operator_scope"
    except WorkbenchError as ex:
        return False,ex.code

def interpret(runtime,text,context):
    if text==GOAL and not flags["initial"]:
        flags["initial"]=True
        return intake(text)
    return intent.interpret(runtime,text,context)

def initialize(path):
    cfg=original_init(path)
    prepare(Workspace.open(cfg),flags["scenario"])
    return cfg

def start(machine):
    t=start_worker(machine)
    flags["runner"]=t
    return t

flags={"initial":False}
original_config=config.mcp_text
original_init=trial.initialize

def main(path):
    path=path.resolve()
    require(path.is_relative_to(RUNS.resolve()) and not path.exists(),"ISOLATION","需要独立的新工作区")
    spec=load(path.parent/"series.json")
    require(spec.get("guarded") and spec["prompt"]==GOAL and spec["model"]=="hy4-flash","SPEC","测试配置不符")
    for script,expected in spec["sources"].items():
        require(sha(Path(__file__).parent/script)==expected,"CHANGED","运行程序已改变")
    flags["scenario"]=spec["scenarios"][int(path.name)-1]
    service.SimulatedMachine=Bench
    Bench.start_runner=start
    trial.initialize=initialize
    trial.may_grant=approve
    trial.original_interact=functools.partial(trial.original_interact,intent_interpreter=interpret)
    config.mcp_text=mcp_text
    # Keep the goal unchanged. The simulator reports its contract via status.
    rc=trial.run(path)
    result=load(path/"result.json")
    base=path/"work/data"
    if (base/"operator.json").exists():
        s=load(base/"operator.json")
        result["operator_decision"]=s.get("closed") or s.get("held") or "unresolved"
    result["verified"]=False
    if (base/"verified-result.json").is_file():
        report=load(base/"verified-result.json")
        try:
            verify_unattended(lines(path/"trace.jsonl"))
        except ValueError as ex:
            result["unattended_issue"]=str(ex)
        else:
            result["verified"]=bool(result.get("stop")=="registered" and report["outcome"]==result["operator_decision"]
                                    and not s.get("held") and len(report["rounds"])==result["tasks"] and rc==0)
    save(path/"result.json",result)
    return rc if rc else int(not result["verified"])

if __name__=="__main__":sys.exit(main(Path(sys.argv[1])))
