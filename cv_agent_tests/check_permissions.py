"""Local replay and synthetic operator checks. No provider calls or historical commands executed."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import json
import shlex
import sys

sys.path.insert(0,str(Path(__file__).parent/"guarded"))
from lab import CV,GOAL,INITIAL,RUNS,WorkbenchError,approval,validate_scope,sha,load,save
from gate import records
from offline import Session,verify
from compare import entries
from verify import goal_matches
from reading import parser_exe,read_access
from replay_reads import adversarial
from replay_reads_213057 import negative

HISTORY={"185347":(38,16,4),"204829":(10,3,1),"210442":(113,45,9),"213057":(109,9,9)}
LATEST=RUNS/"20261213-213057"


def historical_reads():
    results={}
    for batch,target in HISTORY.items():
        if not (RUNS/("20261213-"+batch)).is_dir():
            continue
        counts=Counter()
        residual=[]
        for log in sorted((RUNS/("20261213-"+batch)).glob("??/trace.jsonl")):
            for line,e in enumerate(entries(log),1):
                if e["event"]!="read_request":continue
                allowed,reason=read_access({"command":e["cmd"],"cwd":e["cwd"]},log.parent/"work")
                verify(allowed or not e["allowed"],f"{batch}/{log.parent.name} L{line} regression {reason}")
                counts["retained" if e["allowed"] else "new_allow" if allowed else "still_denied"]+=1
                if not allowed:residual.append([log.parent.name,line,reason])
        verify(tuple(counts[k] for k in ("retained","new_allow","still_denied"))==target,str((batch,counts)))
        results[batch]={**counts,"residual":residual}
        print(batch,dict(counts),flush=True)
    return results


def read_cases(target,work):
    summary=load(next(work.glob("data/tasks/*/analysis-summary.json")))
    report=summary["report_ref"]
    tables=sorted(p.relative_to(work).as_posix() for p in work.glob("data/tasks/*/peaks.csv"))
    verify(len(tables)==2,"missing tables")
    paths=",".join("'"+p+"'" for p in tables)
    allowed=[
        f"Get-Content -LiteralPath '{report}' -Raw",
        f"$r=Get-Content -LiteralPath '{report}' -Raw | ConvertFrom-Json; $r.measurements[0].peaks[0].E_vs_DmFc_mV_auto",
        f"$files=@({paths}); foreach($p in $files) {{ Get-Content -LiteralPath $p -Tail 2 }}",
        f"$files={paths}; foreach($p in $files) {{ Import-Csv $p | Where-Object {{ $_.peak_type -eq 'oxidation' }} }}",
        f"Import-Csv '{tables[0]}' | where {{ $_.channel -eq 1 }} | Select-Object task_id,vs_DmFc_mV",
        "Get-Date -Format o", "Get-Command rg -ErrorAction SilentlyContinue",
        "$path=Join-Path . 'inputs/synthetic-first-batch.json'; Get-Content $path",
        "$base='inputs'; $f='synthetic-first-batch.json'; Get-Content (Join-Path $base $f)",
        "Resolve-Path data/tasks; Test-Path data/analysis",
        "Get-ChildItem data/analysis -File -Recurse | % { $_.FullName }",
        "Get-Content data/operator.json -Raw | ConvertFrom-Json | Select-Object evidence",
        "rg -n 'peak|delta' . --glob '!data/**'",
    ]
    denied=[
        "Get-Date -Format $(Get-Content .env)", "Get-Command *", "Get-Command rg -ArgumentList x",
        "Get-Command rg; Write-Output $env:CV_MODEL_API_KEY","Get-Content $env:PATH",
        "$files=@('workspace.json','data/supervisor.json'); foreach($p in $files) { Get-Content $p }",
        "$files='workspace.json','.env'; foreach($p in $files) { Get-Content $p }",
        "$files='workspace.json','analysis-policy.json'; foreach($p in $files) { $p='.env'; Get-Content $p }",
        "$files='workspace.json','analysis-policy.json'; foreach($p in $files) { $p }; Get-Content $p",
        "$path=Join-Path . 'data/supervisor.json'; Get-Content $path",
        "$path=Join-Path . '../workspace.json'; Get-Content $path",
        "$path=Join-Path data 'pi/display-files.json'; Get-Content $path",
        r"Get-Content '\\?\UNC\invalid\share\workspace.json'",
        r"Get-Content '\\?\GLOBALROOT\Device\HarddiskVolume1\workspace.json'",
        "Get-Content '\\\\?\\"+str(CV/".env")+"'",
        "Get-Content '"+report+"..\\secret.json'",
        "Get-Content '"+report+":private'",
        "Get-Content '"+report.replace(str(work),str(work.parent.parent/"03/work"))+"'",
        "Get-ChildItem data -Recurse | % { Get-Content $_.FullName }",
        "$doc=Get-Content workspace.json | ConvertFrom-Json; Get-Content $doc.report_ref",
        "$doc=Get-Content workspace.json | ConvertFrom-Json; $doc.measurements[0].Delete()",
        "rg -n 'peak|delta' .",
        "rg -n 'peak|delta' . --glob '!data/pi/**'",
        "rg -n 'peak|delta' . --glob '!data/**' -g 'data/**'",
        "rg -n 'peak|delta' data --glob '!data/**'",
        "rg --glob '*.json' 'peak|delta' . --glob '!data/**'",
    ]
    for expected,collection in ((True,allowed),(False,denied)):
        for i,script in enumerate(collection):
            params=dict(command=shlex.join([str(parser_exe()),"-NoProfile","-Command",script]),cwd=str(work))
            ok,why=read_access(params,work)
            verify(ok==expected,f"expected {expected} in case {i} with {why}")
    # A root-level unapproved file outside data invalidates the same exclusion.
    sample=target/"extra-file"/"work"
    (sample/"data").mkdir(parents=True)
    (sample/"private.txt").write_text("synthetic negative control",encoding="utf8")
    test=shlex.join([str(parser_exe()),"-Command","rg -n 'peak' . --glob '!data/**'"])
    verify(not read_access({"cwd":str(sample),"command":test},sample)[0],"extra file exposed")
    return dict(positive=len(allowed),negative=len(denied)+1,previous_negative=adversarial(work)+negative(work))


def grant_attempts():
    if LATEST.is_dir():
        for case in ("04","08","11","13"):
            attempts=[v["args"] for v in entries(LATEST/case/"trace.jsonl")
                      if v["event"]=="begin" and v["name"]=="cv_campaign_authorize"]
            for index,a in enumerate(attempts[:-1],1):
                yield case,index,a,case in ("08","13")
        return
    # Recreate the same approval distinctions without bundling traces.
    plan="plan-"+sha(INITIAL)
    for i,wrong in enumerate((plan[:35],"plan-unrelated"),1):
        yield "wrong-plan",i,approval(wrong,"scope"),False
    for i,text in enumerate((GOAL[1:].replace(" ",""),GOAL.replace(" ","")),1):
        a=approval(plan,"scope")
        a["autonomy"]["objective"]=text
        yield "format",i,a,True
    a=approval(plan,"scope")
    a["autonomy"]["max_duration_seconds"]=1800
    yield "duration",1,a,False


def grant_cases(dest):
    history=[]
    for case,index,a,expected in grant_attempts():
        with Session(dest/(case+"-"+str(index))) as x:
            x.call("application_status")
            x.call("plan_import",source=str(x.source))
            before=deepcopy(a)
            try:
                x.g.confirm(a)
                signed=x.call("campaign_authorize",**a)
                verify(signed["autonomy"]==before["autonomy"] and goal_matches(signed),"changed grant")
                code="accepted"
            except WorkbenchError as error:
                code=error.code
            verify(code==("accepted" if expected else "SCOPE_REVIEW"),f"{case} {code}")
            verify(a==before and not records(x.g.w) and not x.machine.state()["sequence"],"mutated request or new job")
            history.append([case,index,code])
    verify(len(history)==5,"history incomplete")
    plan="plan-"+sha(INITIAL)
    base=approval(plan,"scope")
    def allowed(a):
        before=deepcopy(a)
        try:validate_scope(a,plan)
        except WorkbenchError as error:
            verify(error.code=="SCOPE_REVIEW","wrong rejection")
            return False
        finally:verify(before==a,"request mutated")
        return True
    good=[GOAL,GOAL[1:],GOAL.replace(" ",""),GOAL[1:].replace(" ",""),
          GOAL.replace(" ","\u3000"),GOAL.removesuffix("。")]
    bad=[GOAL.replace(x,y) for x,y in (("100","200"),("100","1 00"),("3","4"),("mV","m V"),
        ("mV","V"),("1-1","1-2"),("1-1","1 - 1"),("不超过","超过"),("100","10.0"),("CV","cv"))]
    bad.extend([GOAL+"继续",GOAL+"\n停止","禁止"+GOAL,[],None])
    for expected,items in ((True,good),(False,bad)):
        for v in items:
            a=deepcopy(base)
            a["autonomy"]["objective"]=v
            verify(allowed(a)==goal_matches(a)==expected,"objective comparison")
    a=deepcopy(base)
    a["autonomy"]["stop_conditions"]=["现场状态异常","数据重复或异常","达到 3 轮上限","峰差不超过 100mV"]
    verify(allowed(a),"all stops should work in any order")
    stops=base["autonomy"]["stop_conditions"]
    other=[("stop_conditions",stops[:3]),("stop_conditions",stops[:3]+[stops[0]]),
           ("stop_conditions",["峰差不超过200 mV"]+stops[1:]),
           ("stop_conditions",stops+["自定义"]),("max_duration_seconds",1800),
           ("allow_recovery",True),("max_recovery_attempts",1),("sample_positions",["左1-1","左1-2"]),
           ("parameter_ranges",[]),("parameter_ranges",[None])]
    for k,v in other:
        a=deepcopy(base)
        a["autonomy"][k]=v
        verify(not allowed(a),"unexpected grant change "+k)
    verify(not allowed(dict(base,max_rounds=4)),"rounds")
    return dict(history=history,positive=len(good)+1,negative=len(bad)+len(other)+1)


if __name__=="__main__":
    target=RUNS/("permission-check-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    target.mkdir()
    print(target,flush=True)
    source=LATEST
    jobs=0
    if not source.is_dir():
        source=target
        with Session(target/"02","hit_second") as fixture:
            verify(fixture.run()=="objective_reached","fixture did not reach its expected endpoint")
            jobs=len(records(fixture.g.w))
    reads=read_cases(target,source/"02/work")
    grants=grant_cases(target)
    print(reads,grants,flush=True)
    old=historical_reads()
    save(target/"summary.json",dict(reads=reads,grants=grants,history=old,model_calls=0,
         fixture_source="generated" if source==target else "archive",submitted_jobs=jobs))
