"""Source-derived v9 analysis, independent of UI, database and network."""
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from .loop_store import digest, load, save, verify

DEFAULTS = dict(cycle_selection="最后一圈", sample_prominence=5e-6, ref_prominence=5e-6,
                distance=20, smoothing_window=11, ref_drift_warning_mV=50.0)


def _plain(value):
    import numpy as np
    if isinstance(value, dict): return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [_plain(v) for v in value]
    if isinstance(value, np.generic): value = value.item()
    if isinstance(value, float) and not math.isfinite(value): return None
    return value


def _curve(spec, base, round_number, inputs):
    from .v9_core.file_io import read_cv_csv
    import numpy as np
    if set(spec) - {"file", "potential_unit", "current_unit", "channel", "scan_rate", "electrolyte", "solvent"}:
        raise ValueError("unknown curve configuration fields")
    p = (base / spec["file"].replace("{round}", str(round_number))).resolve(strict=True)
    if not p.is_file() or p.stat().st_size > 20_000_000: raise ValueError("curve must be a CSV up to 20MB")
    raw = p.read_bytes()
    if len(raw) > 20_000_000: raise ValueError("curve exceeds 20MB")
    # Analyze exactly the bytes whose digest is recorded, even if an asset changes.
    with TemporaryDirectory(prefix="cv-v9-read-") as temporary:
        frozen=Path(temporary)/"curve.csv";frozen.write_bytes(raw)
        frame = read_cv_csv(frozen)
    # v9 labels E as mV and I as mA, despite legacy names ending _A.
    e = {"V": 1000, "mV": 1}.get(spec.get("potential_unit"))
    i = {"A": 1000, "mA": 1}.get(spec.get("current_unit"))
    if e is None or i is None: raise ValueError("explicit potential/current units required")
    if not np.isfinite(frame[["Time", "E", "I"]].to_numpy()).all() or not (frame.Time.diff().dropna() > 0).all():
        raise ValueError("curve needs finite data and strictly increasing time")
    frame.E *= e; frame.I *= i
    inputs.append({"file": str(p), "sha256": sha256(raw).hexdigest(), "input_units": [spec["potential_unit"], spec["current_unit"]]})
    return frame


def analyze_context(context, policy_path):
    from .v9_core.cycle import split_cycles, choose_cycles
    from .v9_core.peaks import extract_peaks
    from .v9_core.reference import analyze_references, position_channel
    from .v9_core.background import compatible_background, subtract_background
    import pandas as pd
    policy_path = Path(policy_path).resolve(strict=True)
    policy = load(policy_path)
    if set(policy) - {"schema", "parameters", "references", "backgrounds", "sample_metadata", "reference_source", "channel_assignment"} or policy.get("schema") != "cv-v9-policy/1":
        raise ValueError("invalid v9 analysis policy")
    if policy.get("reference_source", "configured") not in {"configured", "execution"}:
        raise ValueError("invalid reference_source")
    if policy.get("channel_assignment", "fixed_v9") not in {"fixed_v9", "execution"}:
        raise ValueError("invalid channel_assignment")
    parameters = {**DEFAULTS, **policy.get("parameters", {})}
    if set(parameters) != set(DEFAULTS): raise ValueError("unknown v9 parameters")
    if parameters["cycle_selection"] not in ["最后一圈", "全部循环"] + [f"第{i}圈" for i in range(1,101)]: raise ValueError("invalid cycle selection")
    for k in ("sample_prominence", "ref_prominence", "ref_drift_warning_mV"):
        if type(parameters[k]) not in (float,int) or not math.isfinite(parameters[k]) or parameters[k] < 0: raise ValueError("invalid v9 numeric parameter")
    for k in ("distance", "smoothing_window"):
        if type(parameters[k]) is not int or not 1 <= parameters[k] <= 100000: raise ValueError("invalid v9 window")
    execution = Path(context["artifact_directory"]).resolve(strict=True)
    verify(execution)
    result = load(execution / "results.json")
    if digest(result) != context["result_sha256"] or result != context["result"]: raise ValueError("analysis result identity mismatch")
    if result["status"] != "completed": raise ValueError("analyze only completed execution")
    inputs, measurements, warnings = [], [], []
    with TemporaryDirectory(prefix=".v9-analysis-", dir=execution.parent) as temporary:
        temporary = Path(temporary)
        for index, row in enumerate(result["measurements"]):
            position, channel = row["position"], row["channel"]
            if policy.get("channel_assignment") == "execution":
                expected = [a for a in context.get("positions", []) if a.get("position") == position]
                if (result.get("evidence") != "source_full_workflow" or len(expected) != 1
                        or type(channel) is not int or channel not in {1, 2, 3}
                        or any(expected[0].get(k) != row.get(k) for k in ("group", "channel"))):
                    raise ValueError("source execution channel assignment is not verified")
            elif position_channel(position) != channel:
                raise ValueError("v9 position/channel mismatch")
            sample_path = (execution / row["file"]).resolve(strict=True)
            if sample_path.parent != execution or sha256(sample_path.read_bytes()).hexdigest() != row["sha256"]: raise ValueError("sample hash mismatch")
            sample = _curve({k: row[k] for k in ("file","potential_unit","current_unit")}, execution, context["round"], inputs)
            if inputs[-1]["sha256"] != row["sha256"]: raise ValueError("sample changed during analysis")
            refs = policy.get("references", {}).get(position, {})
            reference_base = policy_path.parent
            if policy.get("reference_source") == "execution":
                observed = [r for r in result.get("reference_measurements", []) if r.get("position") == position]
                if len(observed) != 1 or observed[0].get("channel") != channel:
                    raise ValueError("exactly one matching source-acquired reference is required")
                observed = observed[0]
                ref_path = (execution / observed["file"]).resolve(strict=True)
                if ref_path.parent != execution or sha256(ref_path.read_bytes()).hexdigest() != observed["sha256"]:
                    raise ValueError("source reference hash mismatch")
                refs = {"current": {k: observed[k] for k in ("file", "potential_unit", "current_unit", "channel")}}
                reference_base = execution
            if "current" not in refs or set(refs)-{"current","next"}: raise ValueError(f"missing current reference for {position}")
            reference_rows = []
            for order, name in enumerate(("current", "next")):
                if name not in refs: continue
                spec = refs[name]
                if spec.get("channel") != channel: raise ValueError("reference channel must match measurement")
                frame = _curve(spec, reference_base, context["round"], inputs)
                normalized = temporary / f"{index}-{name}.csv"; frame.to_csv(normalized,index=False)
                reference_rows.append({"position":position,"channel":channel,"ref_path":str(normalized),"ref_order":order})
            analyzed = analyze_references(pd.DataFrame(reference_rows), parameters["ref_prominence"], parameters["distance"], parameters["smoothing_window"])
            values = [r["E_half_mV"] for r in analyzed.to_dict("records")]
            if any(v is None or not math.isfinite(v) for v in values): raise ValueError("reference oxidation/reduction peaks unavailable")
            for ref in analyzed.to_dict("records"):
                for peak in ref["peaks"]:
                    if peak.get("baseline_fit",{}).get("warning") or peak.get("baseline_fit",{}).get("error"): warnings.append("reference baseline requires review")
            drift = abs(values[1]-values[0]) if len(values)==2 else None
            if drift is not None and drift > parameters["ref_drift_warning_mV"]: warnings.append("reference drift exceeds threshold")
            used = sum(values)/len(values)
            background = policy.get("backgrounds", {}).get(position)
            if background:
                metadata = policy.get("sample_metadata", {}).get(position, {})
                if not all(metadata.get(k) for k in ("electrolyte","solvent")): raise ValueError("background requires explicit sample medium metadata")
                compatible_background({**metadata,"channel":channel,"scan_rate":context["parameters"][position]["扫描速率"]}, background)
                bg = _curve(background, policy_path.parent, context["round"], inputs)
                sample = subtract_background(sample, bg)
            cycles = split_cycles(sample)
            selection = parameters["cycle_selection"]
            if selection.startswith("第") and int(selection[1:-1]) > len(cycles): raise ValueError("requested cycle does not exist")
            peaks=[]
            for label, frame in choose_cycles(cycles,selection):
                peaks.extend(extract_peaks(frame,label,parameters["sample_prominence"],parameters["distance"],parameters["smoothing_window"]))
            if not peaks: warnings.append("no valid sample peaks")
            for peak in peaks:
                peak["E_vs_DmFc_mV_auto"] = peak["E_raw_mV_auto"]-used
                fit=json.loads(peak.get("baseline_fit_json") or "{}")
                if fit.get("warning") or fit.get("error"): warnings.append("sample baseline requires review")
            refs_clean=analyzed.to_dict("records")
            for ref in refs_clean: ref.pop("ref_path",None)
            measurements.append({"position":position,"channel":channel,"E_ref_used_mV":used,"E_ref_delta_mV":drift,
                "reference_rule":"current_next_mean" if len(values)==2 else "current_only_v9",
                "references":refs_clean,"background_subtracted":bool(background),"peaks":peaks})
    core=Path(__file__).with_name("v9_core")
    report=_plain({"schema":"cv-v9-analysis/1","method":"cv_streamlit_app_v9","algorithm":"cv_streamlit_app_v9","evidence":result.get("evidence"),
        "status":"review_required" if warnings else "usable","parameters":parameters,
        "policy":policy,"config_sha256":digest(policy),"input_result_sha256":context["result_sha256"],"inputs":inputs,
        "core_sha256":{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(core.glob('*.py'))},
        "units":{"potential":"mV","current":"mA","legacy_A_fields":"values are mA, matching v9 UI"},
        "measurements":measurements,"warnings":sorted(set(warnings)),"statistical_confidence":"not_computed"})
    return report


def feedback_for_context(context, policy_path):
    directory=Path(context["artifact_directory"]).parent / "analysis-v9"
    try:
        report=analyze_context(context,policy_path)
        feedback={"provider":"offline","status":"review_required" if report["warnings"] else "usable",
            "summary":"v9 源码完成选圈、参比校正、自动峰与线性基线分析；" + ("存在质量警告，请人工复核" if report["warnings"] else "计算通过，结论以指标及原始数据为依据"),
            "metrics":{"measurements":report["measurements"],"warnings":report["warnings"],"units":report["units"]},
            "provenance":{"method":"cv_streamlit_app_v9","report_sha256":digest(report),"input_result_sha256":context["result_sha256"],"config_sha256":report["config_sha256"]}}
    except Exception as exc:
        from .audit import clean
        report={"schema":"cv-v9-analysis/1","status":"failed","input_result_sha256":context["result_sha256"],"error_type":type(exc).__name__,"error":clean(str(exc))}
        feedback={"provider":"offline","status":"review_required","summary":"v9 分析未完成，需复核："+report["error"],"metrics":{},"provenance":{"method":"cv_streamlit_app_v9","input_result_sha256":context["result_sha256"]}}
    save(directory/'revisions'/(digest(report)+'.json'),report)
    save(directory/'report.json',report)
    save(directory/'feedback.json',{"result_sha256":context["result_sha256"],"feedback":feedback})
    return feedback
