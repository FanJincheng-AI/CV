"""Physical limits for original four-field batches; never rewrites a batch or starts hardware."""
from decimal import Decimal, InvalidOperation
import re

from .errors import WorkbenchError
from .storage import digest

POINT = re.compile(r'[左右][1-5]-[1-5]')
MASS = re.compile(r'质量\s*[:：]\s*([^,，]+)')


def inspect(batch, *, volume_scope, parent=None, lock_shaker=False):
    """volume_scope is explicit: per_action or per_sample. Units remain original JSON units."""
    # lock_shaker is accepted for old workspace files only; recommendations never block.
    if volume_scope not in {'per_action', 'per_sample'}:
        raise WorkbenchError('PHYSICAL_POLICY_INCOMPLETE', '请先确认加液上限4适用于单次动作还是每样累计')
    violations, warnings, conditions = [], [], []

    def issue(path, rule, message):
        violations.append({'path': path, 'rule': rule, 'message': message})

    def number(value, path):
        try:
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise InvalidOperation
            result = Decimal(str(value))
            if not result.is_finite(): raise InvalidOperation
            return result
        except (InvalidOperation, ValueError):
            issue(path, 'finite_number', '必须为有限数值，不能为布尔、NaN或无穷大')
            return None

    def point(value, path):
        if not isinstance(value, str) or not POINT.fullmatch(value):
            issue(path, 'point_50', '点位只允许左1-1至左5-5、右1-1至右5-5')

    samples, cv, liquid = (batch.get(k) for k in ('空瓶字典', '分析仪参数', '单工位参数'))
    bath = batch.get('金属浴参数') or {}
    if not all(isinstance(x, dict) for x in (samples, cv, liquid, bath)):
        return {'ok': False, 'violations': [{'path': 'batch', 'rule': 'complete_site_batch',
                'message': '批次结构必须符合原软件JSON契约'}], 'warnings': [], 'conditions': []}
    temp = number(bath['目标温度'], '金属浴参数.目标温度') if '目标温度' in bath else None
    speed = number(bath['目标转数'], '金属浴参数.目标转数') if '目标转数' in bath else None
    if temp is not None:
        if temp < 25: issue('金属浴参数.目标温度', 'temperature_min_25', '温度不得低于25')
        elif temp < 30: warnings.append({'path': '金属浴参数.目标温度', 'rule': 'temperature_prefer_30', 'message': '现阶段建议不低于30；本值未低于硬下限25'})
    if speed is not None and not 300 <= speed <= 500:
        issue('金属浴参数.目标转数', 'shaker_300_500', '摇床速度必须在300至500 RPM之间')
    if parent is not None:
        previous = parent.get('金属浴参数') or {}
        for field in ('目标转数', '目标延时'):
            if field in previous and field in bath and str(previous[field]) != str(bath[field]):
                try: same = Decimal(str(previous[field])) == Decimal(str(bath[field]))
                except InvalidOperation: same = previous[field] == bath[field]
                if not same:
                    warnings.append({'path':'金属浴参数.'+field, 'rule':'shaker_prefer_unchanged',
                                     'message':'建议保持摇床速度和时间；本项变更不作为拒绝理由'})

    for position, reagents in samples.items():
        masses = []
        if not isinstance(reagents, dict): continue
        for reagent, description in reagents.items():
            path = '空瓶字典.'+str(position)+'.'+str(reagent)
            point(reagent, path)
            match = MASS.search(description) if isinstance(description, str) else None
            mass = number(match[1].strip() if match else description, path+'.质量')
            if mass is not None:
                masses.append(mass)
                if mass < 0: issue(path, 'mass_nonnegative', '固体质量不得为负，允许0')
        rows = liquid.get(position, [])
        total = Decimal(0)
        if not isinstance(rows, list): rows = []
        for index, row in enumerate(rows):
            path = '单工位参数.'+str(position)+'.'+str(index)+'.加液量'
            value = number(row.get('加液量') if isinstance(row, dict) else None, path)
            if value is not None:
                try: total += value
                except (InvalidOperation, ArithmeticError):
                    issue(path, 'liquid_total_max_4', '累计加液量超出可计算范围')
                if volume_scope == 'per_action' and value > 4:
                    issue(path, 'liquid_action_max_4', '单次加液量不得大于4')
        if volume_scope == 'per_sample' and total > 4:
            issue('单工位参数.'+str(position), 'liquid_total_max_4', '同一样品本轮累计加液量不得大于4')
        parameters = cv.get(position)
        if isinstance(parameters, dict) and parameters:
            # Background identity excludes sample position and powder mass. It includes the full
            # CV settings, bath and liquid actions, so a mismatched scan/window is never reused.
            condition = digest({'cv': parameters, 'bath': bath, 'liquid': rows})
            conditions.append({'position': position, 'condition_id': condition,
                               'zero_mass': bool(masses) and all(m == 0 for m in masses)})
    seen = set()
    missing = []
    for row in conditions:
        if row['zero_mass']: seen.add(row['condition_id'])
        elif row['condition_id'] not in seen:
            missing.append(row['position'])
    if missing:
        warnings.append({'rule': 'background_before_condition', 'positions': missing,
                         'message': '这些样品前未找到同批次、同条件的质量0背景；这是背景审计，不是参比完成证据'})
    return {'ok': not violations, 'violations': violations, 'warnings': warnings,
            'conditions': conditions, 'volume_scope': volume_scope,
            'background_audit': 'within_batch_order_only', 'hardware_verified': False}


def enforce(batch, *, volume_scope, parent=None, lock_shaker=False):
    result = inspect(batch, volume_scope=volume_scope, parent=parent, lock_shaker=lock_shaker)
    if not result['ok']:
        raise WorkbenchError('PHYSICAL_LIMIT_VIOLATION', '方案违反现场物理限制，未提交实验', violations=result['violations'])
    return result
