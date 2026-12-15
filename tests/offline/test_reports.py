"""Report publishing is local, repeatable and independent of any live instrument."""
from hashlib import sha256
import re
from urllib.parse import unquote

from test_current import job, finish
from test_supervised import next_plan
from cv_workbench.reporting import build, report_path, _curve


def test_autonomous_report_and_rebuild(job):
    w, a, first = job
    root = w.workspace.root
    finish(w, first)
    a.analyze(first)
    page = report_path(root, 'audit')
    assert '尚未结案' in page.read_text(encoding='utf-8')
    second = a.start(next_plan(a, first, .02), 'next', 'audit')['task_id']
    finish(w, second)
    a.analyze(second)
    a.pause_automation('audit', True, 'analysis_unusable', second, '重复数据 <script>notCode()</script>')
    html = page.read_text(encoding='utf-8')
    assert '合成验证' in html and 'Agent 结案记录' in html and '核对下一轮' in html
    assert '重复数据 &lt;script&gt;' in html and '<script>notCode' not in html
    assert 'ΔEp 150 mV' in html and '逐字节相同' in html and '0.02' in html
    assert html.count('<polyline') == 4 and 'mV vs DmFc' in html
    assert '尚未结案' not in html and 'http://' not in html and 'https://' not in html
    for path in [page, *(root / 'tasks').glob('*/result-index.html')]:
        content = path.read_text(encoding='utf-8')
        assert '<svg' in content and '原始电位' in content and '峰值明细' in content
        for href in re.findall('href="([^"]+)"', content):
            assert (path.parent / unquote(href)).is_file(), href
    assert build(root, 'audit').read_text(encoding='utf-8') == html
    # A damaged download must not be plotted or silently treated as another valid round.
    raw = root / 'tasks' / second / 'download/measurement-1-sample.csv'
    raw.write_bytes(b'corrupt')
    changed = build(root, 'audit').read_text(encoding='utf-8')
    assert '校验异常' in changed and changed.count('<polyline') == 2
    assert raw.read_bytes() == b'corrupt'
    with w.machine._db() as db:
        assert db.execute('select count(*) from jobs').fetchone()[0] == 2


def test_curve_units_reverse_sweep_and_extrema(tmp_path):
    def read(data):
        (tmp_path / 'curve.csv').write_bytes(data)
        return _curve(tmp_path, dict(file='curve.csv', sha256=sha256(data).hexdigest(),
                                     potential_unit='V', current_unit='A'))
    points = read(b'Time;I;E\n0;0;0\n1;0.003;0.6\n2;-0.001;0.1\n')
    assert points == [(0, 0), (600, 3), (100, -1)]
    values = ''.join(f'{i},{i},{1 if i == 121 else -1 if i == 122 else 0}\n' for i in range(6000))
    points = read(('Time,E,I\n' + values).encode())
    assert len(points) < 2100
    assert (121000, 1000) in points and (122000, -1000) in points
    assert points == sorted(points)
