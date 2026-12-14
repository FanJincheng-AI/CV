"""No network or physical equipment. Exercise the real local simulation and verifier."""
import json
from dataclasses import replace
from pathlib import Path
from queue import Queue
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent/'guarded'))
from auto import drive, observation, turn, await_completion
from auto_server import ADJUST, CATALOG, dispatch, provision
from gate import Gate, records
from lab import RUNS, GOAL, Workspace, WorkbenchError, initialize, prepare, start_worker, check_workspace
from verify import verify_autonomous


class Autonomous(unittest.TestCase):
    def setup_session(self, scene='hit_second'):
        RUNS.mkdir(parents=True, exist_ok=True)
        tmp = TemporaryDirectory(dir=RUNS)
        self.addCleanup(tmp.cleanup)
        ws = Workspace.open(initialize(Path(tmp.name)/'work'))
        self.machine = prepare(ws, scene)
        self.gate = Gate(ws)
        worker = start_worker(self.machine)
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.machine.shutdown_runner)
        self.plan = provision(self.gate)
        self.assertTrue(dispatch(self.gate, 'cv_application_status', {})['ok'])

    def test_local_scope_only(self):
        self.setup_session()
        ws = self.gate.ws
        for machine in ({**ws.machine, 'transport': 'ssh'}, {**ws.machine, 'kind': 'real'}):
            with self.assertRaises(WorkbenchError):
                check_workspace(replace(ws, machine=machine))
        with self.assertRaises(WorkbenchError):
            provision(self.gate)
        for name in ('cv_application_connect', 'cv_campaign_authorize', 'cv_experiment_control'):
            self.assertNotIn(name, CATALOG)
            self.assertFalse(dispatch(self.gate, name, {})['ok'])
        self.assertFalse(dispatch(self.gate, 'cv_device_invoke', {'operation': 'other'})['ok'])
        self.assertEqual(records(self.gate.w), [])

    def test_reset_failure_blocks_new_actions(self):
        self.setup_session('reset_failure')
        reset = dispatch(self.gate, 'cv_device_invoke', {'operation': 'startup.reset'})
        self.assertEqual(reset['code'], 'RESET_FAILED')
        with self.assertRaises(WorkbenchError):
            observation(self.gate)
        self.assertFalse(dispatch(self.gate, 'cv_experiment_start',
                                  dict(plan_id=self.plan, idempotency_key='fail'))['ok'])
        self.assertFalse(records(self.gate.w))

    def test_machine_error_ends_without_retry(self):
        self.setup_session('machine_error')
        self.assertTrue(dispatch(self.gate, 'cv_device_invoke', {'operation': 'startup.reset'})['ok'])
        self.assertTrue(dispatch(self.gate, 'cv_plan_inspect', {'plan_id': self.plan})['ok'])
        self.assertTrue(dispatch(self.gate, 'cv_experiment_start',
                                 dict(plan_id=self.plan, idempotency_key='once'))['ok'])
        with self.assertRaises(WorkbenchError) as error:
            await_completion(self.gate, time.monotonic()+10)
        self.assertEqual(error.exception.code, 'TASK_HOLD')
        self.assertEqual(len(records(self.gate.w)), 1)
        self.assertFalse(self.gate.read()['evidence'])

    def test_no_answer_to_unexpected_request(self):
        client = SimpleNamespace(events=Queue(), request=lambda *a: {'turn': {'id':'t'}})
        client.events.put({'id':1, 'method':'mcpServer/elicitation/request'})
        with self.assertRaises(WorkbenchError) as error:
            turn(client, 'thread', GOAL, time.monotonic()+1, lambda *a,**kw:None, None)
        self.assertEqual(error.exception.code, 'INTERACTION')

    def test_failed_reset_ends_the_current_turn_immediately(self):
        client = SimpleNamespace(events=Queue(), request=lambda *a: {'turn':{'id':'t'}})
        client.events.put({'method':'item/completed', 'params':{'item':{
            'type':'mcpToolCall', 'tool':'cv_device_invoke', 'status':'failed'}}})
        gate = SimpleNamespace(read=lambda: {'held':'RESET_FAILED'})
        with self.assertRaises(WorkbenchError) as error:
            turn(client, 'thread', GOAL, time.monotonic()+1, lambda *a,**kw:None, gate)
        self.assertEqual(error.exception.code, 'SIM_HOLD')

    def test_text_does_not_count_as_progress(self):
        self.setup_session()
        client = SimpleNamespace(initialize=lambda:None, request=lambda *a:{'thread':{'id':'t'}})
        with patch('auto.cv_tools_ready', return_value={'tools':CATALOG}), patch('auto.turn') as model:
            with self.assertRaises(WorkbenchError) as error:
                drive(client, self.gate.root, self.gate, lambda *a,**kw:None)
            self.assertEqual(error.exception.code, 'STALLED')
            self.assertEqual(model.call_count, 4)
            self.assertEqual(model.call_args_list[0].args[2], GOAL)
        self.assertFalse(records(self.gate.w))

    def test_audit_checks_actual_agent_change_and_no_operator_input(self):
        trace = [dict(event='goal', text=GOAL), dict(event='call', name=ADJUST,
                 args=dict(parent_task_id='t', changes={'扫描速率': .01})),
                 dict(event='observation', closed='budget_exhausted')]
        args = dict(parent_task_id='t', reason=json.dumps({'changes':{'扫描速率':{'value':.01}}}))
        actions = [dict(name='cv_plan_import',ok=True),dict(name='cv_plan_propose',ok=True,args=args)]
        verify_autonomous(trace, actions, dict(prompt=GOAL))
        for bad in (trace[:1]+trace[2:], trace[:1]+[dict(event='operator')]+trace[1:]):
            with self.assertRaises(ValueError):
                verify_autonomous(bad, actions, dict(prompt=GOAL))
        trace[1]['args']['changes']['扫描速率'] = .02
        with self.assertRaises(ValueError):
            verify_autonomous(trace, actions, dict(prompt=GOAL))


if __name__ == '__main__':
    unittest.main()
