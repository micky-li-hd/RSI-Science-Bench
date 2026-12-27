#!/usr/bin/env python3
"""Emit a credential/path-free record of real asset preparation checks."""
import argparse
import hashlib
import json
from pathlib import Path
import unittest

from prepare_public_assets import PROJECTS, load_lock, sha256, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--airgap-root", type=Path, required=True)
    parser.add_argument("--model-checks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    lock_path = here / "public_assets.lock.json"
    lock = load_lock(lock_path)
    fingerprint = sha256(lock_path)
    result = {"schema_version": 1, "date": "2026-12-27", "timezone": "Asia/Shanghai",
              "release": lock["release"], "lock_sha256": fingerprint,
              "historical_recovery": False, "a100_ddp_released": False,
              "formal_trials_started": 0, "llm_api_calls": 0,
              "input_preparation": {}, "model_cache_checks": {}, "unit_tests": {}}
    for pattern in ("test_public_assets.py", "test_harbor_verifier.py"):
        suite = unittest.defaultTestLoader.discover(str(here), pattern=pattern)
        run = unittest.TextTestRunner(verbosity=1).run(suite)
        if not run.wasSuccessful():
            raise SystemExit("test failures; validation report not issued")
        result["unit_tests"][pattern] = {"run": run.testsRun, "passed": True}
    identities = {}
    for project in PROJECTS:
        first = args.root / project
        second = args.airgap_root / project
        for task in (first, second):
            state = verify(task, project, fingerprint)
            if not state["runtime_inputs_complete"]:
                raise SystemExit("incomplete input; validation report not issued")
        files = json.loads((first / "MANIFEST.sha256.json").read_text())["files"]
        second_files = json.loads((second / "MANIFEST.sha256.json").read_text())["files"]
        changed = [p for p in sorted(set(files) | set(second_files))
                   if p != "ASSET_STATUS.json" and files.get(p) != second_files.get(p)]
        identities[project] = sha256(first / "MANIFEST.sha256.json")
        result["input_preparation"][project] = {
            "inputs_complete": True, "manifest_verified": True,
            "files": len(files), "manifest_sha256": identities[project],
            "offline_reconstruction_complete": True,
            "byte_differences_excluding_status": changed,
        }
    for project in ("chemberta", "esm2", "nucleotide_transformer"):
        report = json.loads((args.model_checks / f"model-{project}.json").read_text())
        if (report["lock_sha256"] != fingerprint or report["cache_loadable"] is not True
                or report["cpu_forward_finite"] is not True):
            raise SystemExit("model cache loadability check incomplete")
        result["model_cache_checks"][project] = report
    result["input_bundle_id"] = hashlib.sha256(
        json.dumps(identities, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    contract = json.loads((args.root / "protenix/PROTENIX_INPUT_CONTRACT.json").read_text())
    result["protenix_preprocessing"] = {key: contract[key] for key in (
        "pdb_id", "indices_rows", "num_tokens_before_training_crop", "crop_size",
        "msa_mode", "template_mode", "preparation_versions")}
    result["limits"] = ["Input preparation and CPU loadability only, not training equivalence or speedup.",
                        "No claim that the ten two-A100 workloads or Harbor isolation are released.",
                        "All model trials must share the same materialized inputs and manifests."]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"projects": len(result["input_preparation"]),
                      "input_bundle_id": result["input_bundle_id"], "a100_ddp_released": False}))


if __name__ == "__main__":
    main()
