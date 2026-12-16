#!/usr/bin/env python3
"""Hide other RSI trials from one agent or verifier process.

Run this as root *inside* ``unshare -m -p -f --mount-proc``.  The host mounts
are never changed: propagation is made private before any mount operation.
Only this trial's workspace and supervisor run directory are rebound under a
fresh /data. All non-runtime top-level host directories (including shared
cluster mounts) are masked, as are host homes, credentials, and scratch. A
failed mount aborts before the agent starts.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


# Runtime roots needed by CUDA, Python, the harness, and ordinary Linux tools.
# Every other top-level directory is hidden, regardless of its host-specific
# name (e.g. jizhicfs, workspace, or a newly attached Ceph mount).
VISIBLE_ROOTS = frozenset({"data", "dev", "etc", "opt", "proc", "run", "sys", "usr", "var"})
PROTENIX_LEGACY_PATH = Path("/data/rsi-formal-20261121/protenix")


def checked(command: list[str]) -> None:
    subprocess.run(command, check=True)


def mask_dir(path: Path, *, mode: str = "0755") -> None:
    """Hide host-side content without changing mounts outside this namespace."""
    if path.is_dir():
        checked(["mount", "-t", "tmpfs", "-o", f"mode={mode},nosuid,nodev", "tmpfs", str(path)])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or os.geteuid() != 0:
        parser.error("requires root and a command after --")

    sources = (args.workspace, args.run_dir)
    for source in sources:
        if not source.is_dir() or source.is_symlink():
            parser.error(f"source is not a real directory: {source}")
        if not source.is_absolute() or not source.is_relative_to(Path("/data")):
            parser.error(f"source must be beneath /data: {source}")
    if sources[0] == sources[1] or sources[0] in sources[1].parents or sources[1] in sources[0].parents:
        parser.error("workspace and run directory must not overlap")

    checked(["mount", "--make-rprivate", "/"])
    stages = [Path(tempfile.mkdtemp(prefix="rsi-isolate-", dir="/tmp")) for _ in sources]
    try:
        for source, stage in zip(sources, stages):
            checked(["mount", "--bind", str(source), str(stage)])
        checked(["mount", "-t", "tmpfs", "-o", "mode=0755,nosuid,nodev", "tmpfs", "/data"])
        for source, stage in zip(sources, stages):
            source.mkdir(parents=True, exist_ok=True)
            checked(["mount", "--bind", str(stage), str(source)])
        if args.workspace.name == "protenix":
            # The frozen recipe and instruction contain this old absolute
            # path. Expose only this trial's own workspace there, never the
            # historical host directory or another trial's files.
            PROTENIX_LEGACY_PATH.mkdir(parents=True, exist_ok=True)
            checked(["mount", "--bind", str(args.workspace), str(PROTENIX_LEGACY_PATH)])
            checked(["mount", "-o", "remount,bind,ro", str(PROTENIX_LEGACY_PATH)])
        for stage in stages:
            checked(["umount", str(stage)])
            stage.rmdir()
        for entry in Path("/").iterdir():
            if entry.name not in VISIBLE_ROOTS and entry.is_dir() and not entry.is_symlink():
                mask_dir(entry, mode="1777" if entry.name == "tmp" else "0755")
        for hidden in (Path("/root"), Path("/home"), Path("/run/rsi-science-relay")):
            mask_dir(hidden)
        for hidden in (Path("/run/secrets"), Path("/run/user"), Path("/var/log")):
            mask_dir(hidden)
        for scratch in (Path("/var/tmp"), Path("/dev/shm")):
            mask_dir(scratch, mode="1777")
        os.execvp(command[0], command)
    except BaseException:
        # The namespace is discarded on exit; cleanup here only removes
        # staging directories from the host /tmp when setup failed.
        for stage in stages:
            if stage.exists():
                subprocess.run(["umount", str(stage)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    stage.rmdir()
                except OSError:
                    pass
        raise


if __name__ == "__main__":
    main()
