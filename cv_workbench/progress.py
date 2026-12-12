"""Local activity feed shared by MCP and Pi; not model instructions."""
import json
from .storage import exclusive_file


def emit(root,message):
    with exclusive_file(root/'.pi-progress.lock'):
        with (root/'pi-progress.jsonl').open('a',encoding='utf8') as f:
            f.write(json.dumps({'message':message},ensure_ascii=False)+'\n')


def read(root,offset):
    p=root/'pi-progress.jsonl'
    if not p.exists():return offset,[]
    messages=[]
    with p.open('rb') as f:
        if offset>p.stat().st_size:offset=0
        f.seek(offset)
        for _ in range(24):
            start=f.tell();line=f.readline(8192)
            if not line or not line.endswith(b'\n'):f.seek(start);break
            try:messages.append(json.loads(line)['message'])
            except (ValueError,KeyError):pass
        return f.tell(),messages
