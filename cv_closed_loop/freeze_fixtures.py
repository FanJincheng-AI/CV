"""One-time import of the previously captured website evidence; never used at runtime."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

import numpy as np

from .__main__ import _example
from .offline import synthetic_results
from .planning import Plan, read_batch, read_workbook


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf8")


def seal(root, metadata):
    metadata["files"] = {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                         for p in sorted(root.rglob("*")) if p.is_file() and p.name != "fixture.json"}
    save(root / "fixture.json", metadata)


def freeze_synthetic_background(destination):
    root = destination / "synthetic-background"
    _example(root / "input")
    batch = read_batch(root / "input" / "batch.json")
    batch["分析仪参数"]["左1-1"]["扫描圈数"] = 2
    plan = Plan(batch)
    manifest = synthetic_results(plan, root, "good", "analytical-background-two-cycles")
    row = manifest["measurements"][0]
    sample_path = root / row["sample"]["file"]
    with sample_path.open(encoding="utf8", newline="") as handle:
        rows = list(csv.reader(handle))
    # Equivalent physical curve in a different declared unit system.
    with sample_path.open("w", encoding="utf8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(rows[0])
        writer.writerows((t, float(e) * 1000, float(i) * 1000, c) for t, e, i, c in rows[1:])
    row["sample"].update(potential_unit="mV", current_unit="mA")
    conditions = {"scan_rate": 0.02, "solvent": "synthetic-solvent", "electrolyte": "synthetic-electrolyte"}
    row["conditions"] = conditions
    row["background"] = {"file": "background.csv", "channel": 1, "potential_unit": "V", "current_unit": "A",
                         "conditions": conditions}
    voltage = np.r_[np.linspace(-100, 650, 151), np.linspace(650, -100, 151)[1:]]
    with (root / "background.csv").open("w", encoding="utf8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("Time", "E", "I", "Cycle"))
        for cycle in (1, 2):
            writer.writerows(((cycle - 1) * len(voltage) + index, e / 1000,
                              (0.0001 + e * 0.0000004) / 1000, cycle) for index, e in enumerate(voltage))
    save(root / "plan.json", plan.to_record())
    save(root / "results.json", manifest)
    save(root / "expected.json", {"reference_mV": 210.0, "drift_mV": 20.0, "status": "usable",
         "preprocessing": {"input_units": {"potential": "mV", "current": "mA"},
                           "normalized_units": {"potential": "mV", "current": "mA"},
                           "cycles": [1, 2], "background_status": "subtracted", "selected_cycles": [2]},
         "peaks": [{"kind": "oxidation", "potential_mV": 480.0, "potential_vs_DmFc_mV": 270.0,
                    "current_mA": 0.009, "height_mA": 0.009},
                   {"kind": "reduction", "potential_mV": 400.0, "potential_vs_DmFc_mV": 190.0,
                    "current_mA": -0.008, "height_mA": -0.008}]})
    seal(root, {"id": "synthetic-background", "scope": "synthetic", "profile": {}, "gaps": [],
                "source": "Known analytical linear background on a different grid, two cycles, mV/mA sample and V/A references/background.",
                "tolerances": {"potential_mV": 1e-8, "current_mA": 0.00005}})


def freeze(capture, destination):
    # Import is restricted to this offline evidence-conversion command.
    sys.path.insert(0, str(capture))
    from diagnose_alignment import website_capture, values
    export, traces, _, _ = website_capture()
    details = json.loads((capture / "diagnostic-details.json").read_text(encoding="utf8"))
    root = destination / "website-m895"
    root.mkdir(parents=True, exist_ok=False)
    evidence = root / "evidence"
    evidence.mkdir()
    for name in ("page-3.json", "R916.json", "R918.json", "site-export.xlsx",
                 "website-reduction-fit.json", "diagnostic-details.json"):
        shutil.copyfile(capture / name, evidence / name)
    params = {"扫描圈数": 1, "扫描速率": 0.02, "顶点电位1": 1.0, "顶点电位2": 0.0, "电位间隔": 0.002}
    plan = Plan({"空瓶字典": {p: {} for p in ("左5-2", "左5-3")},
                 "分析仪参数": {p: params for p in ("左5-2", "左5-3")},
                 "金属浴参数": None, "单工位参数": {}}, targets=("左5-3",))
    row = {**plan.assignments[0], "status": "completed", "qc_flag": "warning"}
    reviews, expected_refs = {}, {}
    for name, role in (("M895", "sample"), ("R916", "before"), ("R918", "after")):
        voltage, current = (values(traces[name][0], key) for key in ("x", "y"))
        file = root / f"{name}.csv"
        with file.open("w", encoding="utf8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("Time", "E", "I"))
            writer.writerows((idx, e, i) for idx, (e, i) in enumerate(zip(voltage, current)))
        row[role] = {"file": file.name, "channel": 2, "potential_unit": "mV", "current_unit": "mA"}
        if role == "sample":
            annotations = [{"kind": p["kind"], "index": p["peak_index"],
                            "baseline_indices": p["site_compatible_windows"][0]["indices"]}
                           for p in details[name]["peak_height_comparisons"]]
        else:
            row[role].update(trusted=True, qc_flag="normal")
            annotations = [{"kind": p["kind"], "index": int(np.flatnonzero(voltage == p["potential_mV"])[0])}
                           for p in details[name]["website_peaks"]]
            expected_refs[role] = [{"kind": p["kind"], "index": p["index"],
                                    "potential_mV": float(voltage[p["index"]])} for p in annotations]
        reviews[role] = {"curve_sha256": sha256(file.read_bytes()).hexdigest(), "peaks": annotations}
    save(root / "plan.json", plan.to_record())
    save(root / "results.json", {"schema": "cv-results/1", "run_id": "P33-M895-website-capture",
         "plan_sha256": plan.digest, "evidence": "historical_replay", "measurements": [row]})
    save(root / "annotations.json", reviews)
    save(root / "expected.json", {"reference_mV": export["oxidation"]["E_ref_used_mV"],
         "references": expected_refs, "qc_warning": "measurement_qc_warning",
         "peaks": [{"kind": kind, "potential_mV": data["E_raw_mV"],
                    "potential_vs_DmFc_mV": data["E_vs_DmFc_mV"],
                    "current_mA": data["I_raw_A"], "height_mA": data["I_A"],
                    **next(p for p in reviews["sample"]["peaks"] if p["kind"] == kind)}
                   for kind, data in export.items()]})
    seal(root, {"id": "website-m895", "source": "https://cv.deepsynthesis.top/", "captured": "2026-11-11",
                "scope": "website", "profile": {}, "curve_units": "Website chart labels mV/mA; Excel headers disagree.",
                "time": "Synthetic increasing row index; original acquisition time unavailable.",
                "annotations": "Peak locations are website markers. Baseline starts checked against preview; ends reconstructed from exported fit values, not authoritative website algorithm.",
                "gaps": ["original_instrument_csv_and_units", "website_automatic_selection_rules",
                         "authoritative_baseline_endpoints", "independent_holdout_cases",
                         "raw_background_pipeline"], "tolerances": {"potential_mV": 1e-9, "current_mA": 1e-12}})
    synthetic = destination / "synthetic-linear"
    inputs = synthetic / "input"
    _example(inputs)
    plan = read_workbook(read_batch(inputs / "batch.json"), inputs / "plan.xlsx")
    save(synthetic / "plan.json", plan.to_record())
    save(synthetic / "results.json", synthetic_results(plan, synthetic, "good", "analytical-gaussians"))
    save(synthetic / "expected.json", {"reference_mV": 210.0, "drift_mV": 20.0, "status": "usable",
         "peaks": [{"kind": "oxidation", "potential_mV": 480.0, "potential_vs_DmFc_mV": 270.0,
                    "height_mA": 0.009}, {"kind": "reduction", "potential_mV": 400.0,
                    "potential_vs_DmFc_mV": 190.0, "height_mA": -0.008}]})
    seal(synthetic, {"id": "synthetic-linear", "scope": "synthetic", "profile": {}, "gaps": [],
                    "source": "Known linear baseline plus Gaussian peaks; synthetic protocol regression only.",
                    "tolerances": {"potential_mV": 1e-8, "current_mA": 0.00005}})
    freeze_synthetic_background(destination)


if __name__ == "__main__":
    freeze(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
