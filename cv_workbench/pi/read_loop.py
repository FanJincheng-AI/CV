"""End a model's repeated unchanged reads while the independent event monitor continues."""
import json

class ReadLoopGuard:
    READS={'cv_experiment_status','cv_artifact_list','cv_events_read'}
    PENDING={'submission_pending','queued','source_accepted','enqueuing','running','collecting','awaiting_operator','stop_requested','unknown'}

    def __init__(self):
        self.counts={};self.seen=set();self.tripped=set()
        self.last_reason=''

    def finish(self,turn_id):
        self.counts={key:value for key,value in self.counts.items() if key[0]!=turn_id}
        self.seen={key for key in self.seen if key[0]!=turn_id}
        self.tripped.discard(turn_id)

    def observe(self,event,turn_id=None):
        if event.get('method')!='item/completed':return False
        params=event.get('params',{});item=params.get('item') or {}
        if str(item.get('type','')).lower()!='mcptoolcall' or item.get('tool') not in self.READS:return False
        turn=params.get('turnId') or turn_id
        if not turn or turn in self.tripped:return False
        identity=(turn,item.get('id'))
        if item.get('id') and identity in self.seen:return False
        self.seen.add(identity)
        result=item.get('result') or {};body=result.get('structuredContent')
        if not isinstance(body,dict):
            for content in result.get('content',[]):
                if content.get('type')!='text':continue
                try:body=json.loads(content.get('text',''))
                except (ValueError,TypeError):continue
                if isinstance(body,dict):break
        if not isinstance(body,dict):return False
        args=item.get('arguments') or {}
        if isinstance(args,str):
            try:args=json.loads(args)
            except ValueError:args={}
        if not isinstance(args,dict):args={}
        data=body.get('data') or {}
        if not isinstance(data,dict):data={}
        tool=item['tool'];task=args.get('task_id') or data.get('task_id') or ''
        if body.get('ok') is False:
            waiting=True;signature=('error',body.get('code'),body.get('message'))
        elif tool=='cv_experiment_status':
            waiting=data.get('state') in self.PENDING or bool(data.get('stale'))
            signature=(data.get('state'),data.get('state_version'),data.get('analysis_status'),bool(data.get('stale')),data.get('reason'))
        elif tool=='cv_events_read':
            waiting=data.get('events')==[];signature=('empty_events',data.get('next_cursor'))
        else:return False
        if not waiting:return False
        key=(turn,tool,task)
        previous,count=self.counts.get(key,(None,0))
        count=count+1 if previous==signature else 1
        self.counts[key]=(signature,count)
        if count<2:return False
        self.tripped.add(turn)
        self.last_reason=str(body.get('code') or data.get('state') or 'no_new_event')
        return True
