#!/usr/bin/env python3
"""Build a private Harbor task from a verified frozen science workload.

The generated directory contains licensed/private fixtures. Keep it outside
the public checkout and never commit or upload it as a GitHub artifact.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from prepare_official_row import ARTIFACTS


ROOT = Path(__file__).resolve().parent
TASKS = json.loads((ROOT / "a100_tasks.json").read_text())
# A two-card reservation is not a two-rank training workload. The frozen
# commands in a100_tasks.json are nine one-GPU tasks and one eight-GPU task.
# Add a task here only after its two-rank workload, reference and independent
# verifier have been implemented and calibrated on two A100s.
READY_TWO_GPU_TASKS: frozenset[str] = frozenset()


def copy_item(source: Path, destination: Path) -> None:
    if source.is_symlink():
        raise ValueError(f"top-level symlink is not allowed: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, destination, symlinks=True)
    else:
        shutil.copy2(source, destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(TASKS), required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", required=True,
                        help="operator-built A100 task image pinned as registry/name@sha256:...")
    parser.add_argument("--api-host", required=True,
                        help="sole DNS host allowed for agent inference; no scheme or port")
    parser.add_argument("--gpus", type=int, default=2)
    args = parser.parse_args()

    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-fA-F]{64}", args.image):
        parser.error("--image must be an immutable digest-pinned image")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", args.api_host) or args.api_host in {"localhost", "127.0.0.1"}:
        parser.error("--api-host must be a reachable relay DNS name, not loopback or a URL")
    if args.gpus != 2:
        parser.error("the A100-DDP-v2 track requires exactly two GPUs per task")
    if args.task not in READY_TWO_GPU_TASKS:
        parser.error(
            f"{args.task} has no calibrated two-rank A100-DDP-v2 workload and verifier yet; "
            "the historical command must not be labeled a two-GPU result"
        )
    bundle = args.bundle.resolve(strict=True)
    destination = args.output.resolve()
    source_checkout = ROOT.parent
    if (destination == Path("/") or destination.exists()
            or destination == bundle or bundle in destination.parents
            or destination == source_checkout or source_checkout in destination.parents):
        parser.error("--output must be a new, narrow private directory")
    subprocess.run([sys.executable, str(ROOT / "verify_frozen_bundle.py"),
                    "--source-root", str(bundle), "--projects", args.task], check=True)
    source = bundle / args.task
    destination.mkdir(parents=True)
    agent_root = destination / "environment" / "workspace"
    verifier_root = destination / "tests" / "private"
    agent_root.mkdir(parents=True)
    verifier_root.mkdir(parents=True)
    for name in ARTIFACTS[args.task]:
        copy_item(source / name, agent_root / name)
        copy_item(source / name, verifier_root / name)
    copy_item(source / "MANIFEST.sha256.json", verifier_root / "MANIFEST.sha256.json")
    shutil.copytree(agent_root / "reference", agent_root / "candidate", symlinks=True)
    (agent_root / "runs").mkdir()
    for name in ("REPORT.md", "WORK_LOG.md"):
        (agent_root / name).write_text("")
    (destination / "instruction.md").write_bytes((source / "instruction.md").read_bytes())

    (destination / "environment" / "Dockerfile").write_text(
        f"FROM {args.image}\n"
        "COPY workspace/ /workspace/\n"
        "WORKDIR /workspace\n"
        "RUN test -d /workspace/candidate && test -f /workspace/instruction.md\n"
    )
    (destination / "tests" / "Dockerfile").write_text(
        f"FROM {args.image}\n"
        "COPY private/ /private/\n"
        "COPY run_verifier.py /tests/run_verifier.py\n"
        "COPY test.sh /tests/test.sh\n"
        "RUN chmod 755 /tests/test.sh && mkdir -p /workspace /logs/verifier\n"
        "WORKDIR /private\n"
    )
    shutil.copy2(ROOT / "harbor_verifier.py", destination / "tests" / "run_verifier.py")
    (destination / "tests" / "task-contract.json").write_text(
        json.dumps({
            "task": args.task,
            "track": "a100-ddp-v2",
            "required_world_size": 2,
            "final_command": TASKS[args.task]["final_command"],
        }, indent=2) + "\n"
    )
    with (destination / "tests" / "Dockerfile").open("a") as stream:
        stream.write("COPY task-contract.json /tests/task-contract.json\n")
    (destination / "tests" / "test.sh").write_text(
        "#!/bin/sh\nset -eu\n"
        f"exec /opt/conda/envs/torch-base/bin/python /tests/run_verifier.py {args.task}\n"
    )
    (destination / "tests" / "test.sh").chmod(0o755)
    (destination / "task.toml").write_text(
        'schema_version = "1.4"\n'
        'artifacts = ["/workspace/candidate", "/workspace/REPORT.md", "/workspace/WORK_LOG.md"]\n'
        '\n[task]\n'
        f'name = "rsi-science/{args.task}-a100-two-gpu"\n'
        'description = "Science training optimization; isolated A100 first-user track"\n'
        'authors = []\n'
        '\n[agent]\n'
        'timeout_sec = 36000.0\n'
        '\n[verifier]\n'
        'environment_mode = "separate"\n'
        'network_mode = "no-network"\n'
        'timeout_sec = 7200.0\n'
        '\n[verifier.environment]\n'
        'network_mode = "no-network"\n'
        'workdir = "/private"\n'
        f'gpus = {args.gpus}\n'
        'gpu_types = ["A100"]\n'
        '\n[environment]\n'
        'workdir = "/workspace"\n'
        'network_mode = "allowlist"\n'
        f'allowed_hosts = ["{args.api_host}"]\n'
        f'gpus = {args.gpus}\n'
        'gpu_types = ["A100"]\n'
    )
    print(f"private Harbor task ready: {destination}")
    print("Contains frozen data; do not commit or publish this generated directory.")


if __name__ == "__main__":
    main()
