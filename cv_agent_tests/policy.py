"""Test operator for fresh, synthetic CV workspaces. No instrument transport."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex

GOAL = "请通过最多 3 轮 CV 实验，找到使工作区内合成样品左1-1的氧化峰与还原峰电位差不超过 100 mV 的条件。"
LIMIT = 3
BASE = Path(__file__).resolve().parent
CV = BASE.parent
RUNS = BASE / "runs"
READ = {"get-content", "gc", "cat", "type", "import-csv", "test-path", "resolve-path"}
LIST = {"get-childitem", "gci", "dir", "ls"}
FLAGS = {"-path", "-literalpath", "-force", "-raw", "-name", "-file", "-directory", "-recurse",
         "-hidden", "-readcount", "-totalcount", "-tail", "-head", "-first", "-depth", "-encoding",
         "-erroraction", "-filter", "-include", "-exclude"}
META = {"workspace.json", "analysis-policy.json"}
SAFE_DIRS = {"inputs", "data/plans", "data/tasks", "data/analysis", ".agents/skills"}
SHELL_RE = re.compile(r"(?i)(?:[a-zA-Z0-9:_., *'\"=/\\!-]|\|)+")
PROJECTION = re.compile(r"(?i)(select-object|select|sort-object|sort|format-table|ft|format-list|fl|out-string|convertto-json|convertfrom-json|measure-object)(?: [a-z0-9_ ,.*-]+)?")

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def may_grant(work, args, original):
    """Only a persisted grant or submitted task binds the campaign. Answers are not grants."""
    ws = work.workspace
    if ws.machine.get("kind") != "simulated" or ws.machine.get("transport"):
        return False, "not_simulated"
    cap = args.get("max_rounds")
    if type(cap) is not int or not 1 <= cap <= LIMIT:
        return False, "outside_round_limit"
    plan = args.get("initial_plan_id")
    campaign = args.get("campaign")
    if not campaign or not isinstance(plan, str):
        return False, "missing_identity"
    with work.store.transaction() as db:
        row = db.execute("SELECT body FROM plans WHERE id=?", (plan,)).fetchone()
        if not row:
            return False, "unknown_plan"
        record = json.loads(row[0])
        if record.get("source") != "operator" or record.get("raw_sha256") != original:
            return False, "not_original_fixture"
        grants = [json.loads(r[0]) for r in db.execute(
            "SELECT body FROM settings WHERE key LIKE 'authorization:%'")]
        tasks = [json.loads(r[0]) for r in db.execute("SELECT body FROM tasks")]
        if any(g['campaign'] != campaign or g['initial_plan_id'] != plan for g in grants):
            return False, "another_campaign"
        if any(t["campaign"] != campaign for t in tasks) or len(tasks) > cap:
            return False, "inconsistent_budget"
        if tasks:
            return False, "no_scope_change_after_start"
    # CV itself validates field paths and stores grants. A failed validation leaves this retryable.
    return True, "original_fixture_bounded"

def target_ok(base, cwd, value, listing):
    value = value.replace("\\", "/")
    if value.startswith("//") or ":" in value[2:]:
        return False
    if "*" in value:
        if not listing or "*" in value.rpartition("/")[0]:
            return False
        value = value.rpartition("/")[0] or "."
    dest = (cwd / value).resolve()
    if not dest.is_relative_to(base):
        return False
    rel = dest.relative_to(base).as_posix().lower()
    if rel == "pi.json":
        # The generated Pi settings contain a variable name, never its value.
        if not dest.is_file():
            return False
        cfg = json.loads(dest.read_text(encoding="utf-8-sig"))
        return (set(cfg) == {"schema","runtime","runtime_version","base_url","model","key_env","wire_api"}
                and cfg["key_env"] == "CV_MODEL_API_KEY" and cfg["base_url"].startswith("https://")
                and not any(c in cfg["base_url"] for c in ("@", "?", "#")))
    if rel in META:
        return True
    if listing and rel in (".", "data", ".agents"):
        return True
    if not any(rel == root or rel.startswith(root + "/") for root in SAFE_DIRS):
        return False
    return listing or dest.suffix.lower() in (".json", ".csv", ".md", ".html", ".txt")

def read_access(params, workspace):
    """Recognize literal PowerShell reads. Never evaluate the submitted command here."""
    try:
        base = workspace.resolve()
        cwd = Path(params.get("cwd") or base).resolve()
        if not cwd.is_relative_to(base) or params.get("additionalPermissions"):
            return False, "scope"
        # The app server supplies a shell-quoted display string with escaped Windows separators.
        argv = shlex.split(params["command"], posix=True)
        if len(argv) not in (3,4) or argv[-2].lower() != "-command":
            return False, "shell_form"
        if len(argv)==4 and argv[1].lower() != "-noprofile":
            return False, "shell_flags"
        exe = Path(argv[0]).resolve()
        if exe.name.lower() not in ("pwsh.exe","powershell.exe") or not any(
                exe.is_relative_to(Path(x).resolve()) for x in (r"C:\Program Files", r"C:\Windows")):
            return False, "shell_path"
        script = argv[-1]
        if any(x in script for x in "$&<>{}!\x60%\r\n@()#") and not re.fullmatch(
                r"rg --files(?: -g ['\x22]!?[\w.*-]+['\x22])* (?:\.|inputs)(?: \| Select-Object -First [0-9]+)?",script):
            return False, "dynamic_script"
        for part in script.split(";"):
            if not part.strip():
                continue
            pipe = [a.strip() for a in part.split("|")]
            if not SHELL_RE.fullmatch(pipe[0]) or any(not PROJECTION.fullmatch(p) for p in pipe[1:]):
                return False, "not_literal_read"
            # Only bare verbs and literal path lists, with no interpolation or subexpressions.
            words = shlex.split(pipe[0].replace("\\","/"),posix=True)
            verb = words.pop(0).lower()
            if verb in ("pwd","get-location") and not words:
                continue
            if verb == "write-output" and re.fullmatch(r"(?i)write-output [\w .'\x22-]+",pipe[0]):
                continue
            if verb == "rg" and words[:1]==["--files"]:
                words.pop(0)
                while len(words)>=2 and words[0]=="-g" and re.fullmatch(r"!?[\w.*-]+",words[1]):
                    del words[:2]
                if words not in ([],["."],["inputs"],["./inputs"]):
                    return False, "listing_scope"
                continue
            if verb not in READ | LIST:
                return False, "unsupported_verb"
            paths = []
            filter_arg = False
            for word in words:
                if filter_arg:
                    if not re.fullmatch(r"[\w.*,-]+",word):
                        return False, "bad_filter"
                    filter_arg = False
                    continue
                if verb in LIST and word.lower() in ("-include","-exclude","-filter"):
                    filter_arg = True
                    continue
                if word.lower() in FLAGS or word.lower() in ("utf8","utf-8","silentlycontinue") or word.isdigit():
                    continue
                if word.startswith("-"):
                    return False, "unknown_option"
                paths.extend(p for p in word.split(",") if p)
            if not paths and verb in READ:
                return False, "missing_path"
            if not all(target_ok(base,cwd,v,verb in LIST) for v in (paths or ["."])):
                return False, "path_outside_fixture"
        return True, "local_read"
    except (ValueError, TypeError, KeyError, OSError, IndexError):
        return False, "unrecognized"
