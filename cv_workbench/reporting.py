"""Offline CV reports. Rebuild derived HTML from the local ledger and verified files only."""
from contextlib import closing
import csv
from hashlib import sha256
from html import escape
import io
import json
import logging
import math
import os
from pathlib import Path
import posixpath
import re
import sqlite3
from urllib.parse import quote

from .errors import WorkbenchError
from .result_bundle import attachments
from .storage import atomic_bytes, confined, digest, exclusive_file, load, native_path
from .validation import verify_result

OUTCOMES = {'objective_reached': '已达目标', 'budget_exhausted': '轮次或预算已用尽',
            'not_achievable': '目标暂不可达', 'operator_stopped': '操作员结束',
            'analysis_unusable': '数据不足以判断优化效果'}
KINDS = {'oxidation': '氧化峰', 'reduction': '还原峰'}
COLORS = ('#00786d', '#cc592b', '#455eb9', '#933f87', '#8a7518')


def esc(value):
    return escape(str(value)) if value is not None else '—'


def num(value, signed=False):
    if type(value) not in (float, int) or not math.isfinite(value):
        return '—'
    return format(value, '+.6g' if signed else '.6g')


def link(path, label):
    return f'<a href="{quote(posixpath.normpath(path), safe="/.-_")}">{esc(label)}</a>'


def report_path(root, campaign):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', campaign):
        raise ValueError('实验编号无效')
    return root / 'tasks' / ('report-' + campaign + '.html')


def _records(root, campaign):
    path = str((root / 'index.sqlite').resolve())
    # Windows extended drive prefixes are invalid as SQLite URI authorities.
    if path.startswith('\\\\?\\UNC\\'):
        path = '\\\\' + path[8:]
    elif path.startswith('\\\\?\\'):
        path = path[4:]
    with closing(sqlite3.connect(Path(path).as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')

        def setting(key):
            row = db.execute('SELECT body FROM settings WHERE key=?', (key + ':' + campaign,)).fetchone()
            return json.loads(row[0]) if row else {}

        records = []
        for body, in db.execute('SELECT body FROM tasks ORDER BY rowid'):
            task = json.loads(body)
            if task['campaign'] != campaign:
                continue
            plan = db.execute('SELECT body FROM plans WHERE id=?', (task['plan_id'],)).fetchone()
            records.append((task, json.loads(plan[0]) if plan else {}))
        return records, setting('authorization'), setting('campaign')


def _curve(download, item):
    raw = confined(download, item['file']).read_bytes()
    if sha256(raw).hexdigest() != item['sha256']:
        raise ValueError('曲线校验异常')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('gb18030')
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=',;\t ')
    rows = csv.reader(io.StringIO(text), dialect)
    columns = [c.strip() for c in next(rows)]
    x, y = columns.index('E'), columns.index('I')
    ex = {'mV': 1, 'V': 1000}[item['potential_unit']]
    iy = {'mA': 1, 'A': 1000}[item['current_unit']]
    points = []
    for row in rows:
        try:
            point = float(row[x]) * ex, float(row[y]) * iy
        except (IndexError, ValueError):
            continue
        if all(map(math.isfinite, point)):
            points.append(point)
    if len(points) < 2:
        raise ValueError('曲线数据不足')
    # Keep turning points and current extrema in acquisition order, including reverse sweeps.
    if len(points) > 2000:
        keep = {0, len(points) - 1}
        step = math.ceil(len(points) / 500)
        for start in range(0, len(points), step):
            indices = range(start, min(start + step, len(points)))
            for axis in (0, 1):
                for extreme in (min, max):
                    keep.add(extreme(indices, key=lambda j: points[j][axis]))
        points = [points[i] for i in sorted(keep)]
    return points


def _verified(root, task):
    tid, aid = task['task_id'], task['analysis_id']
    if not re.fullmatch('[0-9a-f]{32}', tid) or not re.fullmatch('[0-9a-f]{64}', aid):
        raise ValueError('无效分析编号')
    directory = native_path(root / 'tasks' / tid)
    worker = native_path(root / 'analysis' / tid / aid)
    summary = load(worker / 'summary.json')
    result = load(directory / 'download/results.json')
    manifest = load(directory / 'manifest.json')
    if (summary.get('task_id') != tid or summary.get('analysis_id') != aid
            or digest(summary) != task.get('worker_summary_sha256')
            or summary.get('report_sha256') != digest(load(worker / 'report.json'))
            or summary.get('input_result_sha256') != digest(result)
            or manifest.get('task_id') != tid
            or verify_result(task, manifest, result, load(directory / 'download/receipt.json'))
            != task.get('sample_hashes')):
        raise ValueError('任务与分析快照不一致')
    links, pending = attachments(directory)
    links.append((os.path.relpath(worker / 'report.json', directory).replace('\\', '/'), '完整数值分析报告（JSON）'))
    if (directory / 'request.json').is_file():
        links.append(('request.json', '本轮执行参数（JSON）'))
    samples = {r['position']: r for r in result['measurements']}
    refs = {r['position']: r for r in result['reference_measurements']}
    rows = []
    for row in summary.get('measurements', []):
        pos = row['position']
        peaks = row.get('peaks', [])
        pair = {p['peak_type']: p.get('E_raw_mV_auto') for p in peaks}
        gap = None
        if len(peaks) == 2 and all(type(pair.get(k)) in (int, float) for k in KINDS):
            gap = abs(pair['oxidation'] - pair['reduction'])
        sample, ref = samples[pos], refs[pos]
        rows.append(dict(row, gap=gap, pair=pair if gap is not None else {},
                         number=task['round'], params=sample['submitted_cv'],
                         sample=_curve(directory / 'download', sample),
                         reference=_curve(directory / 'download', ref),
                         identical=sample['sha256'] == ref['sha256'],
                         duplicate=task.get('duplicate_samples', {}).get(pos)))
    warnings = [str(w) for w in summary.get('warnings', [])]
    warnings.extend('待补传附件　' + item['name'] + ' · ' + item['artifact_id'] for item in pending)
    return dict(rows=rows, links=links, warnings=warnings, evidence=summary.get('evidence'))


def _record(root, task, plan):
    entry = dict(task=task, plan=plan, rows=[], links=[], warnings=[], evidence=task.get('remote', {}).get('evidence'))
    if task.get('invalidated_by_intervention'):
        entry['issue'] = '测量期间现场发生变更，本轮数据已失效。'
    elif task.get('analysis_status') not in ('completed', 'needs_review'):
        entry['issue'] = '本轮尚无有效分析结果。'
    else:
        try:
            entry.update(_verified(root, task))
            if re.fullmatch(r'plan-[a-f0-9]{64}', task['plan_id']):
                original = native_path(root / 'plans' / task['plan_id'] / 'original.json')
                if original.is_file() and sha256(original.read_bytes()).hexdigest() == plan.get('raw_sha256'):
                    name = '导入的方案（JSON）' if plan.get('source') == 'operator' else '本轮方案（JSON）'
                    entry['links'].insert(0, ('../../plans/' + task['plan_id'] + '/original.json', name))
        except (OSError, WorkbenchError, ValueError, KeyError, TypeError, csv.Error, IndexError, StopIteration):
            logging.getLogger(__name__).warning('报告数据核验失败 %s', task['task_id'], exc_info=True)
            entry['issue'] = '原始文件或分析快照校验异常，本轮不参与比较。请核对后重新分析原任务。'
    return entry


def _ticks(low, high, goal):
    ideal = (high - low) / goal
    unit = 10 ** math.floor(math.log10(ideal))
    step = min((s * unit for s in (1, 2, 2.5, 5, 10)), key=lambda s: abs(s - ideal))
    return [i * step for i in range(math.ceil(low / step), math.floor(high / step) + 1)]


def _chart(pos, rows):
    """Inline SVG stays visible when scripts are disabled or the page is printed."""
    series = [(r, 'sample') for r in rows] + [(r, 'reference') for r in rows]
    xs, ys = zip(*(pt for r, kind in series for pt in r[kind]))
    def axis(values):
        low, high = min(values), max(values)
        span = high - low or abs(high) or 1
        return low - span * .06, high + span * .06

    xmin, xmax = axis(xs)
    ymin, ymax = axis(ys)
    def x(v):
        return 95 + 865 * (v - xmin) / (xmax - xmin)
    def y(v):
        return 319 - 264 * (v - ymin) / (ymax - ymin)

    legend, paths, grid, labels = [], [], [], []
    for vx in _ticks(xmin, xmax, 8):
        grid.append(f'<path d="M{x(vx):.2f} 46V319"/><text x="{x(vx):.2f}" y="341">{vx:.4g}</text>')
    for vy in _ticks(ymin, ymax, 5):
        grid.append(f'<path d="M95 {y(vy):.2f}H960"/><text x="82" y="{y(vy)+4:.2f}" text-anchor="end">{vy:.4g}</text>')
    for i, (row, kind) in enumerate(series):
        ref = kind == 'reference'
        color = COLORS[i % len(COLORS)]
        name = f'第 {row["number"]} 轮 · ' + ('参比' if ref else '样品')
        legend.append(f'<button type="button" style="--color:{color}" aria-pressed="{str(not ref).lower()}">{esc(name)}</button>')
        points = ' '.join(f'{x(a):.2f},{y(b):.2f}' for a, b in row[kind])
        dash = ' stroke-dasharray="4 5"' if ref else (' stroke-dasharray="10 6"' if i else '')
        hidden = ' style="display:none"' if ref else ''
        paths.append(f'<g class="series" data-name="{esc(name)}"{hidden}>'
                     f'<polyline stroke="{color}" points="{points}"{dash}/></g>')
    last = rows[-1]
    if last['pair']:
        a, b = sorted(last['pair'].values())
        labels.append(f'<path d="M{x(a):.2f} 45V37H{x(b):.2f}V45" stroke="#243d4c"/>'
                      f'<text x="{x((a+b)/2):.2f}" y="25">ΔEp {num(last["gap"])} mV</text>')
        for kind, value in last['pair'].items():
            xp = x(value)
            side = 'end' if xp < 520 else 'start'
            offset = -9 if side == 'end' else 9
            if xp < 235 or xp > 810:
                side, offset = ('start', 9) if xp < 235 else ('end', -9)
            yp = 88 if kind == 'oxidation' else 285
            labels.append(f'<path stroke="#77918e" stroke-dasharray="3 4" d="M{xp:.2f} 46V319"/>'
                          f'<text text-anchor="{side}" x="{xp+offset:.2f}" y="{yp}">{KINDS[kind]} {num(value, True)}</text>')
    notes = [f'标线取第 {last["number"]} 轮的原始峰电位。'] if labels else []
    if any(r['duplicate'] for r in rows):
        notes.append('检测到与历史任务完全相同的样品文件，重复曲线会重合。')
    same = [str(r['number']) for r in rows if r['identical']]
    if same:
        notes.append('第 ' + '、'.join(same) + ' 轮的样品与参比文件也完全相同。')
    return f"""<section class="chart"><div class="section-head"><h2>{esc(pos)} · 循环伏安曲线</h2>
    <div class="legend">{''.join(legend)}</div></div>
    <svg role="img" aria-label="{esc(pos)}的原始电位与电流" viewBox="0 0 1000 385"
         data-range="{xmin},{xmax},{ymin},{ymax}">
    <g class="grid">{''.join(grid)}</g>
    <text x="95" y="25" text-anchor="start">电流 / mA</text>
    <text x="528" y="374">原始电位 / mV</text>
    {''.join(paths)}<g class="markers">{''.join(labels)}</g><circle r="5" class="cursor" visibility="hidden"/>
    </svg><output hidden></output>
    <p class="note">{''.join(notes)}点击图例可切换曲线，移动鼠标可读数。曲线按采集顺序绘制，密集数据抽样展示。</p></section>"""


def _table(title, headings, rows):
    if not rows:
        return ''
    head = ''.join(f'<th>{esc(h)}</th>' for h in headings)
    body = ''.join('<tr>' + ''.join(f'<td>{esc(v)}</td>' for v in values) + '</tr>' for values in rows)
    return f'<section><h2>{title}</h2><div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>'


def _detail(entry, single):
    task, plan = entry['task'], entry['plan']
    tid = task['task_id']
    title = '第 ' + str(task['round']) + ' 轮'
    if not single and entry['links']:
        title = link(tid + '/result-index.html', title + ' · 查看本轮报告 ↗')
    reason = plan.get('reason') or '沿用导入的初始方案。'
    if not plan.get('reason') and task['round'] != 1:
        reason = '本轮未记录方案说明。'
    prefix = '' if single else tid + '/'
    files = ''.join(link(prefix + path, label) for path, label in entry['links'])
    audit = ' · 人工报告，未经物理读回' if task.get('context_revision') else ''
    context = task.get('sample_context') or {}
    if context:
        audit += ' · 样品标识 ' + '、'.join(f'{esc(k)} {esc(v)}' for k, v in context.items())
    status = {'completed': '已完成', 'needs_review': '待复核', 'invalidated': '已失效'}.get(
        task.get('analysis_status'), '暂无有效结果')
    hashes = '　'.join(f'{esc(pos)} · 样品 SHA-256 {esc(v)}' for pos, v in task.get('sample_hashes', {}).items())
    source = 'Agent 调整依据　' if plan.get('source') == 'agent' else ''
    return f"""<article><h3>{title}</h3><p>{source}{esc(reason)}</p>
    <p class="note">任务 {esc(tid)} · 分析{status}{audit}</p>
    <div class="files">{files}</div><small>{hashes}</small></article>"""


def _page(template, campaign, grant, state, entries, single=False):
    last = entries[-1]
    number = last['task']['round']
    title = f'第 {number} 轮 · 循环伏安分析' if single else '循环伏安实验报告'
    simulated = any(r['evidence'] in ('synthetic', 'contract_fixture', 'desktop_demo') for r in entries)
    label = '模拟执行 · 未验证真实仪器' if simulated else '实验记录 · 请与现场记录核对'
    objective = (grant.get('autonomy') or {}).get('objective')
    cap = grant.get('max_rounds')
    intro = f'<p class="objective">{esc(objective)}</p>' if objective else ''
    back = link('../report-' + campaign + '.html', '查看完整实验报告 ↗') if single else ''
    outcome = OUTCOMES.get(state.get('outcome'), '已暂停' if state.get('paused') else '尚未结案')
    notes, charts, peaks, params = [], {}, [], []
    for entry in entries:
        task = entry['task']
        prefix = f'第 {task["round"]} 轮 · '
        if entry.get('issue'):
            notes.append(prefix + entry['issue'])
        if task.get('analysis_status') == 'needs_review':
            notes.append(prefix + '数值分析提示待复核。')
        notes.extend(prefix + v for v in entry['warnings'])
        for row in entry['rows']:
            pos = row['position']
            charts.setdefault(pos, []).append(row)
            if row['duplicate']:
                notes.append(f'{prefix}{pos} 的样品文件与任务 {row["duplicate"]} 逐字节相同，不能据此判断参数调整有效。')
            cv = row['params']
            params.append([task['round'], pos, cv.get('扫描速率'), num(row['gap']),
                           cv.get('开始电位'), cv.get('顶点电位1'), cv.get('顶点电位2'),
                           cv.get('最终电位'), cv.get('扫描圈数'), cv.get('电位间隔'), cv.get('静置时间')])
            for p in row.get('peaks', []):
                peaks.append([task['round'], pos, row.get('channel'), KINDS.get(p['peak_type'], p['peak_type']),
                              num(p.get('E_raw_mV_auto'), True), num(row.get('E_ref_used_mV')),
                              num(p.get('E_vs_DmFc_mV_auto'), True), num(p.get('I_auto_mA'), True)])
    if not single and any(e.get('issue') for e in entries):
        outcome = '部分数据缺失或失效，请复核'
    metrics = ''
    if last['rows']:
        focus = last['rows'][0]
        pos = focus['position']
        rate = focus['params'].get('扫描速率')
        metrics = f'<div class="focus">第 {number} 轮　/　{esc(pos)}　·　原始电位</div><div class="metrics">'
        for name, value, unit in [('峰电位差 ΔEp', num(focus['gap']), 'mV'),
                                  ('氧化峰 Epa', num(focus['pair'].get('oxidation'), True), 'mV'),
                                  ('还原峰 Epc', num(focus['pair'].get('reduction'), True), 'mV'),
                                  ('扫描速率', esc(rate), 'V/s')]:
            metrics += f'<div><span>{name}</span><strong>{value}</strong> {unit}</div>'
        metrics += '</div>'
    conclusion = ''
    if not single:
        reason = state.get('reason')
        source = 'Agent 结案记录' if state.get('paused_by') == 'agent' else '结案记录'
        rounds = f'第 {number} 轮' + (f' / 上限 {esc(cap)} 轮' if cap else '')
        conclusion = f'<aside class="{"warn" if notes or state.get("outcome") == "analysis_unusable" else ""}"><b>{outcome}</b>　{rounds}'
        for pos, series in charts.items():
            if len(series) < 2 or series[-1]['number'] != number:
                continue
            first, final = series[0], series[-1]
            if first['gap'] is None or final['gap'] is None:
                continue
            rates = [esc(r['params'].get('扫描速率')) for r in (first, final)]
            conclusion += (f'<p>{esc(pos)} 从第 {first["number"]} 轮到第 {number} 轮，'
                           f'扫速 {rates[0]} → {rates[1]} V/s，ΔEp {num(first["gap"])} → {num(final["gap"])} mV。'
                           + ('样品数据重复，无法确认调整效果。' if final['duplicate'] else '') + '</p>')
        if reason:
            expanded = '' if any(t['task'].get('duplicate_samples') for t in entries) else ' open'
            conclusion += f'<details{expanded}><summary>{source}</summary><p>{esc(reason)}</p></details>'
        conclusion += '</aside>'
    if notes:
        expand = ' open' if single or any(e.get('issue') or e['warnings'] for e in entries) else ''
        conclusion += f'<details class="warn"{expand}><summary>数据待复核</summary>' + ''.join(
            f'<p>{esc(n)}</p>' for n in notes) + '</details>'
    chart_html = ''.join(_chart(k, v) for k, v in charts.items())
    comparison = _table('本轮参数' if single else '各轮条件与峰电位差',
                        ['轮次', '样品', '扫速 V/s', 'ΔEp mV', '起始 V', '顶点 1 V', '顶点 2 V', '终止 V', '圈数', '间隔 mV', '静置 s'], params)
    values = _table('峰值明细', ['轮次', '样品', '通道', '峰型', '原始 mV', '参比 mV', 'mV vs DmFc', '峰电流 mA'], peaks)
    details = ''.join(_detail(entry, single) for entry in entries)
    body = f"""<header><div><b>CV</b>　电化学实验记录　 /　{esc(campaign)}</div>
    <nav>{back}<button id="print">打印 / 保存 PDF</button></nav></header>
    <div class="title"><h1>{title}</h1><span>{label}</span></div>{intro}{metrics}{conclusion}
    {chart_html}{comparison}{values}<section><h2>方案说明与原始文件</h2>{details}</section>
    <footer>v9 数值分析　·　ΔEp 取一对氧化峰与还原峰的原始电位差绝对值。缺峰或存在多组峰时不自动配对。
    峰电流按 mA 展示，v9 中的历史字段 I_auto_A 同样以 mA 存储。图与表已嵌入本页，下载文件需保留原目录结构。</footer>"""
    return template.replace('@@TITLE@@', title + ' · ' + esc(campaign)).replace('@@BODY@@', body).encode('utf-8')


def build(root, campaign):
    """Render all reports without connecting to a machine, editing the ledger or rerunning analysis."""
    target = report_path(root, campaign)
    records, grant, state = _records(root, campaign)
    if not records:
        raise ValueError('没有该实验的任务记录')
    entries = [_record(root, t, p) for t, p in records]
    template = Path(__file__).with_name('report.html').read_text(encoding='utf-8')
    for entry in entries:
        task = entry['task']
        if task.get('invalidated_by_intervention') or not task.get('analysis_id'):
            continue
        if re.fullmatch('[0-9a-f]{32}', task['task_id']):
            index = root / 'tasks' / task['task_id'] / 'result-index.html'
            atomic_bytes(index, _page(template, campaign, grant, state, [entry], single=True))
    atomic_bytes(target, _page(template, campaign, grant, state, entries))
    return target


def refresh(workbench, campaign):
    """Publishing a view must never cause another instrument submission or change a receipt."""
    root = workbench.workspace.root
    try:
        with exclusive_file(report_path(root, campaign).with_suffix('.lock')):
            return build(root, campaign)
    except Exception:
        logging.getLogger(__name__).exception('无法刷新实验报告 %s', campaign)
        return None
