"""Run with python -B cv_agent_tests/test_unattended.py. No model or instrument."""
import unittest
from copy import deepcopy
from queue import Queue
from types import SimpleNamespace
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

import trial
import local_cv
from cv_workbench.pi import host
from policy import GOAL
from verify import verify_unattended


class UnattendedChecks(unittest.TestCase):
    def test_rewritten_objective_does_not_open_a_second_approval(self):
        from guarded.lab import approval
        args = approval("plan-a", "demo")
        record = dict(args, allowed_changes=[], full_redesign=False, deadline_unix=900)
        settings = {"authorization:demo": deepcopy(record)}
        store = SimpleNamespace(setting=settings.get)
        sent = []
        client = SimpleNamespace(events=Queue(), _send=sent.append)
        events = local_cv.LocalEvents(client, store, "thread")
        modified = deepcopy(args)
        modified["autonomy"]["objective"] = "继续在授权参数范围内寻找左1-1峰差<=100mV条件"

        def request(scope):
            return {"id": 1, "method": "mcpServer/elicitation/request", "params": {
                "threadId": "thread", "serverName": "cv", "_meta": {"codex_approval_kind": "mcp_tool_call",
                "tool_name": "cv_campaign_authorize", "tool_params": scope}}}

        with patch("local_cv.time.time", return_value=70), redirect_stderr(StringIO()) as log:
            for item in (request(args), request(modified), {"method": "turn/completed"}):
                events.put(item)
            self.assertEqual(events.get_nowait(), request(args))
            self.assertEqual(events.get_nowait()["method"], "turn/completed")
            self.assertEqual(len(sent), 1)
            self.assertIn("ACTIVE_GRANT_LOCKED", sent[0]["error"]["message"])
            self.assertIn("无人工答复", log.getvalue())
            self.assertNotIn("result", sent[0])
            self.assertEqual(settings["authorization:demo"], record)
            self.assertEqual(record["autonomy"]["objective"], GOAL)
            self.assertFalse(local_cv.repeated_scope(store, dict(modified, max_rounds=4)))
            self.assertFalse(local_cv.repeated_scope(store, dict(modified, campaign="other")))
            settings["operator_control"] = {"controller": "human"}
            self.assertFalse(local_cv.repeated_scope(store, modified))
            settings.pop("operator_control")
        with patch("local_cv.time.time", return_value=950):
            self.assertFalse(local_cv.repeated_scope(store, modified))
            # A round-only grant has no time deadline.
            settings["authorization:demo"].pop("deadline_unix")
            self.assertTrue(local_cv.repeated_scope(store, modified))

    def test_only_one_valid_grant(self):
        grant = trial.InitialGrant()
        scope = ("cv_campaign_authorize", {"campaign": "demo"})
        with patch.object(trial, "may_grant", return_value=(True, "in_scope")) as validate:
            self.assertFalse(grant.confirm(None, None, None)[0])
            self.assertTrue(grant.confirm(scope, None, None)[0])
            for request in (scope, None, ("cv_experiment_start", {}), ("cv_campaign_authorize", {})):
                self.assertFalse(grant.confirm(request, None, None)[0])
            validate.assert_called_once_with(None, scope[1], None)

    def test_invalid_initial_scope(self):
        with patch.object(trial, "may_grant", return_value=(False, "invalid")):
            grant = trial.InitialGrant()
            self.assertEqual(grant.confirm(("cv_campaign_authorize", {}), None, None), (False, "invalid"))
            self.assertFalse(grant.used)

    def test_trace_requires_unassisted_completion(self):
        def tool(name):
            return dict(event="tool", name=name, ok=True)
        approval = dict(event="operator", request="cv_campaign_authorize", accepted=True)
        trace = [approval, tool("cv_campaign_authorize"), tool("cv_experiment_start"),
                 dict(event="host_exit", reason="registered"), dict(event="end", grants=1)]
        verify_unattended(trace)
        invalid = [trace[1:], [trace[1], approval, *trace[2:]], trace[:-1]]
        for event in (approval, dict(event="operator_needed"), dict(event="read_request"),
                      dict(event="other_action"), tool("cv_campaign_authorize")):
            invalid.append(trace[:3] + [event] + trace[3:])
        for case in invalid:
            with self.subTest(trace=case), self.assertRaises(ValueError):
                verify_unattended(case)

    def test_local_chat_uses_restricted_toolset_on_start_and_resume(self):
        class FakeClient:
            def __init__(self, command):
                self.command = command

            def request(self, method, params=None, **kwargs):
                return params

        def run(args):
            self.assertEqual(args, ["chat", "--auto-events"])
            client = host.CodexClient(["codex", "app-server"])
            self.assertEqual(client.command, ["codex", "--disable", "shell_tool", "app-server"])
            for method in ("thread/start", "thread/resume"):
                params = client.request(method, {"cwd": "example"})
                self.assertEqual(params, dict(cwd="example", sandbox="read-only", approvalPolicy="on-request"))
            self.assertEqual(client.request("turn/start", {"input": ["goal"]}), {"input": ["goal"]})
            raise RuntimeError("simulated exit")

        with patch.object(host, "CodexClient", FakeClient):
            with self.assertRaisesRegex(RuntimeError, "simulated exit"):
                local_cv.run_simulated_chat(run, [])
            self.assertIs(host.CodexClient, FakeClient)


if __name__ == "__main__":
    unittest.main()
