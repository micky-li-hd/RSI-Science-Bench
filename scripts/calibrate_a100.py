#!/usr/bin/env python3
"""Run two full-size unchanged R-C-R controls outside all agent workspaces."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import shlex
import subprocess


ROOT = Path(__file__).resolve().parent.parent
TASKS = json.loads((ROOT / "scripts/a100_tasks.json").read_text())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(TASKS), required=True)
    parser.add_argument("--work-root", type=Path, default=Path("/data/rsi-a100-workspaces"))
    parser.add_argument("--run-root", type=Path, default=Path("/data/rsi-a100-runs"))
    parser.add_argument("--python", default="/opt/conda/envs/torch-base/bin/python")
    parser.add_argument("--gpu", help="default uses the frozen task's GPU assignment")
    args = parser.parse_args()
    task = TASKS[args.task]
    workspace = args.work_root.resolve() / "calibration-a100-v1" / args.task
    run_dir = args.run_root.resolve() / "calibration-a100-v1" / args.task
    if not workspace.is_dir() or run_dir.exists():
        parser.error("fresh calibration workspace required; never overwrite controls")
    run_dir.mkdir(parents=True)
    output = workspace / task["final_result"]
    gpu = args.gpu or task["gpu"]
    command = [
        "unshare", "-n", "-u", "-m", "-p", "-f", "--mount-proc",
        args.python, str(ROOT / "scripts/mount_isolate.py"),
        "--workspace", str(workspace), "--run-dir", str(run_dir), "--",
        "/usr/bin/env", "-i", "/bin/bash", "-lc",
        "/usr/sbin/ip link set lo up && /usr/bin/hostname localhost && "
        f"cd {shlex.quote(str(workspace))} && "
        f"HOME=/tmp USER=root LOGNAME=root CUDA_VISIBLE_DEVICES={gpu} "
        "NCCL_SOCKET_IFNAME=lo GLOO_SOCKET_IFNAME=lo "
        "TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1 "
        f"PATH=/usr/bin:/bin:/usr/local/bin:/opt/conda/envs/torch-base/bin "
        f"/bin/bash -lc {shlex.quote(task['final_command'])}",
    ]
    for index in (1, 2):
        log = run_dir / f"calibration-{index}.log"
        with log.open("wb") as stream:
            finished = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=False)
        if finished.returncode != 0 or not output.is_file():
            raise SystemExit(f"calibration {index} failed; inspect {log}")
        result = json.loads(output.read_text())
        shutil.copy2(output, run_dir / f"calibration-{index}.json")
        if result.get("exact") is not True or result.get("accepted") is True:
            raise SystemExit(f"unchanged control {index} violated correctness/noise gate")
        print(f"{args.task} control {index}: exact, rejected, "
              f"speedup={result.get('speedup'):.4f}, bar={result.get('benefit_bar'):.4f}",
              flush=True)
    print(f"calibration evidence: {run_dir}")


if __name__ == "__main__":
    main()
