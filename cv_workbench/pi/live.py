"""Read-only dashboard projections. No hardware calls or timers pretending to measure work."""
from pathlib import Path
from hashlib import sha256
import json, sqlite3, time
from ..storage import confined, load
from .presentation import STATES

STEPS=('登记任务','按需复位','实验采集','文件封存','下载校验','本机分析')
BAD={'failed':'实验失败','unknown':'状态待核实','stopped':'已停止','cancelled':'已取消',
     'awaiting_operator':'等待现场处理','paused':'已暂停','stop_requested':'停止待确认'}
def snapshot(wb, cache):
    db=sqlite3.connect(Path(wb.store.path).as_uri()+'?mode=ro',uri=True,timeout=.3)
    try:
        tasks=[json.loads(r[0]) for r in db.execute('SELECT body FROM tasks ORDER BY rowid DESC LIMIT 5')]
        meta={k:json.loads(v) for k,v in db.execute("SELECT key,body FROM settings WHERE key in ('supervisor','live_connection')")}
    finally:db.close()
    info=meta.get('live_connection',{})
    sup=meta.get('supervisor',{})
    stale=time.time()-info.get('at',0)>20 or sup.get('state') in ('failed','disconnected','degraded','needs_reconciliation')
    label='等待连接' if not info else '状态待刷新' if stale else '设备已连接' if info.get('connected') else '设备未连接'
    if tasks and tasks[0]['state']=='unknown':label='连接待核实'
    return dict(connection=label,simulation=info.get('simulation'),stamp=info.get('at'),tasks=tasks,
                current=project(tasks[0],wb.workspace.root,cache) if tasks else None)

def verified(path,row,cache):
    try:
        s=path.stat()
        key=(str(path),s.st_mtime_ns,s.st_size,row['sha256'])
        if key not in cache:
            if len(cache)>1024:cache.clear()
            cache[key]=s.st_size==row['size'] and sha256(path.read_bytes()).hexdigest()==row['sha256']
        return cache[key]
    except OSError:return False

def project(task,root,cache):
    tid=task['task_id']
    from ..task_paths import task_dir
    folder=task_dir(root,task)
    state=task['state']
    r=task.get('remote') or {}
    rec=r.get('round_reset') or {}
    reset=rec.get('state') if (rec.get('task_id')==tid and
        rec.get('gui_session_id')==task['request'].get('gui_session_id')) else None
    order=task['request'].get('sample_order',[])
    exports={(p['position'],p['role']) for p in r.get('exports',[]) if isinstance(p,dict)}
    manifest=folder/'manifest.json'
    rows=load(manifest)['artifacts'] if manifest.is_file() else []
    rows=[v for v in rows if v['role'] in ('execution','sample','reference','receipt') or str(v.get('original_filename') or '').endswith('固体加粉参数.csv')]
    checked=set()
    count=0
    for row in rows:
        if verified(confined(folder/'download',row['path']),row,cache):
            count+=1
            checked.add((row.get('position'),row['role']))
    analysis=task.get('analysis_status','not_requested')
    phase=0
    title='任务已登记，等待执行端'
    detail='已锁定本轮计划，等待 B 端回执'
    bad=False
    if reset:
        phase=1
        title='正在执行本轮复位'
        detail='收到本次复位完成回执后开始采集'
    if reset=='completed':
        phase=2
        title='正在采集样品与参比'
        detail=f'复位已完成   ·   已登记 {len(exports)} / {len(order)*2} 条曲线'
    if state in ('collecting','completed') or r.get('native_execution_completed'):
        phase=3
        title='核对原生导出记录'
        detail='逐点核对样品与参比的唯一记录'
    if state=='completed':
        phase=4
        title='正在下载校验' if rows else '等待接收文件'
        detail=f'已校验 {count} / {len(rows)} 份文件' if rows else '采集完成，等待本轮清单'
        if analysis in ('running','completed','needs_review','failed','invalidated'):
            phase=5
            title={'completed':'本轮实验已完成','running':'本机分析中','failed':'分析失败',
                   'needs_review':'分析待复核','invalidated':'结果已失效'}[analysis]
            bad=analysis in ('failed','needs_review','invalidated')
            detail=(task.get('analysis_error') or {}).get('message') or (
                '结果已保存，可打开本轮目录' if analysis=='completed' else '请查看本轮记录' if bad else '正在运行 v9 分析')
            if analysis=='completed':
                phase=6
                if not rows or count!=len(rows) or not (folder/'result-index.html').is_file():
                    title,detail,bad,phase='文件待核对','结果页或附件不齐，请核对本轮路径和校验值',True,4
    if not reset and state == 'running':
        title,detail,phase='正在采集样品与参比',f'已登记 {len(exports)} / {len(order)*2} 条曲线',2
    if state in BAD or reset=='failed':
        bad=True
        title='复位失败，未开始采集' if reset=='failed' else BAD.get(state,'等待核对')
        detail=r.get('reason') or rec.get('reason') or '核对原任务，勿重复提交'
    return dict(tid=tid,folder=folder,phase=phase,title=title,detail=detail,bad=bad,order=order,
                count=count,total=len(rows),reset=reset,exports=exports,checked=checked,
                campaign=task['campaign'],round=task['round'],state=state,analysis=analysis)
