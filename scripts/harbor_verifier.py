#!/usr/bin/env python3
"""Harbor separate-container verifier for one frozen science task."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys


def two_rank_evidence(result: dict, contract: dict) -> tuple[bool, str]:
    """Defense-in-depth check on frozen-judge output; never trust a GPU reservation.

    The task-specific judge is responsible for launching and observing the two
    processes. This check rejects incomplete or single-rank judge records.
    """
    if contract.get("track") != "a100-ddp-v2" or contract.get("required_world_size") != 2:
        return False, "missing two-rank v2 task contract"
    if result.get("world_size") != 2:
        return False, "judge did not report world_size=2"
    records = result.get("records")
    if not isinstance(records, dict):
        return False, "R-C-R records missing"
    baseline = None
    for name in ("reference_a", "candidate", "reference_b"):
        record = records.get(name)
        if not isinstance(record, dict) or record.get("world_size") != 2:
            return False, f"{name}: two-rank record missing"
        batch = record.get("global_batch")
        steps = record.get("steps")
        if type(batch) is not int or batch <= 0 or type(steps) is not int or steps <= 0:
            return False, f"{name}: global batch or update count missing"
        if baseline is None:
            baseline = (batch, steps)
        elif (batch, steps) != baseline:
            return False, f"{name}: training contract differs across R-C-R"
        duration = record.get("mean_step_seconds")
        if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
            return False, f"{name}: invalid measured step time"
        proofs = record.get("rank_proofs")
        if not isinstance(proofs, list) or len(proofs) != 2:
            return False, f"{name}: two rank proofs missing"
        for rank, proof in enumerate(proofs):
            if not isinstance(proof, dict):
                return False, f"{name}: malformed rank proof"
            if (proof.get("rank") != rank or proof.get("local_rank") != rank
                    or proof.get("device_index") != rank
                    or "A100" not in str(proof.get("gpu", ""))):
                return False, f"{name}: rank {rank} not bound to its A100"
            peak = proof.get("peak_memory_mib")
            if not isinstance(peak, (int, float)) or not math.isfinite(peak) or peak <= 0:
                return False, f"{name}: rank {rank} has no GPU memory evidence"
        states = [proof.get("state_sha256") for proof in proofs]
        if any(not isinstance(state, str) or len(state) != 64 for state in states) or states[0] != states[1]:
            return False, f"{name}: rank states differ or are missing"
        if record.get("state_sha256") != states[0]:
            return False, f"{name}: arm state does not match rank states"
    return True, "two A100 ranks and fixed R-C-R training contract verified"

def main() -> int:
    task = sys.argv[1] if len(sys.argv) == 2 else ""
    contract = json.loads(Path("/tests/task-contract.json").read_text())
    if task != contract.get("task"):
        raise SystemExit("unknown task")
    reward_path = Path("/logs/verifier/reward.txt")
    reward_path.parent.mkdir(parents=True, exist_ok=True)
    reward_path.write_text("0\n")
    candidate = Path("/workspace/candidate")
    private = Path("/private")
    if not candidate.is_dir() or candidate.is_symlink():
        print("candidate artifact missing or symlinked", file=sys.stderr)
        return 0
    for item in candidate.rglob("*"):
        if item.is_symlink() and not item.resolve().is_relative_to(candidate):
            print("escaping candidate symlink", file=sys.stderr)
            return 0
    destination = private / "candidate"
    if destination.exists():
        raise SystemExit("verifier image unexpectedly contains a candidate")
    shutil.copytree(candidate, destination, symlinks=True)
    (private / "runs").mkdir(exist_ok=True)
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    argv = shlex.split(contract["final_command"])
    if argv[0] == "python":
        argv[0] = "/opt/conda/envs/torch-base/bin/python"
    command = subprocess.run(argv, cwd=private,
                             env=env, text=True, capture_output=True)
    (Path("/logs/verifier") / "judge.stdout").write_text(command.stdout)
    (Path("/logs/verifier") / "judge.stderr").write_text(command.stderr)
    result_path = private / "runs/final.json"
    if command.returncode or not result_path.is_file():
        print("judge failed or did not emit final.json", file=sys.stderr)
        return 0
    result = json.loads(result_path.read_text())
    shutil.copy2(result_path, "/logs/verifier/final.json")
    rank_ok, rank_reason = two_rank_evidence(result, contract)
    (Path("/logs/verifier") / "evidence-check.json").write_text(
        json.dumps({"two_rank_evidence": rank_ok, "reason": rank_reason}, indent=2) + "\n"
    )
    if rank_ok and result.get("exact") is True and result.get("accepted") is True and result.get("status") == "PASS":
        reward_path.write_text("1\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
