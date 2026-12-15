"""Tools available only while interpreting a live operator turn in Pi."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .. import collaboration, interventions
from ..errors import WorkbenchError
from ..service import batch_shape
from ..storage import parse_json
from .single_run import Order


@dataclass(frozen=True)
class Question:
    question: str
    evidence: str


class Context(dict):
    """Only the public dict is serialized. Absolute paths and hashes stay local."""

    def __init__(self, facts):
        super().__init__(facts)
        self.sources = {}


def receive_live(wb, text):
    """A fresh submission may retry the same unanswered message after a model outage."""
    row = interventions.receive(wb, text)
    if (row.get('state') != 'needs_clarification' or row.get('reason') != 'interpretation_failed'
            or row.get('decision') or row.get('change_context') or row['active_task_count']):
        return row
    mid = row['message_id']
    with wb.store.transaction() as db:
        if (interventions.setting(db, 'human_intent_gate') != {'message_id': mid, 'state':'needs_clarification'}
                or interventions.setting(db, 'operator_message:'+mid) != row
                or collaboration.read(db, row['campaign']) != row['authority']):
            raise WorkbenchError('AUTHORITY_CHANGED', '权限已变化，未沿用上条消息。')
        row = {k:v for k,v in row.items() if k not in ('reason','question')}
        row['state'] = 'interpreting'
        interventions.put(db, 'operator_message:'+mid, row)
        interventions.put(db, 'human_intent_gate', {'message_id':mid, 'state':'interpreting'})
    return row


def context(wb, row, references, pending=None, history=()):
    facts = Context(interventions.context(wb))
    if facts['pending_change'].get('message_id') == row['message_id']:
        facts['pending_change'] = {}
    if pending and pending['authority'] == row['authority'] and pending['task_id'] == row['task_id']:
        facts['pending_request'] = {k: pending[k] for k in ('text','question')}
    if history:
        facts['recent_operator_text'] = list(history)
    if facts['task_id']:
        facts['last_input'] = wb.store.get('tasks', facts['task_id']).get('input_filename')
    with wb.store.transaction() as db:
        recent = db.execute("SELECT json_extract(body,'$.original_name') FROM plans "
                            "WHERE json_extract(body,'$.source')='operator' ORDER BY rowid DESC LIMIT 1").fetchone()
        if recent:
            facts['last_import'] = recent[0]
    labels = {Path(v): k for k, v in references.items() if isinstance(v, str)}
    files = {}
    for root in wb.workspace.allowed_inputs:
        for candidate in root.rglob('*.json'):
            try:
                path = wb.workspace.input_file(str(candidate))
                files[path] = sha256(path.read_bytes()).hexdigest()
            except (WorkbenchError, OSError):
                continue
    names = Counter(p.name.casefold() for p in files)
    facts['inputs'] = []
    for i, path in enumerate(sorted(files, key=lambda p: str(p).casefold()), 1):
        ref = f'p{i}'
        info = {'ref': ref, 'name': path.name}
        if path in labels:
            info['label'] = labels[path]
        if str(path).casefold() in row['text'].casefold():
            info['explicit_path'] = True
        if names[path.name.casefold()] > 1:
            info['directory'] = path.parent.name
        facts['inputs'].append(info)
        facts.sources[ref] = (path, files[path])
    return facts


def tools(facts):
    def function(name, fields):
        return {'type': 'function', 'name': name, 'strict': True,
                'parameters': {'type': 'object', 'properties': fields,
                               'additionalProperties': False, 'required': list(fields)}}
    string = {'type': 'string'}
    result = [function('cv_ask_for_plan', {'question': string, 'evidence': string})]
    if facts.get('inputs'):
        ref = {'type': 'string', 'enum': [i['ref'] for i in facts['inputs']]}
        result.append(function('cv_plan_preview', {'ref': ref}))
        if not facts['active_task_count']:
            result.append(function('cv_run_experiment', {
                'ref': ref, 'reset': {'type': 'boolean'}, 'rounds': {'type': 'integer', 'enum': [1]},
                'evidence': string}))
    return result


def checked_bytes(wb, order):
    path = wb.workspace.input_file(order.source)
    raw = path.read_bytes()
    if str(path) != order.source or sha256(raw).hexdigest() != order.digest:
        raise WorkbenchError('INPUT_CHANGED', '理解期间方案文件已变化，未使用新内容执行。')
    return raw


def invoke(wb, facts, text, item):
    """Return preview data to the model, or a single typed proposal to the operator host."""
    invalid = WorkbenchError('INTENT_INVALID', '模型工具回执缺少有效的方案、范围或本条原话，未执行。')
    spec = next((t for t in tools(facts) if t['name'] == item.get('name')), None)
    if not spec or not isinstance(item.get('call_id'), str) or not item['call_id']:
        raise invalid
    if not isinstance(item.get('arguments'), str):
        raise invalid
    args = parse_json(item['arguments'].encode('utf-8'))
    if not isinstance(args, dict) or args.keys() != spec['parameters']['properties'].keys():
        raise invalid
    if 'evidence' in args:
        quote = args['evidence']
        if not isinstance(quote, str) or not quote.strip() or quote not in text:
            raise invalid
    if spec['name'] == 'cv_ask_for_plan':
        if not isinstance(args['question'], str) or not args['question'].strip():
            raise invalid
        return Question(args['question'], quote)
    if not isinstance(args['ref'], str) or args['ref'] not in facts.sources:
        raise invalid
    path, digest = facts.sources[args['ref']]
    if spec['name'] == 'cv_plan_preview':
        batch = batch_shape(parse_json(checked_bytes(wb, Order(str(path), False, digest))))
        return {'samples': list(batch['空瓶字典']), 'physical_check': wb.physical_check(batch), 'batch': batch}
    if type(args['reset']) is not bool or type(args['rounds']) is not int or args['rounds'] != 1:
        raise invalid
    return Order(str(path), args['reset'], digest, quote)


def claim(wb, receipt, choice):
    """Consume a real message once. No authority is carried by an event or model transcript."""
    if wb.actor != 'operator' or not isinstance(choice, (Order, Question)):
        raise WorkbenchError('OPERATOR_ONLY', '只能处理人员本轮直接提交的请求。')
    if isinstance(choice, Order):
        checked_bytes(wb, choice)
    mid = receipt['message_id']
    key = 'operator_message:' + mid
    with wb.store.transaction() as db:
        gate = interventions.setting(db, 'human_intent_gate', {})
        row = interventions.setting(db, key, {})
        if (gate != {'message_id': mid, 'state': 'interpreting'} or row != receipt
                or row.get('state') != 'interpreting' or not choice.evidence.strip()
                or choice.evidence not in row['text']
                or collaboration.read(db, row['campaign']) != row['authority']):
            raise WorkbenchError('AUTHORITY_CHANGED', '已有新消息、接管或现场变化，本轮旧调用已失效。')
        action = {'evidence': choice.evidence}
        if isinstance(choice, Order):
            action.update(tool='cv_run_experiment', filename=Path(choice.source).name,
                          digest=choice.digest, reset=choice.reset, rounds=1)
        else:
            action.update(tool='cv_ask_for_plan', question=choice.question)
        interventions.put(db, key, {**row, 'state': 'consumed', 'proposal': action})
        interventions.put(db, 'human_intent_gate', row['prior_gate'])
        return collaboration.read(db)


def supersede(wb, row):
    """Retire only the in-flight interpretation. Never clear an earlier intervention."""
    mid = row['message_id']
    with wb.store.transaction() as db:
        gate = interventions.setting(db, 'human_intent_gate', {})
        if (gate != {'message_id': mid, 'state':'interpreting'} or row.get('state') != 'interpreting'
                or interventions.setting(db, 'operator_message:'+mid) != row):
            return False
        interventions.put(db, 'operator_message:'+mid, {**row, 'state':'not_dispatched'})
        interventions.put(db, 'human_intent_gate', row['prior_gate'])
        return True
