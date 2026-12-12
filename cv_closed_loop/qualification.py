"""Offline, evidence-bound numerical comparisons and submission qualification.

Reviewed replay checks arithmetic. Only the unannotated run can qualify automatic
selection. Synthetic qualification is explicitly limited to the simulation worker.
"""

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path

from .analysis import ALGORITHM_VERSION, Profile, analyze
from .planning import json_bytes, read_plan


FIXTURES = Path(__file__).with_name("fixtures")


def engine_digest():
    runtime = ("__init__.py", "__main__.py", "analysis.py", "planning.py", "offline.py", "campaign.py", "qualification.py", "signal_processing.py")
    root = Path(__file__).parent
    return sha256(json_bytes({name: sha256((root / name).read_bytes()).hexdigest()
                              for name in runtime})).hexdigest()


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_fixture(root):
    metadata = _load(root / "fixture.json")
    for name, expected in metadata["files"].items():
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root.resolve()) or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"fixture checksum mismatch: {root.name}/{name}")
    if any(name not in metadata["files"] for name in ("plan.json", "results.json", "expected.json")):
        raise ValueError("fixture is missing required sealed inputs")
    return metadata


def _check(checks, stage, path, expected, actual, tolerance=None):
    if tolerance is None:
        passed = actual == expected
        delta = None
    else:
        numeric = type(actual) in (int, float) and math.isfinite(actual)
        delta = actual - expected if numeric else None
        passed = numeric and abs(delta) <= tolerance
    checks.append({"stage": stage, "path": path, "expected": expected, "actual": actual,
                   "tolerance": tolerance, "delta": delta, "passed": bool(passed)})


def _compare(root, metadata, profile, annotated):
    plan, manifest, expected = read_plan(root / "plan.json"), _load(root / "results.json"), _load(root / "expected.json")
    # The automatic case must never receive annotations, including from a fixture edit.
    for row in manifest["measurements"]:
        if any("peak_review" in row.get(role, {}) for role in ("sample", "before", "after")):
            raise ValueError("automatic fixture must not contain peak annotations")
    if annotated:
        annotations = _load(root / "annotations.json")
        for role, review in annotations.items():
            manifest["measurements"][0][role]["peak_review"] = deepcopy(review)
    report = analyze(plan, manifest, root, profile)
    actual = report["measurements"][0]
    checks = []
    etol = metadata["tolerances"]["potential_mV"]
    itol = metadata["tolerances"]["current_mA"]
    _check(checks, "reference_correction", "reference_mV", expected["reference_mV"], actual.get("reference_mV"), etol)
    if "drift_mV" in expected:
        _check(checks, "reference_correction", "drift_mV", expected["drift_mV"], actual.get("drift_mV"), etol)
    _check(checks, "qc", "status", expected.get("status", "review_required"), actual.get("status"))
    if "qc_warning" in expected:
        _check(checks, "qc", "upstream_warning_preserved", True, expected["qc_warning"] in actual.get("warnings", []))
    preprocessing = expected.get("preprocessing", {})
    for key in ("input_units", "normalized_units", "cycles"):
        if key in preprocessing:
            _check(checks, "units" if "units" in key else "cycle_selection", key,
                   preprocessing[key], actual.get("sample", {}).get(key))
    if "background_status" in preprocessing:
        _check(checks, "background", "background.status", preprocessing["background_status"], actual.get("background", {}).get("status"))
    if "selected_cycles" in preprocessing:
        _check(checks, "cycle_selection", "selected_cycles", preprocessing["selected_cycles"],
               sorted({p["cycle"] for p in actual.get("peaks", [])}))
    peaks = actual.get("peaks", [])
    _check(checks, "sample_selection", "peak_count", len(expected["peaks"]), len(peaks))
    for expected_peak in expected["peaks"]:
        candidates = [p for p in peaks if p["kind"] == expected_peak["kind"]
                      and ("index" not in expected_peak or p["index"] == expected_peak["index"])]
        prefix = expected_peak["kind"]
        _check(checks, "sample_selection", prefix + ".unique_match", 1, len(candidates))
        found = candidates[0] if len(candidates) == 1 else {}
        for field in ("potential_mV", "current_mA", "potential_vs_DmFc_mV", "height_mA", "baseline_indices"):
            if field not in expected_peak:
                continue
            stage = {"height_mA": "baseline_height", "baseline_indices": "baseline_interval",
                     "potential_vs_DmFc_mV": "reference_correction"}.get(field, "sample_selection")
            tolerance = None if field == "baseline_indices" else itol if field.endswith("mA") else etol
            _check(checks, stage, prefix + "." + field, expected_peak[field], found.get(field), tolerance)
    for side, expected_peaks in expected.get("references", {}).items():
        reference = actual.get("references", {}).get(side, {})
        _check(checks, "reference_selection", side + ".status", "usable", reference.get("status"))
        found = reference.get("peaks", [])
        _check(checks, "reference_selection", side + ".peak_count", len(expected_peaks), len(found))
        for peak in expected_peaks:
            indices = [p["index"] for p in found if p["kind"] == peak["kind"]]
            _check(checks, "reference_selection", side + "." + peak["kind"] + ".indices", [peak["index"]], indices)
    return {"id": metadata["id"] + ("/annotation-replay" if annotated else "/automatic"),
            "scope": metadata["scope"], "mode": "annotation_replay" if annotated else "automatic",
            "passed": all(c["passed"] for c in checks), "checks": checks,
            "actual_report": report}


def qualify(profile=None, fixture_root=None):
    profile = profile or Profile()
    fixture_root = Path(fixture_root or FIXTURES)
    cases, fixture_digests, gaps = [], {}, []
    # Explicit required IDs prevent an empty/missing suite from qualifying anything.
    for name in ("synthetic-linear", "synthetic-background", "website-m895"):
        root = fixture_root / name
        try:
            metadata = _verify_fixture(root)
        except OSError as exc:
            raise ValueError(f"required scientific fixture unavailable: {name}") from exc
        fixture_digests[name] = sha256((root / "fixture.json").read_bytes()).hexdigest()
        cases.append(_compare(root, metadata, profile, False))
        if metadata["scope"] == "website":
            cases.append(_compare(root, metadata, profile, True))
            gaps.extend(metadata["gaps"])
    qualified = []
    for scope in ("synthetic", "website"):
        automatic = [c for c in cases if c["scope"] == scope and c["mode"] == "automatic"]
        if automatic and all(c["passed"] for c in automatic) and (scope != "website" or not gaps):
            qualified.append(scope)
    identity = {"algorithm": ALGORITHM_VERSION, "engine_sha256": engine_digest(),
                "profile": asdict(profile), "fixture_sha256": fixture_digests}
    return {"schema": "cv-qualification/1", **identity,
            "qualification_sha256": sha256(json_bytes(identity)).hexdigest(),
            "qualified_scopes": qualified, "website_gaps": sorted(set(gaps)), "cases": cases}


def submission_gate(qualification, scope):
    if scope not in {"synthetic", "website"}:
        raise ValueError("validation scope must be synthetic or website")
    eligible = scope in qualification["qualified_scopes"]
    return {"allowed": eligible, "scope": scope,
            "qualification_sha256": qualification["qualification_sha256"],
            "reason": "qualified_for_simulated_execution_only" if eligible and scope == "synthetic" else
                      "qualified" if eligible else "scientific_validation_incomplete",
            "gaps": qualification["website_gaps"] if scope == "website" else []}
