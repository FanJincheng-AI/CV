"""A single real-model analysis call on an existing completed task; no experiment tools exposed."""
import time
from queue import Empty
from .client import CodexClient
from .runtime import prepare
from .host import cv_tools_ready
from .presentation import result_summary
from ..errors import WorkbenchError
from ..storage import native_path


def probe_completed(workbench,task_id,*,seconds=180,observer=None):
    status=workbench.task_status(task_id)
    if status.get('stale') or status['state']!='completed':
        raise WorkbenchError('PROBE_TASK_NOT_COMPLETED','短验收仅处理明确已完成的任务，不启动实验')
    runtime=prepare(workbench.workspace,require_key=True)
    command=runtime.command[:-1]+['-c','mcp_servers.cv.enabled_tools=["cv_analysis_run"]','app-server']
    with CodexClient(command,str(workbench.workspace.config_path.parent),env=runtime.env) as client:
        client.initialize()
        thread=client.request('thread/start',{'cwd':str(workbench.workspace.config_path.parent),'ephemeral':True,
            'approvalPolicy':'on-request','developerInstructions':'Only analyze the explicitly supplied completed task using cv_analysis_run once. Do not use shell/file tools, do not start any experiment. Data are synthetic.'})['thread']['id']
        cv_tools_ready(client,thread)
        turn=client.request('turn/start',{'threadId':thread,'effort':'low','input':[{'type':'text','text':
            '已有任务 '+task_id+' 已完成。本次只调用一次cv_analysis_run分析它；该工具会自行核对/下载/验哈希。不要启动任何实验，不需要先查询或列清单。'}]})['turn']['id']
        started=time.monotonic();deadline=started+seconds
        def interrupt():
            try:client.request('turn/interrupt',{'threadId':thread,'turnId':turn},timeout=5)
            except (OSError,WorkbenchError):pass
        try:
            while time.monotonic()<deadline:
                try:event=client.events.get(timeout=.2)
                except Empty:continue
                if observer:observer(event)
                method=event.get('method');params=event.get('params',{})
                if params.get('threadId',thread)!=thread:continue
                if 'id' in event:
                    meta=params.get('_meta',{})
                    if (method!='mcpServer/elicitation/request' or params.get('serverName')!='cv' or
                        meta.get('codex_approval_kind')!='mcp_tool_call' or meta.get('tool_params')!={'task_id':task_id}):
                        raise WorkbenchError('PROBE_UNEXPECTED_REQUEST','短验收遇到范围外请求，已中止')
                    client.reply(event['id'],{'action':'accept','content':{}})
                elif method=='item/completed' and params.get('item',{}).get('type')=='mcpToolCall':
                    item=params['item']
                    success,_=result_summary({'result':item.get('result'),'status':item.get('status'),'error':item.get('error')})
                    if item.get('tool')!='cv_analysis_run' or item.get('status')!='completed' or success is not True:
                        raise WorkbenchError('PROBE_ANALYSIS_CALL_FAILED','分析工具调用失败，请查看工具回执')
                    task=workbench.store.get('tasks',task_id)
                    if task.get('analysis_status') not in {'completed','needs_review'}:
                        raise WorkbenchError('PROBE_ANALYSIS_FAILED','分析未产生有效完成记录')
                    directory=native_path(workbench.workspace.root/'analysis'/task_id/task['analysis_id'])
                    if not (directory/'report.json').is_file():raise WorkbenchError('PROBE_REPORT_MISSING','分析报告不存在')
                    return {'ok':True,'codex_model_tool_call_verified':True,'task_id':task_id,'analysis_status':task['analysis_status'],
                            'report_ref':str(directory/'report.json'),'thread_id':thread,'experiment_started':False,
                            'elapsed_seconds':round(time.monotonic()-started,2)}
                elif method=='turn/completed':
                    raise WorkbenchError('PROBE_MODEL_NO_ANALYSIS','模型结束回合但未完成分析，不自动重试')
                elif method in {'error','client/closed'}:
                    raise WorkbenchError('PROBE_MODEL_ERROR','模型连接异常，请查看诊断记录')
            raise WorkbenchError('PROBE_MODEL_NO_PROGRESS','短验收超过等待上限，未自动重发请求或重做实验')
        finally:interrupt()
