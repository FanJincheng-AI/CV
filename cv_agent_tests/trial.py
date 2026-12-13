"""One fresh process per CV trial. Use run.py to launch the predeclared series."""
import sys,os,time,threading,json,functools
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import dotenv_values
from policy import CV, RUNS, GOAL, sha, may_grant, read_access

sys.path.insert(0,str(CV))
import local_cv
from cv_workbench.workspace import initialize,Workspace
from cv_workbench.service import Workbench
from cv_workbench.pi import host
from cv_workbench.pi.events import EventOutbox
from cv_workbench.pi.presentation import result_summary
from cv_workbench.adapters.simulated import SimulatedMachine
from cv_workbench.pi.approval_policy import cv_request
from cv_workbench.storage import load

def run(folder):
    folder=folder.resolve()
    assert folder.is_relative_to(RUNS) and not folder.exists()
    folder.mkdir()
    test_input=GOAL
    spec=load(folder.parent/'series.json')
    values=dotenv_values(CV/'.env',encoding='utf-8-sig',interpolate=False)
    def val(k):return (os.environ.get(k) or values.get(k) or '').strip()
    service=urlsplit(val('CV_BASE_URL'))
    assert service.scheme=='https' and service.hostname and not service.username and not service.password
    assert val('CV_MODEL')==spec['model'] and val('CV_MODEL_API_KEY')
    assert spec['prompt']==test_input and spec['runner_sha256']==sha(Path(__file__)) and spec['policy_sha256']==sha(Path(__file__).with_name('policy.py'))
    def clean(t):return str(t).replace(val('CV_MODEL_API_KEY'),'[secret]').replace(service.hostname,'[gateway]')
    path=initialize(folder/'work')
    ws=Workspace.open(path)
    assert ws.machine['kind']=='simulated' and not ws.machine.get('transport') and ws.policy['require_campaign_authorization']
    work=Workbench(ws)
    assert isinstance(work.machine,SimulatedMachine)
    original=sha(path.parent/'inputs/synthetic-first-batch.json')
    assert original==spec['fixture_sha256']
    local_cv.LOCAL=path.parent
    sys.argv=['local_cv.py','chat']
    inbox=None
    (folder/'user-prompt.txt').write_text(test_input,encoding='utf8')
    stats=dict(test=folder.name,model=val('CV_MODEL'),tools=[],workspace=str(path.parent))
    tick=time.monotonic()
    def log(kind,**info):
        row=dict(sec=round(time.monotonic()-tick,3),event=kind,**info)
        with (folder/'trace.jsonl').open('a',encoding='utf8') as f:
            print(clean(json.dumps(row,ensure_ascii=False)),file=f)
        if kind in ('tool','operator','host_exit','end','tool_error','核对实际变更','错误'):
            print(folder.name,row['sec'],kind,info.get('name',''),info.get('ok',info.get('reason','')),flush=True)
    log('start',path=str(path))
    def snapshot():
        with work.store.transaction() as db:
            tasks=[json.loads(x["body"]) for x in db.execute("select body from tasks order by rowid")]
            pol={k:v for k,v in [(row[0].split(':',1)[1],json.loads(row[1])) for row in db.execute("select key,body from settings where key like 'campaign:%'")]}
        return tasks,pol
    def done(reason):
        if not stats.get('stop'):
            stats['stop']=reason
            log('host_exit',reason=reason)
            inbox.put('/quit')

    class Operator:
        failure=None
        def __init__(self,ins):self.ins=ins
        def __enter__(self):
            nonlocal inbox
            inbox=self.ins
            self.ins.put(test_input)
            self.timer=threading.Timer(420,done,args=('test_timeout',))
            self.timer.daemon=True
            self.timer.start()
            return self
        def __exit__(self,*args): self.timer.cancel()
        def write(self,text):
            with (folder/'terminal.txt').open('a',encoding='utf8') as f:f.write(clean(text))
    class Ask(original_question):
        def prompt(self):
            req=cv_request(self.event)
            ok,why=False,'unknown_question'
            if req and req[0]=='cv_campaign_authorize':
                a=req[1]
                ok,why=may_grant(work,a,original)
                log('requested_grant',scope=a)
            elif self.method=='item/commandExecution/requestApproval':
                ok,why=read_access(self.params,ws.config_path.parent)
                log('read_request',allowed=ok,reason=why,cmd=self.params.get('command'),cwd=self.params.get('cwd'))
            log('operator',request=req[0] if req else self.method,accepted=ok,reason=why)
            if self.method=='item/tool/requestUserInput':
                done('operator_information_needed')
            else:
                inbox.put('同意' if ok else '拒绝')
            return super().prompt()
    class View(original_view):
        def event(self,event):
            p=event.get('params',{}); meth=event.get('method')
            item=p.get('item',{})
            if meth=='item/started' and item.get('type')=='mcpToolCall':
                log('begin',name=item.get('tool'),args=item.get('arguments') or {})
            if meth=='item/completed' and item.get('type') in ('commandExecution','fileChange','webSearch','dynamicToolCall'):
                log('other_action',kindname=item.get('type'),status=item.get('status'),cmd=str(item.get('command',''))[:270])
            if meth=='thread/tokenUsage/updated':
                usage=(p.get('tokenUsage') or {}).get('total',{})
                if usage: stats['last_usage']=usage
            if meth=='item/completed' and item.get('type')=='mcpToolCall':
                ok,blurb=result_summary(item)
                tool=item.get('tool')
                stats['tools'].append([tool,ok])
                log('tool',name=tool,ok=ok,ms=item.get('durationMs'),summary=blurb[:300])
                if ok is not True:log('tool_error',message=blurb[:140])
            elif meth in ('turn/started','turn/completed'):
                status=p.get('turn',{}).get('status')
                log(meth,status=status)
                if meth=='turn/completed':
                    tasks,pol=snapshot()
                    delivered=EventOutbox(work.store).status()
                    if status=='failed':done('model_error')
                    elif any(p.get('finished') for p in pol.values()):done('registered')
                    elif not tasks:done('turn_ended_without_task')
                    elif (any(x.get('task_id')==tasks[-1]['task_id'] and x.get('handling_status')=='handled' for x in delivered) and tasks[-1]['state'] in ('completed','failed','cancelled','stopped')):
                        done('turn_ended_without_another_task')

            super().event(event)
        def notice(self,label,msg,*args,**kw):
            if label in ('自动推进','自动推进停滞','自动推进中断','交接尚未执行','错误','核对实际变更','会话待核对'):
                log(label,message=str(msg)[:150])
                if label not in ('自动推进','会话待核对','错误'):done(label)
            super().notice(label,msg,*args,**kw)
    class Client(original_client):
        def request(self,method,params=None,**kw):
            if method=='thread/start':params={**(params or {}),'sandbox':'read-only','approvalPolicy':'on-request'}
            return super().request(method,params,**kw)
    host.CodexClient=Client
    host.Question=Ask
    host.ConversationView=View
    host.interact=functools.partial(original_interact,terminal_factory=Operator)
    try:
        status=local_cv.main()
        stats.update(exit=status)
    finally:
        work.store.set_setting('supervisor_stop',True)
        # Simulator execution is independent of the dialogue. Give a just-submitted job time to finish.
        for _ in range(30):
            tasks,_=snapshot()
            active=[t for t in tasks if t["state"] not in ("completed","failed","stopped","cancelled")]
            if not active:break
            time.sleep(.2)
            for t in active:work.task_status(t["task_id"])
        try:work.machine.shutdown_runner()
        except Exception as e:log('shutdown',code=getattr(e,'code',type(e).__name__))
        _,policies=snapshot()
        stats['policies']=policies
        stats['delivery']=[d.get('handling_status') for d in EventOutbox(work.store).status()]
        stats['seconds']=round(time.monotonic()-tick,2)
        with work.store.transaction() as db:
            stats['grants']=db.execute("select count(*) from settings where key like 'authorization:%'").fetchone()[0]
            stats['tasks']=db.execute("select count(*) from tasks").fetchone()[0]
        log('end',tasks=stats['tasks'],grants=stats['grants'])
        (folder/'result.json').write_text(clean(json.dumps(stats,ensure_ascii=False,indent=2)),encoding='utf8')
    return status

original_interact=host.interact
original_view=host.ConversationView
original_question=host.Question
original_client=host.CodexClient

if __name__=='__main__':
    sys.exit(run(Path(sys.argv[1])))
