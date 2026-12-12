"""Verify a live peer and create an isolated remote workbench. Never starts an experiment."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from cv_workbench.adapters.ssh import SSHControl,SSHFiles
from cv_workbench.errors import WorkbenchError
from cv_workbench.workspace import initialize
from cv_workbench.storage import load,save


def main():
    p=argparse.ArgumentParser(description='核对SSH控制与SFTP身份后创建独立远程工作区；不开始实验')
    p.add_argument('--connection',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--pi-config',type=Path,help='可选旧Pi配置；不影响CV接口独立初始化')
    args=p.parse_args();out=args.output.resolve()
    if out.exists():p.error('只接受全新目录，不覆盖已有任务或默认工作区')
    connection=load(args.connection)
    if connection.get('transport',{}).get('kind')!='ssh':
        raise WorkbenchError('SSH_CONFIG_INVALID','连接文件的transport.kind必须为ssh')
    pi=load(args.pi_config) if args.pi_config is not None else None
    print('正在验证SSH密钥认证、CV入口和SFTP目录身份，不启动GUI或实验。',flush=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        control=SSHControl(connection['transport'],Path(tmp))
        health=SSHFiles(control).call('application.status')
        if health['machine_id']!=connection['machine_id']:
            raise WorkbenchError('MACHINE_IDENTITY_MISMATCH','不是指定实验电脑')
        SSHFiles(control).bind()
    cfg=initialize(out);values=load(cfg)
    values['machine']={'kind':'rpc','machine_id':connection['machine_id'],'transport':connection['transport']}
    save(cfg,values)
    if pi is not None:save(out/'pi.json',pi)
    save(out/'physical-policy.json',load(ROOT/'cv_workbench/site-physical-policy.json'))
    site_inputs = ROOT/'cv_workbench/site-inputs'
    if site_inputs.is_dir(): shutil.copytree(site_inputs,out/'inputs/site')
    print(json.dumps({'ok':True,'workspace':str(cfg),'machine_id':health['machine_id'],
                      'store_id':health['store_id'],'gui_connected':health['connected'],
                      'ssh_and_sftp_identity_verified':True,'experiment_started':False},ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:main()
    except (WorkbenchError,OSError,KeyError,ValueError) as exc:
        print('配置未完成：'+str(exc));raise SystemExit(2)
