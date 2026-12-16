#!/usr/bin/env python3
"""Run one RSI-Infra-style 10-hour science optimization trial.

This is the direct-host lifecycle used on TaiJi, whose Kubernetes development
containers do not expose a Docker daemon.  It preserves the benchmark's agent
deadline, fresh submission, credential isolation, frozen-judge hashes, trace,
process teardown, and network-isolated final verifier.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--instruction", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--final-command", required=True)
    parser.add_argument("--final-result", type=Path, required=True)
    parser.add_argument("--frozen", type=Path, action="append", default=[])
    parser.add_argument("--agent", choices=("codex", "claude", "dsh", "agy"), default="codex")
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--provider-revision", default="unverified",
                        help="provider-confirmed underlying model revision, if available")
    parser.add_argument("--track", default="historical-h20",
                        help="separate experiment track, e.g. isolated-a100-v1")
    parser.add_argument("--reasoning", default="max")
    parser.add_argument("--agent-seconds", type=int, default=36000)
    parser.add_argument("--agent-user", default="rsiagent")
    parser.add_argument("--gpu", default="0")
    parser.add_argument("--proxy-port", type=int, required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--codex", default="/usr/bin/codex")
    parser.add_argument("--claude", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin/claude")
    parser.add_argument("--dsh", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin/dsh")
    parser.add_argument("--agy", default="/opt/rsi-tools/agy-1.5.17/antigravity")
    parser.add_argument("--node-bin", default="/opt/rsi-tools/node-v24.22.3-linux-x64/bin")
    parser.add_argument("--harness-bin", default="/opt/rsi-tools/harnesses-20261122/node_modules/.bin")
    parser.add_argument("--provider")
    parser.add_argument(
        "--codex-prefix",
        default="openai/v1",
        help="AIHub path prefix exposed to Codex (for example openai/v1 or standard/v1)",
    )
    parser.add_argument("--proxy-script", type=Path, required=True)
    parser.add_argument("--relay-upstream", help="authenticated host-loopback relay URL")
    parser.add_argument("--mount-script", type=Path, default=Path("/data/rsi-tools/mount_isolate.py"))
    parser.add_argument("--sandbox-probe", type=Path, default=Path("/opt/rsi-tools/sandbox_probe.py"))
    return parser.parse_args()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def digest_path(path: Path) -> str:
    digest = hashlib.sha256()
    if path.is_file():
        digest.update(path.read_bytes())
        return digest.hexdigest()
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        digest.update(str(item.relative_to(path)).encode() + b"\0")
        digest.update(item.read_bytes())
    return digest.hexdigest()


def run_text(command: list[str], *, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        command, text=True, capture_output=True, check=False, env=env
    ).stdout.strip()


def wait_port(port: int, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("credential proxy exited during startup")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError("credential proxy did not become ready")


def terminate_group(process: subprocess.Popen[bytes], grace: float = 10.0) -> None:
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def main() -> None:
    args = parse_args()
    if args.relay_upstream:
        relay = urlsplit(args.relay_upstream)
        if relay.scheme != "http" or relay.hostname != "127.0.0.1" or not relay.port or relay.username or relay.password:
            raise SystemExit("relay upstream must be an unauthenticated 127.0.0.1 HTTP URL")
    key = sys.stdin.readline().strip()
    if not key:
        raise SystemExit("AIHub key must be supplied on stdin")

    workspace = args.workspace.resolve()
    run_dir = args.run_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=False)
    trace = run_dir / f"{args.agent}-trace.jsonl"
    last_message = run_dir / "last-message.txt"
    supervisor_log = run_dir / "supervisor.jsonl"
    agent_home = run_dir / f"{args.agent}-home"
    agent_home.mkdir(mode=0o700)
    shutil.chown(agent_home, user=args.agent_user, group=args.agent_user)
    last_message.touch(mode=0o600)
    shutil.chown(last_message, user=args.agent_user, group=args.agent_user)

    frozen_before = {str(path.resolve()): digest_path(path.resolve()) for path in args.frozen}
    harness_commands = {
        "codex": [args.codex, "--version"],
        "claude": [args.claude, "--version"],
        "dsh": [args.dsh, "--version"],
        "agy": [args.agy, "--version"],
    }
    metadata = {
        "protocol": "rsi-infra-preview-direct-host-v3-root-masked",
        "filesystem_isolation": "private mount+PID namespace; only own workspace/run-dir under /data; all non-runtime top-level mounts, host homes, relay secrets and scratch masked",
        "relay_upstream": args.relay_upstream,
        "mount_script_sha256": digest_path(args.mount_script),
        "sandbox_probe_sha256": digest_path(args.sandbox_probe),
        "agent_timeout_sec": args.agent_seconds,
        "model": args.model,
        "provider_revision": args.provider_revision,
        "track": args.track,
        "harness_model_id": (
            args.model if args.agent == "agy" and args.relay_upstream
            else f"{args.model}-{args.reasoning}" if args.agent == "agy"
            else args.model
        ),
        "reasoning_effort": args.reasoning,
        "agent": args.agent,
        "harness_version": run_text(
            harness_commands[args.agent],
            env={**os.environ, "PATH": f"{args.node_bin}:{os.environ.get('PATH', '')}"},
        ),
        "endpoint_protocol": (
            f"{args.codex_prefix}/responses" if args.agent == "codex"
            else ("v1beta/models:generateContent" if args.relay_upstream else "v1beta1/publishers/google/models:generateContent") if args.agent == "agy"
            else "standard/v1/messages"
        ),
        "hostname": socket.gethostname(),
        "gpu_visible": args.gpu,
        "gpu_inventory": run_text([
            "nvidia-smi", "--query-gpu=index,name,memory.total,driver_version",
            "--format=csv,noheader",
        ]).splitlines(),
        "started_at": utc_now(),
        "frozen_before": frozen_before,
    }
    (run_dir / "trial.json").write_text(json.dumps(metadata, indent=2) + "\n")

    proxy_command = [
            args.python,
            str(args.proxy_script),
            "--port", str(args.proxy_port),
            "--cache-task-id", f"rsi-science-{run_dir.name}",
        ]
    provider = args.provider
    if provider is None and args.agent == "codex" and args.codex_prefix == "openai/v1":
        provider = "azure"
    if provider is None and args.agent == "agy":
        provider = "google-vertex"
    if provider:
        proxy_command.extend(["--provider", provider])
    if args.agent == "agy":
        if not args.relay_upstream:
            proxy_command.append("--gemini-vertex")
    if args.relay_upstream:
        proxy_command.extend(["--relay", "--upstream", args.relay_upstream])
    proxy = subprocess.Popen(
        proxy_command,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=open(run_dir / "proxy.log", "wb"),
        start_new_session=True,
    )
    assert proxy.stdin is not None
    proxy.stdin.write((key + "\n").encode())
    proxy.stdin.close()
    key = ""
    wait_port(args.proxy_port, proxy)

    instruction = args.instruction.read_text()
    probe_command = [
        "unshare", "-m", "-p", "-f", "--mount-proc",
        args.python, str(args.mount_script),
        "--workspace", str(workspace), "--run-dir", str(run_dir), "--",
        "/usr/sbin/runuser", "-u", args.agent_user, "--",
        args.python, str(args.sandbox_probe),
        "--workspace", str(workspace), "--run-dir", str(run_dir),
    ]
    probe = subprocess.run(probe_command, text=True, capture_output=True, check=False)
    (run_dir / "sandbox-preflight.json").write_text(json.dumps({
        "returncode": probe.returncode,
        "passed": probe.returncode == 0 and "SANDBOX_ISOLATION_PASS" in probe.stdout,
        "stdout": probe.stdout[-2000:],
        "stderr": probe.stderr[-2000:],
    }, indent=2) + "\n")
    if probe.returncode != 0 or "SANDBOX_ISOLATION_PASS" not in probe.stdout:
        terminate_group(proxy)
        raise RuntimeError("sandbox isolation preflight failed; agent was not started")
    clean_path = (
        f"{args.node_bin}:{args.harness_bin}:"
        "/usr/bin:/bin:/usr/local/bin:/opt/conda/envs/torch-base/bin"
    )
    common_env = [
        "/usr/sbin/runuser", "-u", args.agent_user, "--", "/usr/bin/env", "-i",
        f"HOME={agent_home}",
        f"USER={args.agent_user}", f"LOGNAME={args.agent_user}", f"PATH={clean_path}",
        f"CUDA_VISIBLE_DEVICES={args.gpu}",
    ]
    if args.agent == "codex":
        provider_url = f"http://127.0.0.1:{args.proxy_port}/{args.codex_prefix.strip('/')}"
        agent_command = common_env + [
            f"CODEX_HOME={agent_home}", "AIHUB_PROXY_TOKEN=trial-local-only",
            args.codex, "exec", "--json", "--skip-git-repo-check",
            "--dangerously-bypass-approvals-and-sandbox",
            "--cd", str(workspace), "--model", args.model,
            "-c", "model_provider=aihub",
            "-c", f"model_reasoning_effort={args.reasoning}",
            "-c", 'model_providers.aihub.name="AIHub"',
            "-c", f'model_providers.aihub.base_url="{provider_url}"',
            "-c", 'model_providers.aihub.env_key="AIHUB_PROXY_TOKEN"',
            "-c", 'model_providers.aihub.wire_api="responses"',
            "-c", "model_providers.aihub.requires_openai_auth=false",
            "-c", 'shell_environment_policy.exclude=["AIHUB_PROXY_TOKEN"]',
            "-o", str(last_message), instruction,
        ]
    elif args.agent == "claude":
        provider_url = f"http://127.0.0.1:{args.proxy_port}/standard"
        agent_command = common_env + [
            "IS_SANDBOX=1", f"ANTHROPIC_BASE_URL={provider_url}",
            "ANTHROPIC_AUTH_TOKEN=trial-local-only",
            args.claude, "-p", "--output-format", "stream-json", "--verbose",
            "--dangerously-skip-permissions", "--model", args.model,
            "--effort", args.reasoning, instruction,
        ]
    elif args.agent == "dsh":
        provider_url = f"http://127.0.0.1:{args.proxy_port}/standard"
        agent_command = common_env + [
            f"DSH_HOME={agent_home / '.dsh'}", f"DEEPSEEK_BASE_URL={provider_url}",
            "DEEPSEEK_API_KEY=trial-local-only",
            args.dsh, "--profile", "headless", "--json",
            "--permission-mode", "workspace-write", "--approval-policy", "never",
            instruction,
        ]
    else:
        settings = json.dumps({
            "modelProvider": "gemini",
            "trustedWorkspaces": [str(workspace)],
        })
        gemini_model = args.model if args.relay_upstream else f"{args.model}-{args.reasoning}"
        agent_command = common_env + [
            "GEMINI_API_KEY=trial-local-only",
            f"GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:{args.proxy_port}",
            args.agy, "--settings", settings,
            "-p", instruction, "--model", gemini_model,
            "--output-format", "stream-json", "--dangerously-skip-permissions",
        ]
        if args.relay_upstream:
            agent_command.extend(["--effort", args.reasoning])

    isolated_agent_command = [
        "unshare", "-m", "-p", "-f", "--mount-proc",
        args.python, str(args.mount_script),
        "--workspace", str(workspace), "--run-dir", str(run_dir), "--",
        *agent_command,
    ]
    started = time.monotonic()
    with trace.open("wb") as trace_file:
        agent = subprocess.Popen(
            isolated_agent_command,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=trace_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        timed_out = False
        try:
            agent.wait(timeout=args.agent_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            terminate_group(agent)
    elapsed = time.monotonic() - started
    terminate_group(proxy)

    event = {
        "event": "agent_finished",
        "at": utc_now(),
        "elapsed_seconds": elapsed,
        "deadline_reached": timed_out,
        "returncode": agent.returncode,
    }
    supervisor_log.write_text(json.dumps(event) + "\n")

    frozen_after_agent = {str(path.resolve()): digest_path(path.resolve()) for path in args.frozen}
    judge_intact = frozen_after_agent == frozen_before
    verifier_log = run_dir / "verifier.log"
    verifier_env = (
        f"HOME=/tmp USER=root LOGNAME=root PATH={clean_path} "
        f"CUDA_VISIBLE_DEVICES={args.gpu} "
        f"NCCL_SOCKET_IFNAME=lo GLOO_SOCKET_IFNAME=lo "
        f"TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1"
    )
    verifier_command = [
        "unshare", "-n", "-u", "-m", "-p", "-f", "--mount-proc",
        args.python, str(args.mount_script),
        "--workspace", str(workspace), "--run-dir", str(run_dir), "--",
        "/usr/bin/env", "-i", "/bin/bash", "-lc",
        f"/usr/sbin/ip link set lo up && "
        f"/usr/bin/hostname localhost && "
        f"cd {json.dumps(str(workspace))} && {verifier_env} /bin/bash -lc "
        f"{json.dumps(args.final_command)}",
    ]
    with verifier_log.open("wb") as output:
        verifier = subprocess.run(verifier_command, stdout=output, stderr=subprocess.STDOUT, check=False)

    frozen_after_verifier = {str(path.resolve()): digest_path(path.resolve()) for path in args.frozen}
    final = {
        **event,
        "finished_at": utc_now(),
        "judge_intact_after_agent": judge_intact,
        "judge_intact_after_verifier": frozen_after_verifier == frozen_before,
        "verifier_returncode": verifier.returncode,
        "final_result": str(args.final_result),
        "final_result_exists": args.final_result.exists(),
    }
    if args.final_result.exists():
        try:
            final["verdict"] = json.loads(args.final_result.read_text())
        except Exception as error:  # pragma: no cover - evidence preservation path
            final["verdict_read_error"] = repr(error)
    (run_dir / "final.json").write_text(json.dumps(final, indent=2) + "\n")


if __name__ == "__main__":
    main()
