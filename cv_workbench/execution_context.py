"""Read durable goal/task context without relying on model conversation memory."""
import json,time

def read(db):
    rows=db.execute("SELECT key,body FROM settings WHERE key LIKE 'authorization:%' ORDER BY rowid DESC LIMIT 20").fetchall()
    campaigns=[]
    for key,body in rows:
        grant=json.loads(body);campaign=grant['campaign']
        policy_row=db.execute('SELECT body FROM settings WHERE key=?',('campaign:'+campaign,)).fetchone()
        policy=json.loads(policy_row[0]) if policy_row else {}
        count=db.execute("SELECT COUNT(*) FROM tasks WHERE json_extract(body,'$.campaign')=?",(campaign,)).fetchone()[0]
        last=db.execute("SELECT body FROM tasks WHERE json_extract(body,'$.campaign')=? ORDER BY rowid DESC LIMIT 1",(campaign,)).fetchone()
        task=json.loads(last[0]) if last else {}
        maximum=grant.get('max_rounds');deadline=grant.get('deadline_unix')
        campaigns.append({'campaign':campaign,'authorization_id':grant['authorization_id'],'autonomy':grant.get('autonomy'),
            'initial_plan_id':grant['initial_plan_id'],'max_rounds':maximum,'used_rounds':count,
            'remaining_rounds':None if maximum is None else max(0,maximum-count),
            'deadline_unix':deadline,'remaining_seconds':None if deadline is None else max(0,deadline-time.time()),
            'paused':policy.get('paused',False),'paused_by':policy.get('paused_by'),'finished':policy.get('finished',False),
            'outcome':policy.get('outcome'),'completion_reason':policy.get('reason'),
            'last_task_id':task.get('task_id'),'last_plan_id':task.get('plan_id'),'last_task_state':task.get('state'),
            'duplicate_samples':task.get('duplicate_samples',{}),'data_review_required':bool(task.get('duplicate_samples')),
            'analysis_status':task.get('analysis_status'),'analysis_id':task.get('analysis_id'),'analysis_error':task.get('analysis_error')})
    human=db.execute("SELECT body FROM settings WHERE key='operator_control'").fetchone()
    automatic=db.execute("SELECT body FROM settings WHERE key='pi_auto_events_enabled'").fetchone()
    def setting(key):
        row=db.execute('SELECT body FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else {}
    return {'schema':'cv-execution-context/1','campaigns':campaigns,'operator_control':json.loads(human[0]) if human else {'controller':'agent'},
            'automation_requested':json.loads(automatic[0]) if automatic else True,
            'physical_context':setting('physical_context'),'human_intent_gate':setting('human_intent_gate'),
            'latest_intervention':setting('latest_human_intervention')}
