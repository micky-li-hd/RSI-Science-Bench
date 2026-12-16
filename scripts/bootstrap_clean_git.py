#!/usr/bin/env python3
"""Create baseline-only Git snapshots where a frozen workload requires HEAD.

The source project's historical .git directory must already have been removed
by artifact-only preparation. This creates no ancestor or optimization history.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import pwd
import grp
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--destination-root", type=Path,
                        default=Path("/data/rsi-official-20261122"),
                        help="parent of model-row workspaces")
    parser.add_argument("--repo-subdir", type=Path, default=Path("."),
                        help="repository location inside reference/candidate (HyenaDNA: hyena-dna)")
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    destination_root = args.destination_root.resolve()
    if destination_root == Path("/") or not workspace.is_relative_to(destination_root):
        parser.error("workspace must be beneath the destination root")
    if args.repo_subdir.is_absolute() or ".." in args.repo_subdir.parts:
        parser.error("repo-subdir must stay within reference/candidate")
    uid = pwd.getpwnam("rsiagent").pw_uid
    gid = grp.getgrnam("rsiagent").gr_gid
    for name in ("reference", "candidate"):
        tree = workspace / name / args.repo_subdir
        if not tree.is_dir() or (tree / ".git").exists():
            parser.error(f"missing clean tree or Git history still present: {tree}")
        subprocess.run(["git", "init", "--quiet", str(tree)], check=True)
        safe = ["git", "-c", f"safe.directory={tree}", "-C", str(tree)]
        subprocess.run([*safe, "add", "-A"], check=True)
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "RSI Science Bench",
            "GIT_AUTHOR_EMAIL": "baseline@invalid.example",
            "GIT_COMMITTER_NAME": "RSI Science Bench",
            "GIT_COMMITTER_EMAIL": "baseline@invalid.example",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+0000",
            "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+0000",
        }
        subprocess.run([*safe, "commit", "--quiet", "--allow-empty", "-m", "Frozen baseline"], env=env, check=True)
        for item in (tree / ".git", *(tree / ".git").rglob("*")):
            os.chown(item, 0 if name == "reference" else uid, 0 if name == "reference" else gid,
                     follow_symlinks=False)
        print(f"baseline-only Git snapshot created: {tree}")


if __name__ == "__main__":
    main()
