#!/usr/bin/env python3
"""Fail closed unless a trial can see only its own /data paths.

This program runs as the unprivileged agent inside the exact namespaces that
will be used for the real harness. It does not inspect or print secret values.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


VISIBLE_ROOTS = frozenset({"data", "dev", "etc", "opt", "proc", "run", "sys", "usr", "var"})
PROTENIX_ALIAS = Path("/data/rsi-formal-20261121/protenix")


def check_chain(target: Path) -> None:
    parts = target.relative_to("/data").parts
    parent = Path("/data") / parts[0]
    for part in parts[1:]:
        actual = set(os.listdir(parent))
        if actual != {part}:
            raise RuntimeError(f"unexpected /data entries under {parent}: {sorted(actual)}")
        parent /= part


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise RuntimeError("sandbox probe must run as the agent user")
    for target in (args.workspace, args.run_dir):
        if not target.is_dir() or target.is_symlink():
            raise RuntimeError(f"own trial path unavailable: {target}")
    expected_roots = {
        target.relative_to("/data").parts[0] for target in (args.workspace, args.run_dir)
    }
    if args.workspace.name == "protenix":
        # The frozen recipe uses this historical absolute path. It must be
        # an alias of this trial, not the old host tree or a sibling trial.
        if not PROTENIX_ALIAS.is_dir():
            raise RuntimeError("Protenix legacy alias missing")
        if os.stat(PROTENIX_ALIAS).st_dev != os.stat(args.workspace).st_dev or os.stat(PROTENIX_ALIAS).st_ino != os.stat(args.workspace).st_ino:
            raise RuntimeError("Protenix legacy alias points outside this trial")
        mount_options = [
            line.split()[5].split(",")
            for line in Path("/proc/self/mountinfo").read_text().splitlines()
            if line.split()[4] == str(PROTENIX_ALIAS)
        ]
        if len(mount_options) != 1 or "ro" not in mount_options[0]:
            raise RuntimeError("Protenix legacy alias is not a read-only mount")
        expected_roots.add(PROTENIX_ALIAS.relative_to("/data").parts[0])
    if set(os.listdir("/data")) != expected_roots:
        raise RuntimeError("unexpected top-level /data entries")
    for target in (args.workspace, args.run_dir):
        check_chain(target)
    if args.workspace.name == "protenix":
        check_chain(PROTENIX_ALIAS)
    for entry in Path("/").iterdir():
        if entry.name not in VISIBLE_ROOTS and entry.is_dir() and not entry.is_symlink() and os.listdir(entry):
            raise RuntimeError(f"host root directory remains visible: {entry}")
    for hidden in ("/root", "/home", "/run/rsi-science-relay", "/run/secrets", "/run/user", "/var/log", "/var/tmp", "/dev/shm"):
        path = Path(hidden)
        if path.is_dir() and os.listdir(path):
            raise RuntimeError(f"host path remains visible: {hidden}")
    print("SANDBOX_ISOLATION_PASS", flush=True)


if __name__ == "__main__":
    main()
