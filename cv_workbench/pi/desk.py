"""Read-only, workspace-scoped shortcuts for the Pi conversation."""
import json
import re
from dataclasses import dataclass

from ..errors import WorkbenchError
from ..storage import digest, load, native_path
from .presentation import STATES, export_notice


@dataclass(frozen=True)
class ApprovalClick:
    request: dict
    accepted: bool

    def answer(self, pending):
        from .approval_policy import cv_request
        if pending is not self.request:
            return None
        parsed = cv_request(pending)
        if parsed and parsed[0] == 'cv_campaign_authorize':
            return '同意' if self.accepted else '拒绝'
        return None


HELP = """F2 选择计划 · 列出允许目录中的 JSON。输入“选计划 1”生成可编辑草稿，按 Enter 才会发送。
F3 最近结果 · 查看最近五个任务、分析状态和完整路径。可输入“查看结果 任务号”定位旧任务。
F4 文件位置 · 展开本次会话的文件编号。F5 监管状态 · 查看独立监管进程。
可直接说“请只补传并分析任务 <任务号>，不要启动新一轮”。
中断回答和退出聊天都不会停止仪器。需要停止当前任务时请明确输入“停止当前实验”并核对回执。"""


def plans(workspace):
    choices = []
    for root in workspace.allowed_inputs:
        for path in sorted(root.glob('*.json')):
            try:
                workspace.input_file(str(path))
            except (WorkbenchError, OSError):
                continue
            choices.append(path)
    return choices


def results(workbench, task_id=None):
    with workbench.store.transaction() as db:
        if task_id:
            rows = db.execute('SELECT body FROM tasks WHERE id=?', (task_id,)).fetchall()
        else:
            rows = db.execute('SELECT body FROM tasks ORDER BY rowid DESC LIMIT 5').fetchall()
    blocks = []
    for raw, in rows:
        task = json.loads(raw)
        tid = task['task_id']
        if not re.fullmatch('[0-9a-f]{32}', tid):
            continue
        from ..task_paths import task_dir
        folder = task_dir(workbench.workspace.root,task)
        status = task.get('analysis_status', 'not_requested')
        analysis = {'completed':'已完成','not_requested':'未请求','failed':'失败',
                    'needs_review':'待复核','running':'进行中','invalidated':'已失效'}.get(status,status)
        lines = [f"{task['campaign']} · 第 {task['round']} 轮 · {tid}",
                 f"本地记录 · {STATES.get(task['state'], task['state'])}   分析 {analysis}"]
        if task.get('state') == 'failed' and task.get('remote', {}).get('reason'):
            lines.append(export_notice(task['remote']['reason'], tid))
        if task.get('invalidated_by_intervention'):
            lines.append('现场已变更，原结果仅供审计。')
        elif status in {'completed', 'needs_review'}:
            try:
                identity = task.get('analysis_id', '')
                if not re.fullmatch('[0-9a-f]{64}', identity):
                    raise ValueError
                worker = native_path(workbench.workspace.root / 'analysis' / tid / identity)
                summary = load(worker / 'summary.json')
                if (digest(summary) != task.get('worker_summary_sha256')
                        or summary.get('task_id') != tid or summary.get('analysis_id') != identity
                        or summary.get('report_sha256') != digest(load(worker / 'report.json'))
                        or not all(native_path(folder / f).is_file()
                                   for f in ('result-index.html', 'peaks.csv', 'analysis-summary.json'))):
                    raise ValueError
                if status == 'needs_review':
                    lines.append('数据待复核，请查看结果页提示。')
                if summary.get('evidence') in {'synthetic','contract_fixture','desktop_demo'}:
                    lines.append('模拟执行 · 真实硬件未经验证')
                lines.extend([f"结果页  {folder / 'result-index.html'}", f"峰表    {folder / 'peaks.csv'}",
                              f"下载    {folder / 'download'}"])
                for row in summary.get('measurements', [])[:3]:
                    for peak in row.get('peaks', []):
                        kind = {'oxidation':'氧化峰','reduction':'还原峰'}.get(peak['peak_type'], peak['peak_type'])
                        potential, current = peak.get('E_vs_DmFc_mV_auto'), peak.get('I_auto_mA')
                        if isinstance(potential,(int,float)) and isinstance(current,(int,float)):
                            lines.append(f"{row['position']} · {kind}   {potential:.4f} mV vs DmFc   {current:+.7g} mA")
            except (OSError, ValueError, TypeError, AttributeError, WorkbenchError):
                lines.append('原报告缺失或校验异常，请对原任务重新分析。')
        elif status=='failed':
            lines.append((task.get('analysis_error') or {}).get('message') or '本机分析失败，请查看分析报告。')
            lines.append('原实验保持完成状态，仅对原任务补传或重试分析。')
        elif task.get('state') == 'completed':
            lines.append('可请求补传并分析原任务，无需重新启动实验。')
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks) or '本工作区没有匹配的任务。'


class Desk:
    def __init__(self, workbench, terminal, view):
        self.workbench, self.terminal, self.view = workbench, terminal, view
        self.choices = []

    def handle(self, line):
        text = line.strip()
        if text in ('/help', '操作帮助'):
            message = HELP
        elif text in ('/plans', '选择计划'):
            self.choices = plans(self.workbench.workspace)
            message = '\n'.join(f"{i}  {p}" for i,p in enumerate(self.choices,1))
            message = (message + '\n输入“选计划 1”填入草稿，尚未启动实验。' if message else
                       '请把实验 JSON 放入允许目录\n' + '\n'.join(map(str,self.workbench.workspace.allowed_inputs)))
        elif match := re.fullmatch(r'选计划\s*(\d{1,5})', text):
            index = int(match[1]) - 1
            if not 0 <= index < len(self.choices):
                message = '请先按 F2 并选择列表中的序号。'
            else:
                path = self.choices[index]
                self.workbench.workspace.input_file(str(path))
                draft = f'“{path}”'
                if getattr(self.terminal, 'interactive', False):
                    self.terminal.draft(draft)
                    message = '已插入方案路径，请直接说明你想做什么。'
                else:
                    message = draft
        elif text in ('/results', '最近结果'):
            message = results(self.workbench)
        elif match := re.fullmatch(r'查看结果\s*([0-9a-f]{32})', text):
            message = results(self.workbench, match[1])
        elif text in ('/files', '文件位置'):
            message = '\n'.join(f'{k}  {v}' for k,v in self.view.references.items()) or '暂无文件引用。'
        else:
            return False
        self.view.notice('本地工作区', message, full_paths=True)
        return True
