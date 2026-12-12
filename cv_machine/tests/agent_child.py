import sys,os,time,importlib.util
from pathlib import Path
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R));sys.dont_write_bytecode=True
import cv_workbench.cli as cli
workspace,record,release=sys.argv[1:]
def stub(args):
 with open(record,'a',encoding='utf-8') as f:f.write(str(os.getpid())+'\n')
 end=time.monotonic()+15
 while not Path(release).exists() and time.monotonic()<end:time.sleep(.04)
 return 0
cli.main=stub
spec=importlib.util.spec_from_file_location('actual_daily_pi',R/'cv_workbench/Experience-Pi.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);sys.argv=['Experience-Pi.py','--workspace',workspace]
raise SystemExit(mod.main())
