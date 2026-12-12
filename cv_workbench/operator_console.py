"""Trusted human grant entrypoint, outside the model-visible MCP tool catalog."""
import json
from pathlib import Path
from jsonschema import Draft202012Validator
from .errors import WorkbenchError
from .service import Workbench
from .storage import load
from .tools import TOOLS


def confirm_grant(workspace, scope_path, *, ask=input, write=print):
    scope = load(Path(scope_path))
    errors = list(Draft202012Validator(TOOLS['cv_campaign_authorize']['inputSchema']).iter_errors(scope))
    if errors:
        raise WorkbenchError('INVALID_AUTHORIZATION', errors[0].message)
    workbench = Workbench(workspace, actor='operator')
    plan = workbench.inspect_plan(scope['initial_plan_id'])
    write('请核对下列任务授权。确认只记录允许范围，不开始或恢复实验。')
    write(json.dumps({'plan': plan, 'scope': scope}, ensure_ascii=False, indent=2))
    if ask('输入“确认”授予该范围，其他输入取消：').strip() != '确认':
        return {'ok': True, 'granted': False, 'experiment_started': False}
    grant = workbench.authorize_campaign(**scope)
    return {'ok': True, 'granted': True, 'authorization': grant, 'experiment_started': False}
