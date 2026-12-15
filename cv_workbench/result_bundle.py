"""Human-readable entry point for a task's verified data and numerical analysis."""
import csv
from hashlib import sha256
import io

from .storage import atomic_bytes, confined, load, save


def publish(workspace, task, summary):
    if task.get('invalidated_by_intervention'):
        from .errors import WorkbenchError
        raise WorkbenchError('RESULT_CONTEXT_INVALIDATED','分析期间现场变更，旧数值不发布为当前有效结果')
    directory = workspace.root / 'tasks' / task['task_id']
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
    _, summary['pending_attachments'] = attachments(directory)
    save(directory / 'analysis-summary.json', summary)
    return summary


def attachments(directory):
    """List verified downloads, retaining notices for missing optional records."""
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
    return links, pending
