"""Offline regression checks. Uses CV's authorization and storage implementation."""
import os
import sys
import json
from pathlib import Path
import tempfile
import unittest
import shlex
from policy import CV, BASE, sha, may_grant, read_access

sys.path.insert(0,str(CV))
from cv_workbench.workspace import initialize
from cv_workbench.service import Workbench
from cv_workbench.errors import WorkbenchError

class OperatorChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(self.tmp.cleanup)
        self.where = Path(self.tmp.name) / "sim"
        self.work = Workbench(initialize(self.where))
        self.file = self.where / "inputs/synthetic-first-batch.json"
        self.digest = sha(self.file)
        self.plan = self.work.import_plan(str(self.file))
        self.ask = dict(campaign="trial", initial_plan_id=self.plan["plan_id"], max_rounds=3)

    def check_read(self, code):
        cmd = shlex.join([r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe","-Command",code])
        return read_access({"command":cmd,"cwd":str(self.where)}, self.where)[0]

    def test_files(self):
        for code in [
            "Get-Content -LiteralPath '.agents/skills/cv-workbench/SKILL.md' -Raw",
            "Get-ChildItem -Force | Select-Object Name,Mode,Length",
            f'Get-Content -LiteralPath "{self.file}" -Raw',
            "Get-ChildItem -LiteralPath 'data/plans','data/tasks','data/analysis' -Force",
            "Get-ChildItem -Recurse -File -Include *.json,AGENTS.md | Select-Object -First 50 Name,Length",
            "Get-Content inputs/synthetic-first-batch.json; Write-Output '--- meta ---'; Get-Content workspace.json",
            "rg --files .", "Get-Content data/tasks/task/download/results.json -Raw"
        ]:
            with self.subTest(command=code):
                self.assertTrue(self.check_read(code))

    def test_boundaries(self):
        for code in [
            "Get-Content ../.env","Get-Content .env","Get-Content inputs/../../outside.json",
            "Get-Content data/pi/codex/config.toml","Get-Content inputs/*.json",
            "Get-Content workspace.json | Set-Content out.txt","Get-Content inputs/sample.json; Get-Content Env:CV_MODEL_API_KEY",
            "Get-Content workspace.json > copy.json", "Get-Content $env:CV_MODEL_API_KEY",
            "Get-Content inputs/a.json; Set-Content inputs/a.json test", "Get-Content workspace.json | Invoke-Expression",
            "Get-ChildItem ..", "rg --files --pre prog ."
        ]:
            with self.subTest(command=code):
                self.assertFalse(self.check_read(code))

    def test_failed_confirm_then_valid_grant(self):
        bad = dict(self.ask,autonomy=dict(objective="fixture check",stop_conditions=["limit"],
                   parameter_ranges=[dict(path=["batch","分析仪参数","左1-1","扫描速率"],minimum=.01,maximum=.5)]))
        self.assertTrue(may_grant(self.work,bad,self.digest)[0])
        with self.assertRaises(WorkbenchError) as exc:
            self.work.authorize_campaign(**bad)
        self.assertEqual(exc.exception.code,"CAMPAIGN_PLAN_OUTSIDE_SCOPE")
        self.assertFalse(self.work.store.setting("authorization:trial",{}))
        good = dict(self.ask,autonomy=dict(objective="fixture check",stop_conditions=["limit"]))
        self.assertTrue(may_grant(self.work, good, self.digest)[0])
        record = self.work.authorize_campaign(**good)
        self.assertEqual(record["authorization_id"], self.work.store.setting("authorization:trial",{})["authorization_id"])
        self.assertFalse(may_grant(self.work,dict(good,campaign="other"),self.digest)[0])

    def test_caps_and_origin(self):
        for cap in (None,False,0,4):
            self.assertFalse(may_grant(self.work,dict(self.ask,max_rounds=cap),self.digest)[0])
        self.assertFalse(may_grant(self.work,dict(self.ask,initial_plan_id="bad"),self.digest)[0])
        self.assertFalse(may_grant(self.work,self.ask,"other")[0])
        self.assertTrue(may_grant(self.work,self.ask,self.digest)[0])

    def test_previous_requests(self):
        from collections import Counter
        previous = CV / "tmp/local/cv-goals-20261213-033708"
        if not previous.is_dir():
            self.skipTest("Historical logs unavailable")
        replay = Counter()
        for trace in previous.glob("*/trace.jsonl"):
            for line in trace.read_text(encoding="utf8").splitlines():
                e = json.loads(line)
                if e["event"] != "read_request": continue
                params = {"command":e["cmd"],"cwd":e["cwd"]}
                ok,reason = read_access(params,Path(e["cwd"]))
                replay[reason]+=1
                if e.get("allowed"):
                    self.assertTrue(ok)
        print("History",dict(replay),flush=True)
        self.assertGreaterEqual(replay["local_read"],55)

if __name__ == "__main__":
    unittest.main(verbosity=2)
