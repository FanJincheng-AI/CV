"""CV business module. It depends on a Machine interface, not SSH, Codex or WinForms."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import re

from .adapters.rpc import RpcMachine
from .adapters.simulated import SimulatedMachine
from .errors import WorkbenchError
from .storage import Store, atomic_bytes, confined, digest, encoded, exclusive_file, load, native_path, parse_json, save
from .workspace import Workspace
from .collaboration import capture,require_current,snapshot as authority_snapshot
from . import validation
from .task_paths import folder_name, task_dir


BATCH_FIELDS = {"空瓶字典", "分析仪参数", "金属浴参数", "单工位参数"}
CAMPAIGN = re.compile(r"[A-Za-z0-9_-]{1,80}")


def batch_shape(value):
    # Encoding contract. Site physical checks are separate and also run before submission.
    if not isinstance(value, dict) or set(value) != BATCH_FIELDS:
        raise WorkbenchError("SOURCE_FORMAT", "请提供原软件的四字段批次 JSON")
    if not all(isinstance(value[k], dict) for k in ("空瓶字典", "分析仪参数", "单工位参数")):
        raise WorkbenchError("SOURCE_FORMAT", "批次、CV参数和单工位参数必须是对象")
    if value["金属浴参数"] is not None and not isinstance(value["金属浴参数"], dict):
        raise WorkbenchError("SOURCE_FORMAT", "金属浴参数须为对象或 null")
    if any(not isinstance(p, str) or not isinstance(v, dict) for p, v in value["空瓶字典"].items()):
        raise WorkbenchError("SOURCE_FORMAT", "样品条目必须为原软件字典结构")
    encoded(value)
    return value


class Workbench:
    def __init__(self, workspace, machine=None, *, actor="operator"):
        if actor not in {"operator", "agent"}: raise ValueError(actor)
        self.actor = actor
        self.workspace = Workspace.open(workspace) if not isinstance(workspace, Workspace) else workspace
        self.store = Store(self.workspace.root / "index.sqlite")
        if machine is not None:
            self.machine = machine
        elif self.workspace.machine["kind"] == "simulated":
            self.machine = SimulatedMachine(self.workspace)
        else:
            transport = self.workspace.machine.get("transport", {})
            if transport.get("kind") == "local_process":
                if self.workspace.machine.get('demo_mode'):
                    config = load(Path(transport['config']))
                    if config.get('expected_source_evidence') != 'desktop_demo':
                        raise WorkbenchError('DEMO_BACKEND_REQUIRED', '原界面演示只能连接独立无设备执行端，拒绝连接真实仪器配置')
                from .adapters.local_process import ProcessControl, ProcessFiles
                control = ProcessControl(transport["entry"], transport["config"])
                self.machine = RpcMachine(self.workspace.machine["machine_id"], control, ProcessFiles(control))
            elif transport.get("kind") == "ssh":
                from .adapters.ssh import SSHControl, SSHFiles
                from .progress import emit
                control = SSHControl(transport, self.workspace.root / 'ssh-temp', lambda message: emit(self.workspace.root, message))
                self.machine = RpcMachine(self.workspace.machine["machine_id"], control, SSHFiles(control))
            else:
                self.machine = RpcMachine(self.workspace.machine["machine_id"])

    def connect_application(self):
        self.guard_agent()
        authority=capture(self)
        if not isinstance(self.machine, RpcMachine):
            raise WorkbenchError('REMOTE_GUI_REQUIRED', '桌面连接只用于真实CV接入端')
        require_current(self,authority)
        self.machine.connect_application()
        result = self.connect()
        if not result.get('gui_visible'):
            raise WorkbenchError('GUI_NOT_VISIBLE', '未确认现场可见CV；未开始实验')
        return result

    def local_execution_context(self):
        from .execution_context import read
        with self.store.transaction() as db:return read(db)

    def connect(self):
        health = self.machine.health()
        if self.workspace.machine.get('demo_mode') and health.get('connected') and health.get('evidence') != 'desktop_demo':
            raise WorkbenchError('DEMO_BACKEND_REQUIRED', '执行端没有提供原界面演示标记，拒绝继续')
        if health.get("machine_id") != self.workspace.machine["machine_id"]:
            raise WorkbenchError("MACHINE_IDENTITY_MISMATCH", "执行端机器身份不匹配")
        if any(not isinstance(health.get(key), str) or not health[key] for key in ("store_id", "gui_session_id")):
            raise WorkbenchError("MACHINE_IDENTITY_MISSING", "执行端必须返回执行库和GUI会话身份")
        binding = {"machine_id": health["machine_id"], "store_id": health["store_id"]}
        with self.store.transaction() as db:
            row = db.execute("SELECT body FROM settings WHERE key='machine_binding'").fetchone()
            if row is not None and json.loads(row[0]) != binding:
                raise WorkbenchError("EXECUTION_STORE_CHANGED", "远端执行库身份已改变，需对账；不会自动续跑")
            db.execute("INSERT OR REPLACE INTO settings VALUES ('machine_binding',?)", (encoded(binding).decode(),))
            from .execution_context import read
            context=read(db)
        from .collaboration import describe
        return {**health, "workspace_id": self.workspace.workspace_id,
                "workspace_root": str(self.workspace.root), "config_path": str(self.workspace.config_path),'execution_context':context,
                'collaboration':describe(context,health)}

    def physical_check(self, batch, parent=None):
        path = self.workspace.config_path.parent / "physical-policy.json"
        if not path.is_file():
            if self.workspace.machine.get('transport', {}).get('kind') != 'ssh': return None
            path = Path(__file__).with_name('site-physical-policy.json')
        policy = load(path)
        if (policy.get('schema') != 'cv-physical-policy/1' or policy.get('volume_scope') != 'per_sample'
                or policy.get('volume_unit') != 'mL' or type(policy.get('lock_agent_shaker')) is not bool
                or policy.get('background_mode') != 'audit_only'):
            raise WorkbenchError('PHYSICAL_POLICY_INVALID', '现场物理策略无效；不能跳过限制继续提交')
        from .physical import enforce
        return enforce(batch, volume_scope=policy['volume_scope'], parent=parent,
                       lock_shaker=policy['lock_agent_shaker'])

    def guard_agent(self):
        if self.actor=='agent':
            from .collaboration import require_reconciled
            require_reconciled(self)
        if self.actor == 'agent' and self.store.setting('operator_control', {}).get('controller') == 'human':
            raise WorkbenchError('OPERATOR_HAS_CONTROL', '人工已接管，Agent不能提交、恢复或操作设备；只可查询和分析')

    def operator_control(self, controller, *, expected=None):
        if self.actor != 'operator':
            raise WorkbenchError('OPERATOR_ONLY', '仅人工终端可以接管或交还控制权')
        if controller not in {'human', 'agent'}: raise ValueError(controller)
        with self.store.transaction() as db:
            row=db.execute("SELECT body FROM settings WHERE key='operator_control'").fetchone()
            prior=json.loads(row[0]) if row else {}
            if expected is not None:
                from .collaboration import read
                if read(db)!=expected or db.execute("SELECT 1 FROM settings WHERE key='human_intent_gate' AND body!='{}'").fetchone():
                    raise WorkbenchError('AUTHORITY_CHANGED','准备期间权限或现场意图已改变，未交还权限')
            changed=prior.get('controller')!=controller
            record=prior if not changed else {'controller':controller,'change_id':uuid4().hex}
            db.execute("INSERT OR REPLACE INTO settings VALUES ('operator_control',?)",(encoded(record).decode(),))
            if changed:
                import time
                history=db.execute("SELECT body FROM settings WHERE key='control_history'").fetchone()
                history=json.loads(history[0]) if history else []
                history.append({**record,'previous_controller':prior.get('controller','agent'),'source':'trusted_operator','unix':time.time()})
                db.execute("INSERT OR REPLACE INTO settings VALUES ('control_history',?)",(encoded(history[-200:]).decode(),))
        return {**record, 'changed':changed,'inflight_actions_recalled': False, 'device_resumed': False,
                'native_control_released':False,'native_control_status':'requires_fresh_status'}

    def import_plan(self, source):
        path = self.workspace.input_file(source)
        raw = path.read_bytes()
        if len(raw) > 2_000_000:
            raise WorkbenchError("INPUT_FORMAT", "输入文件超过2MB")
        batch = batch_shape(parse_json(raw))
        self.physical_check(batch)
        return self._store_plan(batch, raw, "operator", {"original_name": path.name})

    def _store_plan(self, batch, raw, source, extra):
        extra={**extra,'context_revision':self.store.setting('physical_context',{}).get('revision')}
        identity = sha256(raw).hexdigest()
        # Equal numerical input can be a new, intentional replicate with its
        # own parent/evidence. Human imports still retain content identity.
        plan_id = "plan-" + (digest({'raw_sha256':identity,'source':source,**extra}) if source=='agent' or extra['context_revision'] else identity)
        record = {"plan_id": plan_id, "source": source, "raw_sha256": identity,
                  "batch_sha256": digest(batch), "batch": batch, "sample_order": list(batch["空瓶字典"]), **extra}
        with self.store.transaction() as db:
            existing = db.execute("SELECT body FROM plans WHERE id=?", (plan_id,)).fetchone()
            if existing:
                prior = json.loads(existing["body"])
                if prior["source"] != source or any(prior.get(k) != v for k, v in extra.items() if k != "original_name"):
                    raise WorkbenchError("PLAN_PROVENANCE_CONFLICT", "同一原件已有其他来源，不能改写来源")
                record = prior
            else:
                db.execute("INSERT INTO plans VALUES (?,?)", (plan_id, encoded(record).decode()))
        directory = self.workspace.root / "plans" / plan_id
        atomic_bytes(directory / "original.json", raw)
        save(directory / "provenance.json", {k: v for k, v in record.items() if k != "batch"})
        return self._plan_summary(record)

    def _plan_summary(self, plan):
        return {k: plan[k] for k in ("plan_id", "source", "raw_sha256", "batch_sha256")} | {
            "samples": plan.get("sample_order", list(plan["batch"]["空瓶字典"])), "sample_count": len(plan["batch"]["空瓶字典"]),
            "started": False, "submitted": False, "scientific_review_required": False,
            "physical_check": self.physical_check(plan['batch'])}

    def inspect_plan(self, plan_id):
        plan = self.store.get("plans", plan_id)
        positions = plan['batch']['空瓶字典']
        plan['batch']['空瓶字典'] = {k: positions[k] for k in plan.get('sample_order', positions)}
        return {**self._plan_summary(plan), "batch": plan["batch"],
                "verified_changes": plan.get("verified_changes")}

    def authorize_campaign(self, **arguments):
        from .authorization import grant
        return grant(self, **arguments)

    def propose(self, parent_task_id, batch, reason, declared_changes=None):
        parent_record=self.store.get('tasks',parent_task_id)
        if (parent_record.get('invalidated_by_intervention') or parent_record.get('context_revision')!=self.store.setting('physical_context',{}).get('revision')):
            raise WorkbenchError('PARENT_CONTEXT_STALE','父任务属于变更前的现场，不能用旧数据生成当前样品方案')
        if not self.workspace.policy["allow_agent_plans"]:
            raise WorkbenchError("OUTSIDE_AUTHORIZATION", "工作区未授权 Agent 生成后续方案")
        parent = self.task_status(parent_task_id)
        if parent.get("stale") or parent["state"] != "completed":
            raise WorkbenchError("PARENT_NOT_COMPLETED", "后续规划需要已完成的父任务；新人工任务不受此条件限制")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 4000:
            raise WorkbenchError("PROPOSAL_REASON_REQUIRED", "请记录方案变化依据")
        batch = batch_shape(batch)
        parent_task = self.store.get('tasks', parent_task_id)
        if self.actor == 'agent':
            campaign = parent_task['campaign']
            scope = self.store.setting('authorization:'+campaign, {})
            with self.store.transaction() as db:
                validation.check_parent(parent_task, validation.latest(db, campaign),
                                        parent_task.get('analysis_id'), scope.get('autonomy'))
        changes = validation.verify_changes(parent_task['request']['batch'], batch, declared_changes,
                                             parent_task['request'].get('sample_order'), list(batch['空瓶字典']))
        self.physical_check(batch, self.store.get('plans', parent_task['plan_id'])['batch'])
        raw = json.dumps(batch, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode('utf8')
        return self._store_plan(batch, raw, "agent", {
            "parent_task_id": parent_task_id, "reason": reason,
            "verified_changes": changes, "parent_analysis_id": parent_task.get("analysis_id")})

    def start(self, plan_id, idempotency_key, campaign="main", *, single_run=None):
        self.guard_agent()
        if not isinstance(campaign, str) or not CAMPAIGN.fullmatch(campaign):
            raise WorkbenchError("INVALID_CAMPAIGN", "实验编号只允许字母、数字、下划线和短横线")
        authority=capture(self,campaign)
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 160:
            raise WorkbenchError("IDEMPOTENCY_KEY_REQUIRED", "提交必须带稳定的幂等键（1至160字符）")
        plan = self.store.get("plans", plan_id)
        physical_context=self.store.setting('physical_context',{})
        if self.actor=='agent' and plan.get('context_revision')!=physical_context.get('revision'):
            raise WorkbenchError('PLAN_CONTEXT_STALE','方案属于变更前现场，请使用交还核对后的新方案')
        parent = self.store.get('tasks', plan['parent_task_id']) if plan.get('parent_task_id') else None
        parent_batch = self.store.get('plans', parent['plan_id'])['batch'] if parent else None
        physical = self.physical_check(plan['batch'], parent_batch)
        original = native_path(self.workspace.root / "plans" / plan_id / "original.json")
        raw = original.read_bytes()
        if sha256(raw).hexdigest() != plan["raw_sha256"]:
            raise WorkbenchError("PLAN_CHANGED", "原件已变化，必须作为新方案导入")
        parsed = parse_json(raw)
        if (digest(plan["batch"]) != plan["batch_sha256"]
                or digest(parsed) != plan["batch_sha256"]
                or list(parsed["空瓶字典"]) != plan.get("sample_order", list(parsed["空瓶字典"]))):
            raise WorkbenchError("PLAN_CHANGED", "原件已变化，必须作为新方案导入")
        if plan["source"] == "agent" and not self.workspace.policy["allow_agent_plans"]:
            raise WorkbenchError("OUTSIDE_AUTHORIZATION", "后续方案执行尚未授权")
        health = self.connect()
        fingerprint = digest({"plan_id": plan_id, "campaign": campaign, "machine_id": health["machine_id"]})
        idem = health["machine_id"] + ":" + idempotency_key
        with self.store.transaction() as db:
            previous = db.execute("SELECT body,fingerprint FROM tasks WHERE idem=?", (idem,)).fetchone()
            if previous:
                if previous["fingerprint"] != fingerprint:
                    raise WorkbenchError("IDEMPOTENCY_CONFLICT", "同一提交键不能更换计划或实验编号")
                task = json.loads(previous["body"])
            else:
                if self.actor=='agent' and physical_context.get('required_next_plan_id') and plan_id!=physical_context['required_next_plan_id'] and not physical_context.get('first_task_id'):
                    raise WorkbenchError('HUMAN_PLAN_REQUIRED','人工已修改下一方案，不能沿用旧候选')
                if self.actor=='agent' and plan.get('intervention_id') and physical_context.get('first_task_id'):
                    raise WorkbenchError('INTERVENTION_ALREADY_STARTED','该人工变更已有执行任务，请查询原任务或用原提交键找回')
                if health.get("connected") is False:
                    raise WorkbenchError("MACHINE_NOT_READY", "目标执行端尚未就绪；可先诊断，不提交实验")
                if self.actor=='agent' and health.get('collaboration',{}).get('device_authority') in {'human','site_human','stopped'}:
                    raise WorkbenchError('OPERATOR_HAS_CONTROL','现场仍由人接管或停止锁存，未预占新实验任务')
                validation.check_reset(health)
                if single_run and (health["gui_session_id"] != single_run["gui_session_id"]
                                   or (single_run.get('cancelled') and single_run['cancelled'].is_set())
                                   or single_run["authority"] != authority):
                    raise WorkbenchError('AUTHORITY_CHANGED','提交前会话或控制权已变化，未提交实验')
                if self.actor == 'agent':
                    validation.check_ready(health)
                existing = [json.loads(row[0]) for row in db.execute("SELECT body FROM tasks")]
                if single_run:
                    from .contracts import TERMINAL
                    if any(row['state'] not in TERMINAL for row in existing):
                        raise WorkbenchError('MACHINE_BUSY','已有未结束的任务，未创建第二轮')
                same = [row for row in existing if row["campaign"] == campaign]
                from .authorization import enforce
                authorization_id = enforce(self, db, plan, campaign, same)
                policy_row = db.execute("SELECT body FROM settings WHERE key=?", ("campaign:" + campaign,)).fetchone()
                policy = json.loads(policy_row[0]) if policy_row else {"paused": False}
                if self.actor=='agent' and policy.get('finished'):
                    raise WorkbenchError('CAMPAIGN_COMPLETED','本次目标已结束；修改目标并明确新授权后才可继续新实验')
                single_successor=(physical_context.get('successor_only') and physical_context.get('required_next_plan_id')==plan_id
                                  and not physical_context.get('first_task_id') and plan.get('intervention_id'))
                if (self.actor=='agent' or plan["source"]=='agent') and policy.get("paused") and not single_successor:
                    raise WorkbenchError("AUTOMATION_PAUSED", "已停止后续自动提交；当前设备任务不受影响")
                if plan["source"] == "agent":
                    automated = [row for row in same if row["request"]["source"] == "agent"]
                    if authorization_id is None and len(automated) >= self.workspace.policy["max_tasks"]:
                        raise WorkbenchError("TASK_BUDGET_REACHED", "已达到Agent后续任务预算；人工明确任务不受此自动额度限制")
                    parent = next((row for row in same if row["task_id"] == plan["parent_task_id"]), None)
                    if parent is None:
                        raise WorkbenchError("PARENT_CAMPAIGN_MISMATCH", "后续任务必须属于父任务的实验编号")
                    scope_row=db.execute('SELECT body FROM settings WHERE key=?',('authorization:'+campaign,)).fetchone()
                    goal_scope=json.loads(scope_row[0]).get('autonomy') if scope_row else None
                    if self.actor == 'agent' and not plan.get('intervention_id'):
                        validation.check_parent(parent, max(same, key=lambda t: t['round']),
                                                plan.get('parent_analysis_id'), goal_scope)
                        validation.verify_changes(parent['request']['batch'], plan['batch'],
                                                  plan.get('verified_changes'), parent['request'].get('sample_order'),
                                                  plan.get('sample_order'))
                    if not goal_scope and any(row["request"].get("parent_task_id") == plan["parent_task_id"] for row in same):
                        raise WorkbenchError("FOLLOWUP_ALREADY_RESERVED", "父任务已有后续提交意图，请查询原任务")
                task_id = uuid4().hex
                request = {"protocol": "cv-machine/1", "task_id": task_id, "idempotency_key": idem,
                           "machine_id": health["machine_id"], "gui_session_id": health["gui_session_id"],
                           "plan_sha256": plan["batch_sha256"], "original_sha256": plan["raw_sha256"],
                           "batch": plan["batch"], "source": plan["source"], "parent_task_id": plan.get("parent_task_id")}
                request["sample_order"] = plan.get("sample_order", list(parse_json(original.read_bytes())["空瓶字典"]))
                task = {"task_id": task_id, "plan_id": plan_id, "campaign": campaign, "round": len(same) + 1,
                        "request": request, "state": "submission_pending", "analysis_status": "not_requested",
                        "physical_check": physical, "authorization_id": authorization_id}
                task.update(context_revision=physical_context.get('revision'),sample_context=physical_context.get('samples',{}))
                source_name = single_run['filename'] if single_run else plan.get('original_name')
                if not source_name and parent:
                    source_name = parent.get('input_filename')
                task.update(input_filename=source_name or 'plan.json', folder_name=folder_name(source_name,task_id),
                            auto_analyze=True)
                if single_run:
                    task.update(single_run=True, reset_mode=single_run['reset_mode'])
                db.execute("INSERT INTO tasks VALUES (?,?,?,?)", (task_id, idem, fingerprint, encoded(task).decode()))
                if physical_context.get('required_next_plan_id')==plan_id and not physical_context.get('first_task_id'):
                    physical_context['first_task_id']=task_id
                    db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('physical_context',encoded(physical_context).decode()))
        with exclusive_file(task_dir(self.workspace.root,task) / ".submit.lock"):
            return self._submit_reserved(task, original,authority,(single_run or {}).get('cancelled'))

    def task_directory(self, task_id):
        return task_dir(self.workspace.root,self.store.get('tasks',task_id))

    def _submit_reserved(self, task, original,authority=None,cancelled=None):
        self.guard_agent()
        save(task_dir(self.workspace.root,task) / "request.json", task["request"])
        try:
            try:
                status = self.machine.status(task["task_id"])
            except WorkbenchError as exc:
                if exc.code != "TASK_ABSENT": raise
                self.guard_agent()
                self.machine.stage(task["task_id"], {"original.json": original,
                    "request.json": task_dir(self.workspace.root,task) / "request.json"})
                self.guard_agent()
                self.physical_check(task['request']['batch'])
                if self.actor=='agent' and self.store.setting('campaign:'+task['campaign'],{}).get('paused'):
                    context=self.store.setting('physical_context',{})
                    if not (context.get('successor_only') and context.get('required_next_plan_id')==task['plan_id'] and context.get('first_task_id')==task['task_id']):
                        raise WorkbenchError('AUTOMATION_PAUSED','人员在提交期间暂停了本次自主推进，未向执行端提交')
                if self.actor=='agent' and task.get('authorization_id'):
                    current=self.store.setting('authorization:'+task['campaign'],{})
                    if current.get('authorization_id')!=task['authorization_id']:
                        raise WorkbenchError('CAMPAIGN_AUTHORIZATION_CHANGED','提交期间授权已改变，未向执行端提交任务')
                if self.actor == 'agent':
                    fresh = self.connect()
                    if fresh['gui_session_id'] != task['request']['gui_session_id']:
                        raise WorkbenchError('SESSION_CHANGED','会话已改变，保留原任务核对，不重新提交')
                    validation.check_ready(fresh)
                require_current(self,authority)
                if cancelled and cancelled.is_set():
                    raise WorkbenchError('AUTHORITY_CHANGED','准备期间已取消，未发送开始请求。')
                status = self.machine.submit(task["request"])
            self._update_status(task["task_id"], status)
        except (OSError, WorkbenchError) as exc:
            # Persisted intent stays bound to its original ID, even if the submission response was lost.
            raise WorkbenchError("SUBMISSION_UNCONFIRMED", "提交尚未确认，请用原幂等键或任务编号查询，不要新建任务重试",
                                 task_id=task["task_id"], cause=getattr(exc, "code", type(exc).__name__)) from exc
        return self.task_status(task["task_id"])

    def _update_status(self, task_id, status):
        if status.get("task_id") != task_id or status.get("machine_id") != self.workspace.machine["machine_id"]:
            raise WorkbenchError("TASK_IDENTITY_MISMATCH", "状态不属于当前任务或机器")
        with self.store.transaction() as db:
            row = db.execute("SELECT body FROM tasks WHERE id=?", (task_id,)).fetchone()
            if row is None: raise WorkbenchError("NOT_FOUND", "任务未在本地登记")
            task = json.loads(row[0])
            if status.get("state_version", 0) >= task.get("remote", {}).get("state_version", -1):
                task.update(state=status["state"], remote=status)
                db.execute("UPDATE tasks SET body=? WHERE id=?", (encoded(task).decode(), task_id))

    def task_status(self, task_id):
        task = self.store.get("tasks", task_id)
        try:
            self.connect()
            self._update_status(task_id, self.machine.status(task_id))
            task = self.store.get("tasks", task_id)
            return {**task.get("remote", {}), "task_id": task_id, "campaign": task["campaign"], "round": task["round"],
                    "state": task["state"], "analysis_status": task.get("analysis_status"), "stale": False}
        except (OSError, WorkbenchError) as exc:
            if isinstance(exc, WorkbenchError) and exc.code not in {"TASK_ABSENT", "TRANSPORT_NOT_CONFIGURED", "TRANSPORT_ERROR"}:
                raise
            return {**task.get("remote", {}), "task_id": task_id, "state": task["state"], "stale": True,
                    "reason": "连接或提交状态待确认，未推断设备已停止", "error_code": getattr(exc, "code", "TRANSPORT_ERROR")}

    def control(self, task_id, action, expected_version=None):
        self.guard_agent()
        if action not in {"pause", "resume", "cancel", "stop"}:
            raise WorkbenchError("CONTROL_UNSUPPORTED", "未定义的任务控制操作")
        task=self.store.get("tasks", task_id)
        authority=capture(self,task['campaign'])
        self.connect()
        safe_recovery=False
        if action=='resume':
            current=self.task_status(task_id)
            if current.get('artifact_retry_only'):
                raise WorkbenchError('ARTIFACT_REPAIR_REQUIRED','原执行已经完成，只需修复或补传文件，没有设备任务可恢复')
        if self.actor=='agent' and action=='resume':
            if current.get('pending_control')=='resume':raise WorkbenchError('CONTROL_PENDING','原恢复请求仍在确认中，不重复发送')
            version=current.get('state_version')
            if expected_version is not None and expected_version!=version:raise WorkbenchError('STATE_CONFLICT','原任务状态已改变，请查询原任务')
            explicit=self.store.setting('resume_grant:'+task_id,{})
            if (explicit.get('state_version')==version and not current.get('stale')
                    and explicit.get('authority')==authority_snapshot(self,task['campaign'])):
                self.store.set_setting('resume_grant:'+task_id,{})
            else:
                from .autonomy import recovery_scope
                scope=recovery_scope(self,task,current)
                with self.store.transaction() as db:
                    row=db.execute('SELECT body FROM settings WHERE key=?',('recovery:'+task_id,)).fetchone()
                    used=json.loads(row[0]) if row else {}
                    if used.get('state_version')==version:
                        raise WorkbenchError('CONTROL_PENDING','同一暂停版本已有恢复意图，请查询原任务')
                    if used.get('attempts',0)>=scope['autonomy']['max_recovery_attempts']:
                        raise WorkbenchError('RECOVERY_BUDGET_REACHED','本任务自动恢复次数已用完，保留原任务等待处理')
                    used={'attempts':used.get('attempts',0)+1,'state_version':version,'authorization_id':scope['authorization_id']}
                    db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('recovery:'+task_id,encoded(used).decode()))
                safe_recovery=True
            expected_version=version
        self.guard_agent()
        if safe_recovery and self.store.setting('campaign:'+task['campaign'],{}).get('paused'):
            raise WorkbenchError('AUTOMATION_PAUSED','人员已暂停自主推进，不发送恢复请求')
        require_current(self,authority)
        status = (self.machine.control(task_id,action,expected_version,require_safe_recovery=True) if safe_recovery
                  else self.machine.control(task_id, action, expected_version))
        self._update_status(task_id, status)
        return self.task_status(task_id)

    def pause_automation(self, campaign, paused,outcome=None,task_id=None,reason=None):
        self.guard_agent()
        if not isinstance(campaign, str) or not CAMPAIGN.fullmatch(campaign) or type(paused) is not bool:
            raise WorkbenchError("INVALID_POLICY", "请指定实验编号与布尔暂停状态")
        if outcome is not None:
            if not paused or outcome not in {'objective_reached','budget_exhausted','not_achievable','operator_stopped','analysis_unusable'} or not isinstance(reason,str) or not reason.strip():
                raise WorkbenchError('INVALID_POLICY','结束目标需明确结束原因，并停止后续派发')
            task=self.store.get('tasks',task_id)
            if task['campaign']!=campaign:raise WorkbenchError('PARENT_CAMPAIGN_MISMATCH','结束依据必须属于同一实验目标')
            if outcome=='objective_reached' and (task['state']!='completed' or task.get('analysis_status') not in {'completed','needs_review'}):
                raise WorkbenchError('ANALYSIS_REQUIRED','没有该目标的已完成分析，不能登记已达到目标')
        with self.store.transaction() as db:
            def setting(key):
                row=db.execute('SELECT body FROM settings WHERE key=?',(key,)).fetchone()
                return json.loads(row[0]) if row else {}
            prior=setting('campaign:'+campaign);scope=setting('authorization:'+campaign)
            if self.actor=='agent' and setting('operator_control').get('controller')=='human':
                raise WorkbenchError('OPERATOR_HAS_CONTROL','人工已接管，不能改变设备或目标权限')
            if prior.get('finished') and outcome is not None:
                if (prior.get('outcome'),prior.get('task_id'),prior.get('reason')) != (outcome,task_id,reason):
                    raise WorkbenchError('CAMPAIGN_COMPLETED','目标已有结束记录，不能通过重复提交改写原结论')
                return {"campaign":campaign,"future_agent_submissions_paused":True,"current_experiment_changed":False,**prior}
            if outcome is not None:
                current = validation.latest(db, campaign)
                if not current or current['task_id'] != task_id:
                    raise WorkbenchError('INVALID_CLOSURE', '结案必须使用本目标的最新任务')
                if outcome == 'objective_reached':
                    if current.get('invalidated_by_intervention') or current.get('analysis_status') not in {'completed','needs_review'}:
                        raise WorkbenchError('ANALYSIS_REQUIRED', '当前分析已失效，请重新核对原任务')
                    if self.actor == 'agent' and scope.get('autonomy') and current.get('duplicate_samples'):
                        raise WorkbenchError('DUPLICATE_SAMPLE', '原始曲线重复，不能自主登记达标')
                    if self.actor == 'agent' and current.get('analysis_status') == 'needs_review':
                        raise WorkbenchError('ANALYSIS_REQUIRED', '分析待复核，不能自主登记达标')
            if prior.get('finished') and not paused:
                if self.actor!='operator' or scope.get('authorization_id')==prior.get('completion_authorization_id'):
                    raise WorkbenchError('CAMPAIGN_COMPLETED','本次目标已经结束；旧授权不会自动重新开始，需要明确新目标/授权')
            human_pause=prior.get('paused') and prior.get('paused_by')!='agent'
            if self.actor=='agent' and not paused and human_pause:
                raise WorkbenchError('OPERATOR_ONLY','人员已暂停本次自主实验，只有人员能重新允许推进')
            owner=prior.get('paused_by','operator') if self.actor=='agent' and paused and human_pause else self.actor
            record={'paused':paused,'paused_by':owner,'finished':prior.get('finished',False) if paused else False,'change_id':uuid4().hex}
            if prior.get('finished') and paused:record={**prior,**record}
            if outcome is not None:
                record.update(finished=True,outcome=outcome,task_id=task_id,reason=reason,completion_authorization_id=scope.get('authorization_id'))
            if {k:v for k,v in prior.items() if k!='change_id'}=={k:v for k,v in record.items() if k!='change_id'}:
                record=prior
            db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('campaign:'+campaign,encoded(record).decode()))
        return {"campaign": campaign, "future_agent_submissions_paused": paused, "current_experiment_changed": False,**record}

    def operator_automation(self,paused):
        if self.actor!='operator':raise WorkbenchError('OPERATOR_ONLY','只有人员终端能改变整体自主推进意图')
        with self.store.transaction() as db:
            campaigns={row[0][len('authorization:'):] for row in db.execute("SELECT key FROM settings WHERE key LIKE 'authorization:%'")}
            campaigns.update(json.loads(row[0])['campaign'] for row in db.execute('SELECT body FROM tasks'))
        skipped=[]
        for campaign in campaigns:
            if not paused and self.store.setting('campaign:'+campaign,{}).get('finished'):skipped.append(campaign);continue
            self.pause_automation(campaign,paused)
        self.store.set_setting('pi_auto_events_enabled',not paused)
        return {'paused':paused,'campaigns':sorted(campaigns-set(skipped)),'finished_campaigns_preserved':skipped,'current_experiment_changed':False}

    def sync_events(self):
        health = self.connect()
        cursor_key = "cursor:" + health["store_id"]
        cursor = self.store.setting(cursor_key, 0)
        reply = self.machine.events(cursor)
        if reply.get("store_id") != health["store_id"] or reply.get("machine_id") != health["machine_id"]:
            raise WorkbenchError("EVENT_IDENTITY_MISMATCH", "事件源身份与当前执行库不一致")
        events = reply["events"]
        if type(reply["next_cursor"]) is not int or reply["next_cursor"] < cursor:
            raise WorkbenchError("EVENT_CURSOR_INVALID", "事件游标回退")
        with self.store.transaction() as db:
            last = cursor
            for event in events:
                if type(event.get("sequence")) is not int or event["sequence"] <= last:
                    raise WorkbenchError("EVENT_CURSOR_INVALID", "事件顺序不合法")
                last = event["sequence"]
                if event.get("machine_id") != health["machine_id"]:
                    raise WorkbenchError("EVENT_IDENTITY_MISMATCH", "事件机器身份不一致")
                if not db.execute("SELECT 1 FROM tasks WHERE id=?", (event["task_id"],)).fetchone():
                    continue  # Do not turn unrelated remote work into instructions for this workspace.
                previous = db.execute("SELECT body FROM events WHERE event_id=?", (event["event_id"],)).fetchone()
                body = encoded(event).decode()
                if previous and previous[0] != body:
                    raise WorkbenchError("EVENT_CONFLICT", "同一事件身份对应不同内容")
                db.execute("INSERT OR IGNORE INTO events(event_id,body) VALUES (?,?)", (event["event_id"], body))
            if last > reply["next_cursor"]:
                raise WorkbenchError("EVENT_CURSOR_INVALID", "游标未覆盖事件")
            prior=db.execute('SELECT body FROM settings WHERE key=?',(cursor_key,)).fetchone()
            next_cursor=max(reply['next_cursor'],json.loads(prior[0]) if prior else 0)
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (cursor_key, str(next_cursor)))
        return {"synced": len(events), "remote_cursor": reply["next_cursor"]}

    def events(self, after=0):
        if type(after) is not int or after < 0:
            raise WorkbenchError("INVALID_CURSOR", "事件游标必须为非负整数")
        self.sync_events()
        events = self.store.events(after)
        return {"events": events, "next_cursor": events[-1]["local_cursor"] if events else after}

    def _manifest(self, task_id):
        task = self.store.get("tasks", task_id)
        self.connect()
        value = self.machine.manifest(task_id)
        if not isinstance(value, dict):
            raise WorkbenchError("INVALID_MANIFEST", "执行端没有返回文件清单对象")
        if (value.get("task_id") != task_id or value.get("machine_id") != self.workspace.machine["machine_id"]
                or value.get("plan_sha256") != task["request"]["plan_sha256"] or value.get("sealed") is not True):
            raise WorkbenchError("MANIFEST_IDENTITY_MISMATCH", "文件清单未封存或不属于当前任务")
        rows = value.get("artifacts")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
            raise WorkbenchError("INVALID_MANIFEST", "文件清单数量不合法")
        identifiers, paths = set(), set()
        for row in rows:
            if (not isinstance(row, dict) or not isinstance(row.get("artifact_id"), str)
                    or not row["artifact_id"] or row["artifact_id"] in identifiers
                    or not isinstance(row.get("role"), str) or not row["role"]
                    or not isinstance(row.get("path"), str) or not row["path"]
                    or not isinstance(row.get("sha256"), str) or type(row.get("size")) is not int
                    or not 0 <= row["size"] <= self.workspace.max_artifact_bytes
                    or not re.fullmatch(r"[0-9a-f]{64}", row.get("sha256", ""))):
                raise WorkbenchError("INVALID_MANIFEST", "文件身份、大小或哈希不合法")
            target = confined(task_dir(self.workspace.root,task) / "download", row["path"])
            if target in paths or target.with_name(target.name+".part") in paths:
                raise WorkbenchError("INVALID_MANIFEST", "清单中的文件或临时下载路径重复")
            identifiers.add(row["artifact_id"])
            paths.update((target,target.with_name(target.name+".part")))
        target = self.task_directory(task_id) / "manifest.json"
        if target.exists() and load(target) != value:
            raise WorkbenchError("MANIFEST_CHANGED", "已封存文件清单发生变化")
        save(target, value)
        return value

    def artifacts(self, task_id):
        return self._manifest(task_id)

    def fetch(self, task_id, artifact_ids=None):
        self.store.get("tasks", task_id)
        with exclusive_file(self.task_directory(task_id) / ".fetch.lock"):
            return self._fetch_locked(task_id, artifact_ids)

    def _fetch_locked(self, task_id, artifact_ids):
        manifest = self._manifest(task_id)
        download = self.task_directory(task_id) / "download"
        if artifact_ids is not None and (not isinstance(artifact_ids, list) or not all(isinstance(v, str) for v in artifact_ids)):
            raise WorkbenchError("INVALID_ARTIFACT", "请选择清单中的文件引用列表")
        selected = set(artifact_ids) if artifact_ids is not None else {
            row["artifact_id"] for row in manifest["artifacts"] if row["role"] in {"sample", "reference", "execution", "receipt"}}
        if selected - {row["artifact_id"] for row in manifest["artifacts"]}:
            raise WorkbenchError("ARTIFACT_NOT_FOUND", "存在不属于当前任务的文件引用")
        results = []
        for row in manifest["artifacts"]:
            if row["artifact_id"] not in selected: continue
            path = confined(download, row["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists() or path.stat().st_size != row["size"] or sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                partial = confined(download, row["path"] + ".part")
                self.machine.fetch(task_id, row["artifact_id"], partial)
                if partial.stat().st_size != row["size"] or sha256(partial.read_bytes()).hexdigest() != row["sha256"]:
                    raise WorkbenchError("ARTIFACT_CHECKSUM_MISMATCH", "文件校验失败；只重传文件，不重新执行实验", artifact_id=row["artifact_id"])
                partial.replace(path)
            results.append({"artifact_id": row["artifact_id"], "local_ref": str(path), "hash_verified": True})
        if artifact_ids is None:
            # Persist the identity of the verified transfer, not a path supplied by a caller.
            self.store.set_setting('sealed_download:'+task_id,digest(manifest))
        return {"task_id": task_id, "files": results, "evidence": manifest.get("evidence")}

    def _verified_local_download(self,task):
        if task['state']!='completed':return False
        tid=task['task_id']
        stamp=self.store.setting('sealed_download:'+tid)
        if not stamp:return False
        folder=task_dir(self.workspace.root,task)
        try:
            manifest=load(folder/'manifest.json')
            if digest(manifest)!=stamp or manifest.get('task_id')!=tid:return False
            for item in manifest['artifacts']:
                if item['role'] not in {'sample','reference','execution','receipt'}:continue
                path=confined(folder/'download',item['path'])
                if path.stat().st_size!=item['size'] or sha256(path.read_bytes()).hexdigest()!=item['sha256']:
                    return False
            return True
        except (OSError,WorkbenchError):return False

    def analyze(self, task_id):
        self.store.get("tasks", task_id)
        with exclusive_file(self.task_directory(task_id) / ".analysis.lock", timeout=125):
            return self._analyze_locked(task_id)

    def _analyze_locked(self, task_id, *, automatic=False):
        current=self.store.get('tasks',task_id)
        if current.get('invalidated_by_intervention'):
            raise WorkbenchError('RESULT_CONTEXT_INVALIDATED','本轮测量中途现场已变更，旧数据保留审计，不能当作新条件的分析依据')
        local=automatic and self._verified_local_download(current)
        if not local:
            status = self.task_status(task_id)
            if status.get("stale") or status["state"] != "completed":
                raise WorkbenchError("RESULT_NOT_READY", "先确认当前任务已完成，再进行分析")
        try:
            return self._analyze_ready(task_id,local=local)
        except (WorkbenchError,OSError,ValueError,KeyError,TypeError) as exc:
            error=exc if isinstance(exc,WorkbenchError) else WorkbenchError('ANALYSIS_LOCAL_FAILED','本地分析或结果写入失败；原实验不重做',error_type=type(exc).__name__)
            with self.store.transaction() as db:
                task=json.loads(db.execute('SELECT body FROM tasks WHERE id=?',(task_id,)).fetchone()[0])
                task.update(analysis_status='failed',analysis_error={'code':error.code,'message':str(error),
                    'retryable':error.code not in {'MANIFEST_CHANGED','MANIFEST_IDENTITY_MISMATCH','RESULT_IDENTITY_MISMATCH','PARAMETER_MISMATCH','RECEIPT_MISMATCH'},'device_reexecution_required':False})
                if task.get('invalidated_by_intervention'):task['analysis_status']='invalidated'
                db.execute('UPDATE tasks SET body=? WHERE id=?',(encoded(task).decode(),task_id))
            if task.get('invalidated_by_intervention'):
                from .interventions import invalidate_files
                invalidate_files(self,task_id,task['invalidated_by_intervention'])
            if error is exc:raise
            raise error from exc

    def _analyze_ready(self,task_id,*,local=False):
        if not local:self.fetch(task_id)
        folder = self.task_directory(task_id)
        manifest = load(folder / 'manifest.json')
        attachments = [row['artifact_id'] for row in manifest['artifacts']
                       if row['role'] == 'native_log'
                       and str(row.get('original_filename', '')).endswith('固体加粉参数.csv')]
        if attachments and not local:
            try:
                self.fetch(task_id, attachments)
            except (OSError, WorkbenchError) as exc:
                # Optional records cannot substitute for either measured curve.
                # Keep identity/manifest changes fatal, even during a second fetch.
                if isinstance(exc, WorkbenchError) and exc.code not in {
                        'TRANSPORT_ERROR', 'ARTIFACT_NOT_FOUND', 'ARTIFACT_CHECKSUM_MISMATCH'}:
                    raise
        # Recover the human-facing files from the worker's task-bound snapshot.
        # Never trust a report path or numerical results from an editable view.
        policy=load(self.workspace.config_path.parent/'analysis-policy.json')
        result=load(folder/'download/results.json')
        identity=digest({'result':result,'policy':policy})
        directory=native_path(self.workspace.root/'analysis'/task_id/identity)
        task=self.store.get('tasks',task_id)
        hashes = validation.verify_result(task, manifest, result,
                                          load(folder/'download/receipt.json'))
        if task.get('analysis_id')==identity and task.get('worker_summary_sha256'):
            try:
                cached=load(directory/'summary.json')
                verified=(isinstance(cached,dict) and cached.get('task_id')==task_id
                          and cached.get('analysis_id')==identity
                          and cached.get('analysis_status') in {'completed','needs_review'}
                          and digest(cached)==task['worker_summary_sha256']
                          and cached.get('report_sha256')==digest(load(directory/'report.json')))
            except (FileNotFoundError,WorkbenchError,ValueError):
                verified=False
            if verified:
                from .result_bundle import publish
                cached=validation.annotate_duplicates(self.store,task,hashes,cached)
                cached=publish(self.workspace,task,{**cached,'report_ref':str(directory/'report.json')})
                return self._record_analysis_summary(task_id,cached,task['worker_summary_sha256'])
        with self.store.transaction() as db:
            task=json.loads(db.execute('SELECT body FROM tasks WHERE id=?',(task_id,)).fetchone()[0])
            task.update(analysis_status='running',analysis_attempts=task.get('analysis_attempts',0)+1);task.pop('analysis_error',None)
            db.execute('UPDATE tasks SET body=? WHERE id=?',(encoded(task).decode(),task_id))
        from .progress import emit
        emit(self.workspace.root, '结果已就绪，正在运行本机v9分析：'+task_id)
        from .analysis import run_isolated
        summary = run_isolated(self.workspace, self.store.get("tasks", task_id))
        worker_hash=digest(summary)
        summary = validation.annotate_duplicates(self.store,task,hashes,summary)
        from .result_bundle import publish
        summary = publish(self.workspace,self.store.get('tasks',task_id),summary)
        emit(self.workspace.root, '本机v9分析已返回：'+summary['analysis_status'])
        return self._record_analysis_summary(task_id,summary,worker_hash)

    def _record_analysis_summary(self,task_id,summary,worker_hash):
        provenance=self.store.get('tasks',task_id)
        summary={**summary,'context_revision':provenance.get('context_revision'),'sample_context':provenance.get('sample_context',{}),
                 'historical_context':provenance.get('context_revision')!=self.store.setting('physical_context',{}).get('revision')}
        from .storage import save
        save(self.task_directory(task_id)/'analysis-summary.json',summary)
        with self.store.transaction() as db:
            task = json.loads(db.execute("SELECT body FROM tasks WHERE id=?", (task_id,)).fetchone()[0])
            if task.get('invalidated_by_intervention'):
                raise WorkbenchError('RESULT_CONTEXT_INVALIDATED','分析落盘前现场已变更，不能恢复旧结果的有效状态')
            task.update(analysis_status=summary["analysis_status"], analysis_id=summary["analysis_id"],worker_summary_sha256=worker_hash,
                        sample_hashes=summary['sample_hashes'], duplicate_samples=summary['duplicate_samples'])
            task.pop('analysis_error',None)
            db.execute("UPDATE tasks SET body=? WHERE id=?", (encoded(task).decode(), task_id))
        return summary
