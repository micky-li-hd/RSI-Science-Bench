#!/usr/bin/env python3
"""Verify a privately transferred frozen-task bundle before preparation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from prepare_official_row import SOURCES


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--projects", nargs="+", choices=tuple(SOURCES),
                        default=list(SOURCES))
    args = parser.parse_args()
    root = args.source_root.resolve()
    for project in args.projects:
        project_root = root / project
        manifest_path = project_root / "MANIFEST.sha256.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise SystemExit(f"missing manifest: {manifest_path}")
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("schema_version") != 1 or manifest.get("project") != project:
            raise SystemExit(f"wrong manifest schema/project: {manifest_path}")
        files = manifest.get("files")
        links = manifest.get("symlinks")
        if not isinstance(files, dict) or not isinstance(links, dict):
            raise SystemExit(f"malformed manifest: {manifest_path}")
        actual_files = {}
        actual_links = {}
        for path in project_root.rglob("*"):
            relative = str(path.relative_to(project_root))
            if path == manifest_path:
                continue
            if path.is_symlink():
                if not path.resolve().is_relative_to(project_root):
                    raise SystemExit(f"escaping symlink: {path}")
                actual_links[relative] = str(path.readlink())
            elif path.is_file():
                actual_files[relative] = digest(path)
        if actual_files != files or actual_links != links:
            raise SystemExit(f"hash or file-list mismatch: {project}")
        print(f"verified {project}: {len(files)} files, {len(links)} symlinks")


if __name__ == "__main__":
    main()
