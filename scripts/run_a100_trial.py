#!/usr/bin/env python3
"""Run one isolated A100 trial from a clean, frozen workspace.

The relay credential is read by formal_trial.py from stdin. This launcher never
accepts it as an argument or writes it to disk. Run serially in a persistent
terminal (e.g. screen); the supervisor retains failed attempts as evidence.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent.parent
TASKS = json.loads((ROOT / "scripts/a100_tasks.json").read_text())
MODELS = json.loads((ROOT / "scripts/a100_models.json").read_text())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--row", choices=tuple(MODELS), required=True)
    parser.add_argument("--task", choices=tuple(TASKS), required=True)
    parser.add_argument("--provider-revision", required=True,
                        help="actual underlying revision confirmed by the provider")
    parser.add_argument("--upstream", required=True,
                        help="authenticated relay listening on host loopback")
    parser.add_argument("--work-root", type=Path,
                        default=Path("/data/rsi-a100-workspaces"))
    parser.add_argument("--run-root", type=Path,
                        default=Path("/data/rsi-a100-runs"))
    parser.add_argument("--gpu", help="visible GPU index, or 8 comma-separated indices for Protenix")
    parser.add_argument("--proxy-port", type=int, default=18200)
    parser.add_argument("--python", default="/opt/conda/envs/torch-base/bin/python")
    parser.add_argument("--codex", default="/usr/bin/codex")
    parser.add_argument("--claude", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin/claude")
    parser.add_argument("--dsh", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin/dsh")
    parser.add_argument("--agy", default="/opt/rsi-tools/agy-1.5.17/antigravity")
    parser.add_argument("--node-bin", default="/opt/rsi-tools/node-v24.22.3-linux-x64/bin")
    parser.add_argument("--harness-bin", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    model = MODELS[args.row]
    task = TASKS[args.task]
    relay = urlsplit(args.upstream)
    if relay.scheme != "http" or relay.hostname != "127.0.0.1" or not relay.port or relay.username or relay.password:
        parser.error("--upstream must be an unauthenticated 127.0.0.1 HTTP URL")
    if args.provider_revision.strip().lower() in {"unknown", "unverified", "latest", "?"}:
        parser.error("record the provider-confirmed underlying model revision")
    required = model.get("required_revision")
    if required and args.provider_revision != required:
        parser.error(f"{args.row} requires revision {required!r}; use a separate track for a newer model")
    gpu = args.gpu or task["gpu"]
    gpu_indices = gpu.split(",")
    if not all(index.isdigit() for index in gpu_indices):
        parser.error("--gpu must contain numeric CUDA device indices")
    if args.task == "protenix" and len(gpu_indices) != 8:
        parser.error("Protenix requires eight GPUs on one node")
    if args.task != "protenix" and len(gpu_indices) != 1:
        parser.error("this task uses one GPU")

    workspace = args.work_root.resolve() / args.row / args.task
    run_dir = args.run_root.resolve() / args.row / args.task
    if not workspace.is_dir() or run_dir.exists():
        parser.error("clean workspace missing or run directory already exists; never overwrite a trial")
    if any(not (workspace / name).is_file() or (workspace / name).stat().st_size
           for name in ("REPORT.md", "WORK_LOG.md")):
        parser.error("workspace contains a nonempty report from another attempt")
    frozen = [workspace / item for item in task["frozen"]]
    if any(not item.exists() for item in frozen):
        parser.error("frozen artifact missing; check the private bundle and workspace preparation")
    for item in (ROOT / "scripts/mount_isolate.py", ROOT / "scripts/sandbox_probe.py"):
        if not item.is_file() or not item.is_relative_to(Path("/opt")):
            parser.error("install this runner under /opt so the sandbox can see its probe")

    command = [
        args.python, str(ROOT / "scripts/formal_trial.py"),
        "--workspace", str(workspace),
        "--instruction", str(workspace / "instruction.md"),
        "--run-dir", str(run_dir),
        "--final-command", task["final_command"],
        "--final-result", str(workspace / task["final_result"]),
        "--agent", model["harness"],
        "--model", model["model"],
        "--provider-revision", args.provider_revision,
        "--track", "isolated-a100-v1",
        "--reasoning", model["reasoning"],
        "--agent-seconds", "36000",
        "--gpu", gpu,
        "--proxy-port", str(args.proxy_port),
        "--python", args.python,
        "--proxy-script", str(ROOT / "scripts/aihub_proxy.py"),
        "--mount-script", str(ROOT / "scripts/mount_isolate.py"),
        "--sandbox-probe", str(ROOT / "scripts/sandbox_probe.py"),
        "--relay-upstream", args.upstream,
        "--codex", args.codex,
        "--claude", args.claude,
        "--dsh", args.dsh,
        "--agy", args.agy,
        "--node-bin", args.node_bin,
        "--harness-bin", args.harness_bin,
    ]
    if model["harness"] == "codex":
        command.extend(("--codex-prefix", "v1"))
    for item in frozen:
        command.extend(("--frozen", str(item)))
    if args.dry_run:
        print(json.dumps({"row": args.row, "task": args.task, "workspace": str(workspace),
                          "run_dir": str(run_dir), "model": model["model"],
                          "harness": model["harness"], "gpu": gpu,
                          "upstream": args.upstream, "agent_seconds": 36000}, indent=2))
        return
    agent_bin = {"codex": args.codex, "claude": args.claude,
                 "dsh": args.dsh, "agy": args.agy}[model["harness"]]
    if not Path(agent_bin).is_file() or not Path(args.python).is_file():
        parser.error("Python or selected harness binary missing; install pinned versions first")
    version = subprocess.run([agent_bin, "--version"], capture_output=True,
                             text=True, check=True,
                             env={**os.environ, "PATH": f"{args.node_bin}:{os.environ.get('PATH', '')}"}).stdout.strip()
    if model["harness_version"] not in version:
        parser.error(f"harness version mismatch: expected {model['harness_version']}, got {version!r}")
    inventory = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    if not inventory or any("A100" not in line for line in inventory):
        parser.error("this track requires NVIDIA A100 GPUs; do not mix hardware")
    if max(map(int, gpu_indices)) >= len(inventory):
        parser.error("GPU assignment exceeds visible A100 inventory")
    if args.task == "protenix" and any(int(inventory[int(i)].split(",")[-1].strip().split()[0]) < 70000 for i in gpu_indices):
        parser.error("Protenix requires 8 A100 80GB devices until a 40GB baseline is independently validated")
    run_dir.parent.mkdir(parents=True, exist_ok=True)
    print(f"starting {args.row}/{args.task} on CUDA_VISIBLE_DEVICES={gpu}", flush=True)
    raise SystemExit(subprocess.call(command, stdin=sys.stdin.buffer))


if __name__ == "__main__":
    main()
