"""Read-only JSONL event bridge for any host; it never starts a model turn."""
import json
import time
from .service import Workbench


def read_batch(workbench, after=0):
    batch = workbench.events(after)
    messages = []
    for event in batch['events']:
        snapshot = (workbench.task_status(event['task_id'])
                    if event['state'] in {'completed', 'failed', 'awaiting_operator'} else None)
        messages.append({'schema': 'cv-event-stream/1', 'type': 'event',
                         'new_user_authorization': False, 'event': event,
                         'current_task': snapshot})
    return messages, batch['next_cursor']


def watch(workspace, *, after=0, interval=1.0, once=False, output=print):
    if type(after) is not int or after < 0 or not 0.2 <= interval <= 60:
        raise ValueError('after须为非负整数，interval须为0.2至60秒')
    workbench = Workbench(workspace, actor='agent')
    while True:
        messages, next_cursor = read_batch(workbench, after)
        for message in messages:
            output(json.dumps(message, ensure_ascii=False), flush=True)
        if messages or once:
            output(json.dumps({'schema': 'cv-event-stream/1', 'type': 'cursor',
                               'next_cursor': next_cursor, 'new_user_authorization': False}), flush=True)
        after = next_cursor
        if once:
            return
        time.sleep(interval)
