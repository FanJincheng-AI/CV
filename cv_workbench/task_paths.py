"""Local presentation names never replace protocol IDs or historical paths."""
from datetime import date
from pathlib import Path
import re
from .errors import WorkbenchError
from .storage import confined, native_path


def folder_name(filename, task_id, day=None):
    stem = Path(filename or 'plan.json').stem
    stem = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', stem)[:72].strip(' .') or 'plan'
    return f'{day or date.today()}_{stem}_{task_id}'


def task_dir(root, task):
    tid = task['task_id']
    name = task.get('folder_name', tid)
    if (not isinstance(name,str) or not re.fullmatch('[0-9a-f]{32}',tid)
            or (name != tid and not re.fullmatch(r'\d{4}-\d\d-\d\d_[^\\/:*?"<>|\x00-\x1f]+_'+tid,name))):
        raise WorkbenchError('INVALID_TASK_PATH','批次目录与任务编号不匹配')
    path=confined(root/'tasks',name)
    return native_path(path) if len(str(path)) >= 205 else path
