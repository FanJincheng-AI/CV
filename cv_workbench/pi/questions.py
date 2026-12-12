"""Translate operator answers to the pending protocol request, never a new turn."""
import re

from .presentation import LABELS
from ..errors import WorkbenchError


YES = {'同意', '批准', '可以', '确认', '好的', '是的', '允许', '同意本次操作', '同意执行', '确认执行', '同意，继续执行', '同意，继续执行刚才的请求', 'yes', 'approve'}
NO = {'不同意', '拒绝', '取消', '不要执行', '不允许', '不可以', '否', 'no', 'deny'}


def normalized(text):
    return text.strip().rstrip('。.!！').lower()


class Question:
    def __init__(self, event, workbench=None):
        self.event = event
        self.values = {}
        self.params = event.get('params', {})
        self.method = event['method']
        self.questions = self.params.get('questions', [])
        self.schema = self.params.get('requestedSchema') or {}
        self.workbench = workbench

    def prompt(self):
        if self.method == 'item/tool/requestUserInput' and self.questions:
            q = next((q for q in self.questions if q['id'] not in self.values), self.questions[-1])
            options = '；'.join(o['label'] for o in q.get('options', []))
            return q['question'] + (' 可选：' + options if options else ' 请直接用文字回答。')
        if self.method == 'mcpServer/elicitation/request' and self.schema.get('properties'):
            for name, spec in self.schema['properties'].items():
                if name not in self.values:
                    return (spec.get('title') or spec.get('description') or name) + (' 可选：' + '、'.join(map(str, spec['enum'])) if 'enum' in spec else ' 请直接回答。')
        if self.method in {'item/commandExecution/requestApproval', 'item/fileChange/requestApproval', 'mcpServer/elicitation/request'}:
            meta = self.params.get('_meta') or {}
            tool = meta.get('tool_name', '')
            if not tool:
                match = re.search(r'tool [\"\'](cv_\w+)', self.params.get('message', ''))
                tool = match.group(1) if match else ''
            label = LABELS.get(tool) or self.params.get('reason') or self.params.get('message') or {'item/commandExecution/requestApproval': '执行本机命令', 'item/fileChange/requestApproval': '修改本机文件'}.get(self.method, '执行这项操作')
            args = meta.get('tool_params') or {}
            if tool == 'cv_campaign_authorize':
                if args.get('autonomy'):
                    scope=args['autonomy'];budget=('最多'+str(args['max_rounds'])+'轮') if args.get('max_rounds') is not None else '按时间预算运行'
                    if scope.get('max_duration_seconds'):budget+='，最多'+str(scope['max_duration_seconds'])+'秒'
                    ranges='；'.join('/'.join(row['path'])+' ∈ ['+str(row['minimum'])+', '+str(row['maximum'])+']' for row in scope.get('parameter_ranges',[])) or '遵循已有物理限制与目标，自主选择参数'
                    resources='样品：'+('、'.join(scope['sample_positions']) if scope.get('sample_positions') else '首轮原方案位置')+'；试剂：'+('、'.join(scope['reagent_positions']) if 'reagent_positions' in scope else '首轮原方案试剂')+'；液路：'+('、'.join(map(str,scope['liquid_ports'])) if 'liquid_ports' in scope else '首轮原方案液路')
                    recovery='可恢复故障每任务最多'+str(scope.get('max_recovery_attempts',3))+'次自主重试' if scope.get('allow_recovery',True) else '故障恢复交由人员决定'
                    return ('请确认整次自主任务：'+scope['objective']+'。'+budget+'；停止条件：'+'；'.join(scope['stop_conditions'])+'。'+resources+'。参数：'+ranges+'。'+recovery+'。范围内由Agent自行设计后续批次、选参、运行和分析，不逐项询问；你可随时暂停、接管或停止。可以同意、拒绝或修改范围。')
                changes=args.get('allowed_changes') or []
                policy='允许后续完整重设计（仍受现场限制）' if args.get('full_redesign') else ('；'.join('/'.join(row['path'])+' → '+str(row['value']) for row in changes) or '方案保持不变')
                plan_label=str(args.get('initial_plan_id',''))[:22]
                if self.workbench:
                    try:
                        plan=self.workbench.store.get('plans',args['initial_plan_id'])
                        plan_label=str(plan.get('original_name') or plan_label)+'（'+str(len(plan['batch']['空瓶字典']))+'个样品）'
                    except WorkbenchError:
                        return '首轮方案尚未导入，不能授予实验权限。请让Agent先导入并展示方案。'
                return ('请确认本次整体授权：实验编号 '+str(args.get('campaign'))+'，最多 '+str(args.get('max_rounds'))+' 轮（含首轮）；首轮方案：'+plan_label+'；后续范围：'+policy+'。范围内的结果回收、分析及轮次自动执行，不再逐项询问。可以确认、拒绝，或修改范围。')
            if tool == 'cv_experiment_start':
                label += '（将提交实验任务）'
            # Scope must be visible before consent, including commands/file changes.
            detail = self.params.get('command') or self.params.get('grantRoot')
            if detail: label += '：' + str(detail)
            if args.get('source'): label += '：' + str(args['source'])
            if args.get('task_id'): label += '，任务 ' + str(args['task_id'])
            return '是否允许' + label + '？可以同意、拒绝，也可以先追问或修改要求；确认只针对当前这一项。'
        return '当前请求暂不能转成普通问答；请取消本轮并说明需要执行的操作。'

    def answer(self, text):
        """Return (ready, protocol_response); ambiguous input remains pending."""
        word = normalized(text)
        if self.method in {'item/commandExecution/requestApproval', 'item/fileChange/requestApproval'}:
            if word in YES | NO: return True, {'decision': 'accept' if word in YES else 'decline'}
        elif self.method == 'item/tool/requestUserInput' and self.questions:
            q = next(q for q in self.questions if q['id'] not in self.values)
            options = q.get('options', [])
            chosen = next((o['label'] for o in options if normalized(o['label']) == word), None)
            if options and chosen is None: return False, None
            self.values[q['id']] = {'answers': [chosen or text.strip()]}
            if len(self.values) == len(self.questions): return True, {'answers': self.values.copy()}
        elif self.method == 'mcpServer/elicitation/request':
            properties = self.schema.get('properties', {})
            if word in {'拒绝', '取消'} or (not properties and word in NO): return True, {'action': 'decline', 'content': {}}
            if not properties and word in YES: return True, {'action': 'accept', 'content': {}}
            if properties:
                name = next(n for n in properties if n not in self.values)
                spec = properties[name]
                value = text.strip()
                if 'enum' in spec:
                    matches = [v for v in spec['enum'] if normalized(str(v)) == word]
                    if len(matches) != 1: return False, None
                    value = matches[0]
                elif spec.get('type') == 'boolean':
                    if word not in YES | NO: return False, None
                    value = word in YES
                elif spec.get('type') in {'integer', 'number'}:
                    try: value = int(value) if spec['type'] == 'integer' else float(value)
                    except ValueError: return False, None
                    import math
                    if not math.isfinite(value) or value < spec.get('minimum', -math.inf) or value > spec.get('maximum', math.inf): return False, None
                elif spec.get('type', 'string') != 'string': return False, None
                if isinstance(value, str) and not spec.get('minLength', 0) <= len(value) <= spec.get('maxLength', float('inf')): return False, None
                self.values[name] = value
                if len(self.values) == len(properties):
                    from jsonschema import validate, ValidationError, SchemaError
                    try: validate(self.values, self.schema)
                    except (ValidationError, SchemaError):
                        self.values.pop(name)
                        return False, None
                    return True, {'action': 'accept', 'content': self.values.copy()}
        return False, None

    def cancel(self):
        if self.method in {'item/commandExecution/requestApproval', 'item/fileChange/requestApproval'}:
            return {'decision': 'decline'}
        if self.method == 'item/tool/requestUserInput': return {'answers': {}}
        return {'action': 'decline', 'content': {}}
