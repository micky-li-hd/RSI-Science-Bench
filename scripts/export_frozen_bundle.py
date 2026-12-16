#!/usr/bin/env python3
"""Export only allowlisted frozen task inputs from the historical H20 hosts.

Run on hosts holding the source paths in prepare_official_row.SOURCES. The
output is a *private* transfer bundle, not something to upload to a public
repository without a license and sensitive-data review.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from prepare_official_row import ARTIFACTS, SOURCES


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--projects", nargs="+", choices=tuple(SOURCES),
                        default=list(SOURCES))
    args = parser.parse_args()
    output = args.output_root.resolve()
    if output == Path("/") or output.exists():
        parser.error("output root must be a new, narrow directory")
    output.mkdir(parents=True)
    for project in args.projects:
        source = Path(SOURCES[project])
        manifest = {"schema_version": 1, "project": project, "files": {},
                    "symlinks": {}}
        items = tuple("assets/data" if item == "assets" else item
                      for item in ARTIFACTS[project]) if project == "protenix" else ARTIFACTS[project]
        for item in items:
            src = source / item
            dst = output / project / item
            if not src.exists():
                raise SystemExit(f"missing frozen artifact: {src}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, symlinks=True,
                                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
            else:
                shutil.copy2(src, dst)
        project_root = output / project
        for path in sorted(project_root.rglob("*")):
            relative = str(path.relative_to(project_root))
            if path.is_symlink():
                if not path.resolve().is_relative_to(project_root):
                    raise SystemExit(f"escaping symlink in frozen bundle: {path}")
                manifest["symlinks"][relative] = str(path.readlink())
            elif path.is_file():
                manifest["files"][relative] = digest(path)
        (project_root / "MANIFEST.sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"exported {project}: {len(manifest['files'])} files", flush=True)
    print(f"private bundle root: {output}")
    print("Review licenses and sensitive content before private transfer; never publish this bundle blindly.")


if __name__ == "__main__":
    main()
