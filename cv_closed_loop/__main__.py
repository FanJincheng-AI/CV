"""Command-line entry point for agents and offline experiments."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException

from .planning import FIELDS, PlanError, json_bytes, read_batch, read_plan, read_workbook, write_workbook


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
                    encoding="utf-8")


def _example(directory):
    directory.mkdir(parents=True, exist_ok=False)
    params = {name: (False if kind == "bool" else "" if kind == "text" else 0)
              for name, kind in FIELDS.items()}
    params.update(顶点电位1=0.65, 顶点电位2=-0.1, 扫描速率=0.02, 扫描圈数=1, 电位间隔=0.002)
    batch = {"空瓶字典": {"左1-1": {}}, "分析仪参数": {"左1-1": params},
             "金属浴参数": None, "单工位参数": {}}
    _write_json(directory / "batch.json", batch)
    write_workbook(batch, directory / "plan.xlsx")
    return {"evidence": "synthetic", "batch": str(directory / "batch.json"),
            "workbook": str(directory / "plan.xlsx")}


def _run(args, plan):
    from .analysis import ALGORITHM_VERSION, Profile, analyze
    from .offline import Policy, decide, synthetic_results

    profile = Profile(**(_read_json(args.profile) if args.profile else {}))
    policy = Policy(tuple(args.allow_scan_rate or ()), args.max_rounds)
    request = {"algorithm": ALGORITHM_VERSION, "plan": plan.digest,
               "profile": asdict(profile), "policy": asdict(policy)}
    manifest = None
    if args.command == "replay":
        manifest = _read_json(args.manifest)
        request["manifest"] = str(args.manifest.resolve())
        request["manifest_sha256"] = sha256(json_bytes(manifest)).hexdigest()
        # Reanalyze input CSVs on every replay so a changed file is detected even
        # when the manifest did not change.
        report = analyze(plan, manifest, args.manifest.resolve().parent, profile)
        request["analysis_sha256"] = sha256(json_bytes(report)).hexdigest()
    else:
        request["scenario"] = args.scenario
    digest = sha256(json_bytes(request)).hexdigest()
    directory = args.output.resolve()
    directory.parent.mkdir(parents=True, exist_ok=True)

    def existing():
        receipt = _read_json(directory / "receipt.json")
        if receipt["request_sha256"] != digest:
            raise ValueError("output already contains a different run; use a new directory")
        if "next_workbook" in receipt:
            receipt.pop("next_workbook")
            previous_plan = directory / "next-plan.json"
            receipt["next_plan"] = str(previous_plan) if previous_plan.is_file() else None
        return {**receipt, "reused": True}

    if directory.exists():
        return existing()
    with TemporaryDirectory(prefix=".cv-run-", dir=directory.parent) as temporary:
        stage = Path(temporary) / "run"
        stage.mkdir()
        _write_json(stage / "plan.json", plan.to_record())
        if manifest is None:
            manifest = synthetic_results(plan, stage, args.scenario, digest[:20])
            _write_json(stage / "results.json", manifest)
            report = analyze(plan, manifest, stage, profile)
        decision, follow_up = decide(plan, report, policy)
        if follow_up is not None:
            next_path = stage / "next-plan.json"
            _write_json(next_path, follow_up.to_record())
            read_plan(next_path)
        result_source = str(args.manifest.resolve()) if args.command == "replay" else "results.json"
        _write_json(stage / "report.json", {**report, "result_source": result_source,
                                           "decision": decision})
        receipt = {"request_sha256": digest, "run_id": report["run_id"], "evidence": report["evidence"],
                   "action": decision["action"], "report": str(directory / "report.json"),
                   "next_plan": str(directory / "next-plan.json") if follow_up else None}
        _write_json(stage / "receipt.json", receipt)
        try:
            stage.rename(directory)
        except OSError:
            if directory.exists():
                return existing()
            raise
    return {**receipt, "reused": False}


def _parser():
    parser = argparse.ArgumentParser(description="Offline CV workbook, analysis, and next plan")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("example").add_argument("directory", type=Path)
    template = commands.add_parser("template")
    template.add_argument("batch", type=Path)
    template.add_argument("output", type=Path)
    commands.add_parser("worker").add_argument("--root", type=Path)
    validation = commands.add_parser("qualify", help="compare frozen scientific fixtures without network access")
    validation.add_argument("output", type=Path)
    validation.add_argument("--scope", choices=("synthetic", "website", "all"), default="all")
    commands.add_parser("campaign-status").add_argument("output", type=Path)
    campaign = commands.add_parser("campaign", help="run or resume a simulated campaign")
    campaign.add_argument("batch", type=Path, nargs="?")
    campaign.add_argument("workbook", type=Path, nargs="?")
    campaign.add_argument("output", type=Path)
    campaign.add_argument("--plan", type=Path)
    campaign.add_argument("--resume", action="store_true")
    campaign.add_argument("--profile", type=Path)
    campaign.add_argument("--scenario", choices=("good", "bad-reference", "channel-failure", "missing-file"))
    campaign.add_argument("--repeatability-mv", type=float)
    campaign.add_argument("--max-rounds", type=int)
    campaign.add_argument("--validation-scope", choices=("synthetic", "website"))
    worker = campaign.add_mutually_exclusive_group(required=True)
    worker.add_argument("--worker-dir", type=Path)
    worker.add_argument("--ssh-host")
    campaign.add_argument("--ssh-config", type=Path)
    for name in ("prepare", "simulate", "replay"):
        command = commands.add_parser(name)
        positional = {} if name == "prepare" else {"nargs": "?"}
        command.add_argument("batch", type=Path, **positional)
        command.add_argument("workbook", type=Path, **positional,
                             help=".xlsx path, or - to read workbook bytes on stdin")
        if name != "prepare":
            command.add_argument("output", type=Path)
            command.add_argument("--plan", type=Path, help="use a structured plan JSON in place of batch and workbook")
            command.add_argument("--profile", type=Path)
            command.add_argument("--allow-scan-rate", action="append", type=float)
            command.add_argument("--max-rounds", type=int, default=3)
        if name == "replay":
            command.add_argument("manifest", type=Path)
        if name == "simulate":
            command.add_argument("--scenario", required=True,
                                 choices=("good", "bad-reference", "channel-failure", "missing-file"))
    return parser


def _input_plan(args):
    if getattr(args, "plan", None) is not None:
        if args.batch is not None or args.workbook is not None:
            raise ValueError("--plan replaces both the batch JSON and the Excel input")
        return read_plan(args.plan)
    if args.batch is None or args.workbook is None:
        raise ValueError("provide both batch JSON and Excel, or --plan")
    workbook = args.workbook
    if workbook == Path("-"):
        data = sys.stdin.buffer.read(20_000_001)
        if len(data) > 20_000_000:
            raise ValueError("workbook input exceeds 20 MB")
        workbook = BytesIO(data)
    return read_workbook(read_batch(args.batch), workbook)


def _campaign(args):
    from .analysis import Profile
    from .campaign import run_campaign, ssh_request, worker_request
    from .offline import Policy

    if args.ssh_config and not args.ssh_host:
        raise ValueError("--ssh-config requires --ssh-host")
    if args.ssh_host:
        config = args.ssh_config.resolve() if args.ssh_config else None
        transport_id = ["ssh", args.ssh_host, str(config) if config else None]

        def transport(request):
            return ssh_request(args.ssh_host, request, config)
    else:
        directory = args.worker_dir.resolve()
        transport_id = ["local", str(directory)]

        def transport(request):
            return worker_request(directory, request)
    if args.resume:
        if any(v is not None for v in (args.batch, args.workbook, args.plan, args.profile,
                                       args.scenario, args.repeatability_mv, args.max_rounds, args.validation_scope)):
            raise ValueError("--resume uses the existing campaign's plan and policy")
        return run_campaign(args.output, transport, transport_id=transport_id)
    if args.repeatability_mv is None:
        raise ValueError("specify a peak repeatability tolerance with --repeatability-mv")
    plan = _input_plan(args)
    profile = Profile(**(_read_json(args.profile) if args.profile else {}))
    policy = Policy(max_rounds=3 if args.max_rounds is None else args.max_rounds,
                    repeatability_mV=args.repeatability_mv)
    return run_campaign(args.output, transport, initial=plan, profile=profile, policy=policy,
                        scenario=args.scenario or "good", transport_id=transport_id,
                        validation_scope=args.validation_scope or "synthetic")


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == "example":
            result = _example(args.directory)
        elif args.command == "worker":
            from .campaign import worker_main

            result = worker_main(args.root)
        elif args.command == "campaign":
            result = _campaign(args)
        elif args.command == "campaign-status":
            from .campaign import campaign_status
            result = campaign_status(args.output)
        elif args.command == "qualify":
            from .qualification import qualify
            result = qualify()
            args.output.parent.mkdir(parents=True, exist_ok=True)
            _write_json(args.output, result)
            required = {"synthetic", "website"} if args.scope == "all" else {args.scope}
            passed = required <= set(result["qualified_scopes"])
            print(json.dumps({"status": "passed" if passed else "not_qualified", "report": str(args.output),
                              "qualified_scopes": result["qualified_scopes"], "website_gaps": result["website_gaps"]},
                             ensure_ascii=False, indent=2))
            return 0 if passed else 3
        elif args.command == "template":
            if args.output.suffix.lower() != ".xlsx":
                raise ValueError("template output must end in .xlsx")
            write_workbook(read_batch(args.batch), args.output)
            result = {"workbook": str(args.output)}
        else:
            plan = _input_plan(args)
            result = plan.to_record() if args.command == "prepare" else _run(args, plan)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, InvalidFileException) as exc:
        issues = exc.issues if isinstance(exc, PlanError) else [str(exc)]
        print(json.dumps({"status": "failed", "issues": issues}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
