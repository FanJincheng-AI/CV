"""Human-readable entry point for a task's verified data and numerical analysis."""
import csv
from html import escape
from hashlib import sha256
import io
import os
from pathlib import Path
from urllib.parse import quote

from .storage import atomic_bytes, confined, load, save


def publish(workspace, task, summary):
    if task.get('invalidated_by_intervention'):
        from .errors import WorkbenchError
        raise WorkbenchError('RESULT_CONTEXT_INVALIDATED','分析期间现场变更，旧数值不发布为当前有效结果')
    from .task_paths import task_dir
    directory = task_dir(workspace.root,task)
    index = directory / 'result-index.html'
    summary = {**summary,'context_revision':task.get('context_revision'),'sample_context':task.get('sample_context',{}),
               'sample_identity_source':'operator_report' if task.get('context_revision') else 'original_plan',
               'result_directory': str(directory), 'result_index_ref': str(index),
               'peaks_csv_ref': str(directory / 'peaks.csv')}
    table = io.StringIO(newline='')
    writer = csv.writer(table)
    writer.writerow(['task_id','position','channel','reference_mV','peak_type','raw_mV','vs_DmFc_mV','current_mA','sample_id','context_revision'])
    for row in summary.get('measurements', []):
        for peak in row.get('peaks', []):
            writer.writerow([task['task_id'],row['position'],row['channel'],row.get('E_ref_used_mV'),
                             *[peak.get(k) for k in ('peak_type','E_raw_mV_auto','E_vs_DmFc_mV_auto','I_auto_mA')],
                             task.get('sample_context',{}).get(row['position'],''),task.get('context_revision','')])
    atomic_bytes(directory / 'peaks.csv', table.getvalue().encode('utf-8-sig'))
    links = [('analysis-summary.json', '分析摘要'), ('peaks.csv', '峰结果表（CSV）'),
             ('manifest.json', '原始文件清单与校验值')]
    manifest = load(directory / 'manifest.json')
    pending = []
    for row in manifest['artifacts']:
        path = confined(directory / 'download', row['path'])
        name = str(row.get('original_filename') or row['role'])
        try:
            valid = (path.is_file() and path.stat().st_size == row['size']
                     and sha256(path.read_bytes()).hexdigest() == row['sha256'])
        except OSError:
            valid = False
        if valid:
            links.append(('download/' + row['path'], name + ' · ' + row['path']))
        elif row['role'] in {'reference', 'sample', 'receipt', 'execution'}:
            from .errors import WorkbenchError
            raise WorkbenchError('ARTIFACT_CHECKSUM_MISMATCH', '分析期间下载文件发生变化，请补传原任务')
        elif name.endswith('固体加粉参数.csv'):
            pending.append({'name': name, 'artifact_id': row['artifact_id']})
    summary['pending_attachments'] = pending
    save(directory / 'analysis-summary.json', summary)
    report = str(summary['report_ref'])
    if report.startswith('\\\\?\\UNC\\'): report = '\\\\' + report[8:]
    elif report.startswith('\\\\?\\'): report = report[4:]
    links.append((os.path.relpath(report, directory).replace('\\','/'), '完整数值分析报告（JSON）'))
    synthetic = summary.get('evidence') in {'synthetic','contract_fixture','desktop_demo'}
    label = '模拟执行 · v9 分析 · 未验证真实仪器' if synthetic else '实验结果 · 物理执行请以现场记录核对'
    warnings = summary.get('warnings', [])
    items = ''.join('<li><a href="'+quote(path,safe='/.-_')+'">'+escape(title)+'</a></li>' for path,title in links)
    notice = ''.join('<li>'+escape(str(warning))+'</li>' for warning in warnings)
    for item in pending:
        notice += '<li>待补传附件　'+escape(item['name'])+' · '+escape(item['artifact_id'])+'。请对原任务重新分析，无需重新实验。</li>'
    for position, previous in summary.get('duplicate_samples', {}).items():
        notice += ('<li><strong>数据待复核</strong>　'+escape(position)+' 的样品文件与历史任务 '+
                   escape(previous)+' 逐字节相同。请核对数据来源，勿据此判定优化成功。</li>')
    text = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CV 实验结果</title>'
            '<style>body{font:16px/1.7 system-ui;max-width:900px;margin:40px auto;padding:0 20px}code{word-break:break-all}</style>'
            '<h1>CV 实验结果</h1><p>'+escape(label)+'</p><p>实验编号：'+escape(task['campaign'])+
            ' · 第 '+str(task['round'])+' 轮</p><p>任务：<code>'+escape(task['task_id'])+'</code></p>'
            '<p>执行：'+escape(summary['execution_status'])+'；分析：'+escape(summary['analysis_status'])+'</p>'
            '<p>样品数：'+str(len(summary.get('measurements',[])))+'</p><p>样品标识：'+escape(str(task.get('sample_context',{})))+
            '；现场变更来源：'+('人工报告，未经物理读回' if task.get('context_revision') else '原始方案')+'</p><ul>'+notice+'</ul><h2>数据与报告</h2><ul>'+items+'</ul>'
            '<p>电位单位 mV，峰电流单位 mA。完整报告的历史字段 I_auto_A 也按原 v9 定义存储 mA；摘要提供明确命名的 I_auto_mA。</p>'
            '<p>所列下载文件已按任务隔离并校验哈希。分析失败或告警不会重做实验。</p></html>')
    atomic_bytes(index,text.encode('utf-8'))
    return summary
