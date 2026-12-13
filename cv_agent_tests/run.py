"""Default to a network-free operator suite. Live provider use requires --model."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import dotenv_values
from policy import BASE, CV, GOAL, LIMIT, RUNS, sha

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",action="store_true",help="Use the configured HTTPS model with simulated equipment")
    parser.add_argument("--count",type=int)
    parser.add_argument("--workers",type=int,choices=[1,2,3,4],default=1)
    parser.add_argument("--scenario",choices=["matrix","constant","hit_first","hit_second","distinct"],default="constant")
    args=parser.parse_args()
    if args.count is not None and not 1<=args.count<=40:
        parser.error("count must be 1 to 40")
    if not args.model:
        sys.path.insert(0,str(BASE/"guarded"))
        from offline import run
        return run(args.count or 20)
    values = dotenv_values(CV / ".env", encoding="utf-8-sig", interpolate=False)
    def get(name):
        return (os.environ.get(name) or values.get(name) or "").strip()
    address = urlsplit(get("CV_BASE_URL"))
    if not (address.scheme=="https" and address.hostname and get("CV_MODEL_API_KEY") and get("CV_MODEL")=="hy4-flash"):
        raise SystemExit("Check CV provider configuration")
    temp = (CV / (get("CV_TEMP_DIR") or "tmp/local")).resolve()
    temp.mkdir(exist_ok=True, parents=True)
    child_env = dict(os.environ, TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp),
                     OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                     PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    runner = BASE / "guarded/pilot.py"
    count=args.count or 1
    scenarios=[("constant","hit_second","distinct")[i%3] if args.scenario=="matrix" else args.scenario for i in range(count)]
    spec = dict(planned=count, parallelism=min(count,args.workers), scenarios=scenarios, limit=LIMIT, target_mV=100, prompt=GOAL, model=get("CV_MODEL"),
                readiness="live-per-action", launcher_sha256=sha(Path(__file__)),
                operator_mode="initial-grant-only", local_cv_sha256=sha(CV/"local_cv.py"),
                guarded=True, scenario=args.scenario, sources={p.name:sha(p) for p in runner.parent.iterdir() if p.suffix in (".py",".ps1")},
                registration="operator-verified outcome on the last task; duplicates require early termination",
                policy_sha256=sha(BASE/"policy.py"), runner_sha256=sha(BASE/"trial.py"),
                fixture_sha256=sha(CV/"cv_closed_loop/fixtures/synthetic-linear/input/batch.json"))
    batch = RUNS/datetime.now().strftime("%Y%m%d-%H%M%S")
    batch.mkdir(exist_ok=False,parents=True)
    (batch/"series.json").write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding="utf8")
    print("Series",batch,flush=True)

    def one(n):
        path = batch / f"{n:02}"
        start = time.monotonic()
        print("Start",path.name,flush=True)
        result = subprocess.run([sys.executable,"-B",str(runner),str(path)],cwd=CV,env=child_env,
                                capture_output=True,encoding="utf8",errors="replace")
        output = (result.stdout+"\n"+result.stderr).replace(get("CV_MODEL_API_KEY"),"[secret]").replace(address.hostname,"[gateway]")
        (batch/(path.name+".log")).write_text(output,encoding="utf8")
        info = path/"result.json"
        r = json.loads(info.read_text(encoding="utf8")) if info.is_file() else {}
        print("End",path.name,result.returncode,r.get("stop","missing result"),r.get("tasks"),round(time.monotonic()-start,2),flush=True)
        return bool(info.exists() and r.get("verified") and result.returncode==0)

    with ThreadPoolExecutor(max_workers=spec["parallelism"]) as pool:
        results = list(pool.map(one,range(1,spec["planned"]+1)))
    print("Verified sessions",sum(results),"/",len(results),flush=True)
    return int(not all(results))

if __name__ == "__main__":
    sys.exit(main())
