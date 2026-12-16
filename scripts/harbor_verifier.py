#!/usr/bin/env python3
"""Harbor separate-container verifier for one frozen science task."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys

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
    if result.get("exact") is True and result.get("accepted") is True:
        reward_path.write_text("1\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
