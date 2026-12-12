"""Canonical D delivery entry. Info/help do not construct a transport."""
from pathlib import Path
import json,runpy,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

def main(args=None):
 args=list(sys.argv[1:] if args is None else args)
 if not args:
  print('CV 工作台：1 启动Agent；2 查看本机版本；3 部署CV；4 本机部署测试；0 退出')
  choice=input('选择：').strip()
  if choice=='0':return 0
  args=[{'1':'agent','2':'--info','3':'deploy','4':'test-ui'}.get(choice,'--help')]
 action,*rest=args
 if action=='--info':
  from cv_machine.deploy import DEFAULT_PACKAGE,package_info
  info=package_info(DEFAULT_PACKAGE);info.update(canonical_entry=str(ROOT/'启动工作台.cmd'),remote_contacted=False)
  print(json.dumps(info,ensure_ascii=False,indent=2));return 0
 if action in {'--help','-h'}:
  print('启动工作台.cmd [agent [--workspace 路径] | deploy [部署参数] | test-ui | --info]');return 0
 if action=='agent':
  sys.argv=[str(ROOT/'cv_workbench/Experience-Pi.py'),*rest];runpy.run_path(sys.argv[0],run_name='__main__');return 0
 if action=='deploy':
  from cv_machine.deploy import main as deploy
  sys.argv=[str(ROOT/'cv_machine/deploy.py'),*rest];deploy();return 0
 if action=='test-ui':
  sys.argv=[str(ROOT/'verification/test_frontend.py'),*rest]
  if not rest:sys.argv.append('--open-browser')
  runpy.run_path(sys.argv[0],run_name='__main__');return 0
 raise SystemExit('未知入口；使用 --help 查看选项。')

if __name__=='__main__':raise SystemExit(main())
