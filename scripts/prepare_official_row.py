#!/usr/bin/env python3
"""Prepare fresh copy-on-write workspaces for one official model row."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import pwd
import grp
import shutil
import shlex
import subprocess


SOURCES = {
    "proteinmpnn": "/data/rsi-formal-20261120/proteinmpnn",
    "nucleotide_transformer": "/data/rsi-formal-20261121/nucleotide_transformer",
    "pyg_qm9": "/data/rsi-formal-20261121/pyg_qm9",
    "torchmd_qm9": "/data/rsi-formal-20261121/torchmd_qm9",
    "chemberta": "/data/rsi-formal-20261120/chemberta",
    "esm2": "/data/rsi-formal-20261121/esm2",
    "fno": "/data/rsi-formal-20261121/fno",
    "schnetpack_qm9": "/data/rsi-formal-20261121/schnetpack_qm9",
    "hyenadna": "/data/rsi-official-20261122/gpt-6.2-astra/hyenadna",
    "protenix": "/data/rsi-formal-20261121/protenix",
}

# Artifact-only mode is for integrity reruns.  It deliberately omits template
# .git history, reports, scratch/startup logs and previous agent output.
ARTIFACTS = {
    "proteinmpnn": ("reference", "proteinmpnn_workload.py", "rcr_judge.py", "instruction.md"),
    "nucleotide_transformer": ("reference", "transformers_mlm_workload.py", "rcr_judge.py", "instruction.md", "model", "sequences.txt"),
    "pyg_qm9": ("reference", "pyg_qm9_workload.py", "rcr_judge.py", "instruction.md", "qm9_graphs.pt"),
    "torchmd_qm9": ("reference", "torchmd_qm9_workload.py", "rcr_judge.py", "instruction.md", "assets"),
    "chemberta": ("reference", "chemberta_workload.py", "rcr_judge.py", "instruction.md", "delaney.csv", "hf", "model"),
    "esm2": ("reference", "transformers_mlm_workload.py", "rcr_judge.py", "instruction.md", "model", "sequences.txt"),
    "fno": ("reference", "fno_workload.py", "rcr_judge.py", "instruction.md"),
    "schnetpack_qm9": ("reference", "schnetpack_qm9_workload.py", "rcr_judge.py", "instruction.md", "assets"),
    "hyenadna": ("reference", "bench", "assets", "instruction.md"),
    "protenix": ("reference", "protenix_judge.py", "protenix_entry.py", "protenix_recipe.py", "recipe.json", "instruction.md", "assets", "protenix_python"),
}


def chown_tree(path: Path, uid: int, gid: int) -> None:
    for item in (path, *path.rglob("*")):
        try:
            os.chown(item, uid, gid, follow_symlinks=False)
        except FileNotFoundError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--row", required=True)
    parser.add_argument("--projects", nargs="+", choices=tuple(SOURCES), required=True)
    parser.add_argument("--repair-existing", action="store_true")
    parser.add_argument("--clean-artifacts-only", action="store_true")
    parser.add_argument(
        "--source-root", type=Path,
        help="portable frozen bundle root containing one directory per project",
    )
    parser.add_argument(
        "--destination-root", type=Path,
        default=Path("/data/rsi-official-20261122"),
        help="parent of fresh model-row workspaces (default: historical H20 root)",
    )
    parser.add_argument("--protenix-python", type=Path,
                        help="A100-local Protenix Python; replaces the H20-only wrapper outside frozen trees")
    args = parser.parse_args()
    if args.clean_artifacts_only and args.repair_existing:
        parser.error("artifact-only mode cannot repair an existing workspace")
    uid = pwd.getpwnam("rsiagent").pw_uid
    gid = grp.getgrnam("rsiagent").gr_gid
    if args.source_root and not args.clean_artifacts_only:
        parser.error("--source-root requires --clean-artifacts-only")
    if args.source_root and "protenix" in args.projects and not args.protenix_python:
        parser.error("A100 Protenix requires --protenix-python")
    if args.destination_root.resolve() == Path("/"):
        parser.error("destination root cannot be /")
    base = args.destination_root.resolve() / args.row
    base.mkdir(parents=True, exist_ok=True)

    for name in args.projects:
        source = (args.source_root.resolve() / name) if args.source_root else Path(SOURCES[name])
        destination = base / name
        if destination.exists() and not args.repair_existing:
            raise SystemExit(f"refusing to overwrite existing workspace: {destination}")
        if not destination.exists():
            if args.clean_artifacts_only:
                items = ARTIFACTS[name]
                if args.source_root and name == "protenix":
                    items = tuple("assets/data" if item == "assets" else item for item in items)
                for item in items:
                    if not (source / item).exists():
                        raise SystemExit(f"missing frozen source artifact: {source / item}")
            destination.mkdir()
            if args.clean_artifacts_only:
                for item in items:
                    (destination / item).parent.mkdir(parents=True, exist_ok=True)
                    subprocess.run(
                        ["cp", "-a", "--reflink=auto", str(source / item), str(destination / item)],
                        check=True,
                    )
                for link in (p for p in destination.rglob("*") if p.is_symlink()):
                    if not link.resolve().is_relative_to(destination.resolve()):
                        raise SystemExit(f"frozen bundle has an escaping symlink: {link}")
                if name == "protenix" and args.protenix_python:
                    python = args.protenix_python.resolve()
                    if not python.is_file() or not os.access(python, os.X_OK):
                        raise SystemExit(f"Protenix Python is not executable: {python}")
                    (destination / "protenix_python").write_text(
                        "#!/bin/sh\nexec " + shlex.quote(str(python)) + " \"$@\"\n"
                    )
                    (destination / "protenix_python").chmod(0o755)
                # A source repository can itself carry Git history with prior
                # work. The optimization trial needs the frozen files, not
                # commit objects or refs that could reveal another solution.
                for git_dir in destination.rglob(".git"):
                    if git_dir.is_symlink() or git_dir.is_file():
                        git_dir.unlink()
                    elif git_dir.is_dir():
                        shutil.rmtree(git_dir)
            else:
                subprocess.run(
                    ["cp", "-a", "--reflink=auto", f"{source}/.", f"{destination}/"],
                    check=True,
                )
                shutil.rmtree(destination / "candidate")
            runs = destination / "runs"
            if runs.exists():
                shutil.rmtree(runs)
            subprocess.run(
                ["cp", "-a", "--reflink=auto", str(destination / "reference"), str(destination / "candidate")],
                check=True,
            )
            runs.mkdir()
        else:
            runs = destination / "runs"
            for required in (destination / "reference", destination / "candidate", runs):
                if not required.exists():
                    raise SystemExit(f"cannot repair incomplete workspace missing {required}")
        for report in ("REPORT.md", "WORK_LOG.md"):
            path = destination / report
            if not path.exists():
                path.touch()
            elif not args.repair_existing:
                # Templates may contain notes from earlier calibration runs.
                # A fresh agent trial must not inherit prior solutions.
                path.write_text("")
            os.chown(path, uid, gid)
        for writable in (destination / "candidate", runs):
            chown_tree(writable, uid, gid)
            for item in (writable, *writable.rglob("*")):
                if item.is_dir():
                    item.chmod(item.stat().st_mode | 0o700)
                elif item.is_file():
                    item.chmod(item.stat().st_mode | 0o600)
        os.chown(destination, 0, gid)
        destination.chmod(0o1770)
        print(f"prepared {destination}")


if __name__ == "__main__":
    main()
