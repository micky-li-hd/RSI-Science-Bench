#!/usr/bin/env python3
"""Prepare versioned science task inputs from public, checksummed sources.

This is deployment-time preparation, NOT an evaluated agent optimization run.
It never contacts an LLM, reads an API key, or authorizes a scored Harbor task.
Python >=3.11; only QM9 materialization additionally needs torch + pinned PyG.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
PROJECTS = {
    "proteinmpnn": "proteinmpnn", "fno": "fno", "pyg_qm9": "pyg",
    "torchmd_qm9": "torchmd", "schnetpack_qm9": "schnetpack",
    "chemberta": "transformers", "esm2": "transformers",
    "nucleotide_transformer": "transformers", "hyenadna": "hyenadna",
    "protenix": "protenix",
}
SOURCE_DIRS = {
    "proteinmpnn": ("training", "helper_scripts"), "fno": ("neuralop",),
    "transformers": ("src",), "pyg": ("torch_geometric",),
    "torchmd": ("torchmdnet",), "schnetpack": ("src",),
    "hyenadna": ("src", "csrc", "configs", "huggingface"),
    "protenix": ("protenix", "runner", "configs", "scripts"),
}
EMBEDDED_INPUTS = {"protein_sequences": HERE.parent / "task_inputs/esm2-reviewed-human64.fasta"}


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def load_lock(path):
    value = json.loads(path.read_text())
    if value.get("schema_version") != 1 or value.get("historical_recovery") is not False:
        raise ValueError("not a versioned public-input release lock")
    for key, item in value["downloads"].items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", key):
            raise ValueError("unsafe download identifier")
        if not re.fullmatch(r"[a-f0-9]{64}", item["sha256"]) or item["bytes"] <= 0:
            raise ValueError("download is not checksum/size locked: " + key)
        if not item["url"].startswith("https://"):
            raise ValueError("only HTTPS public sources are allowed")
    return value


def fetch(lock, key, cache, offline=False):
    item = lock["downloads"][key]
    embedded = EMBEDDED_INPUTS.get(key)
    if embedded is not None and embedded.is_file():
        if embedded.is_symlink() or embedded.stat().st_size != item["bytes"] or sha256(embedded) != item["sha256"]:
            raise ValueError("bundled public input differs from release lock: " + key)
        return embedded
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / key
    if path.is_symlink():
        raise ValueError("cache entry cannot be a symlink: " + key)
    if path.exists():
        if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
            raise ValueError("corrupt cache entry (preserved; not overwritten): " + key)
        return path
    if offline:
        raise ValueError("offline cache missing: " + key)
    print(f"download {key} ({item['bytes'] / 2**20:.1f} MiB)", flush=True)
    # A unique .part file avoids treating interrupted bytes as a completed cache.
    with tempfile.NamedTemporaryFile(dir=cache, prefix=key + ".part-", delete=False) as dst:
        partial = Path(dst.name)
        request = urllib.request.Request(item["url"], headers={"User-Agent": "RSI-Science-Bench-assets/2"})
        with urllib.request.urlopen(request, timeout=120) as src:
            size = 0
            while block := src.read(1024 * 1024):
                size += len(block)
                if size > item["bytes"]:
                    raise ValueError("download exceeds locked size: " + key)
                dst.write(block)
    if partial.stat().st_size != item["bytes"] or sha256(partial) != item["sha256"]:
        raise ValueError("download checksum mismatch; partial retained for diagnosis: " + key)
    partial.replace(path)
    return path


def safe_relative(name):
    part = PurePosixPath(name)
    if part.is_absolute() or ".." in part.parts or "\\" in name or "\x00" in name:
        raise ValueError("unsafe archive path")
    return part


def extract_tar(archive, destination, prefix=None, limit=8 * 1024**3, source_dirs=None):
    """Extract regular files only, never links, devices, ownership or setuid bits."""
    destination.mkdir(parents=True, exist_ok=True)
    count, size, seen = 0, 0, set()
    with tarfile.open(archive, "r:*") as source:
        members = source.getmembers()
        if prefix is None:
            roots = {safe_relative(x.name).parts[0] for x in members if safe_relative(x.name).parts}
            if len(roots) != 1:
                raise ValueError("expected one top-level source directory")
            prefix = next(iter(roots)) + "/"
        for member in members:
            safe_relative(member.name)
            if not member.name.startswith(prefix):
                continue
            relative = safe_relative(member.name[len(prefix):])
            if not relative.parts or member.isdir():
                continue
            # Runtime package directories plus root metadata/licenses. Unused
            # upstream documentation can legitimately contain symlinks; do not
            # import those paths or relax the no-links rule on selected files.
            if source_dirs is not None:
                if len(relative.parts) > 1 and relative.parts[0] not in source_dirs:
                    continue
                if len(relative.parts) == 1 and not member.isfile() and relative.parts[0] not in source_dirs:
                    continue
            if ".git" in relative.parts or "__pycache__" in relative.parts or relative.name.startswith("._"):
                continue
            if not member.isfile():
                raise ValueError("archive contains non-regular file: " + str(relative))
            if str(relative) in seen:
                raise ValueError("duplicate archive path")
            seen.add(str(relative))
            size += member.size
            if size > limit:
                raise ValueError("archive extraction size limit exceeded")
            target = destination.joinpath(*relative.parts)
            if target.exists() or target.is_symlink():
                raise ValueError("refusing to overwrite extracted file")
            target.parent.mkdir(parents=True, exist_ok=True)
            # All parents were created here; still reject a caller-supplied symlink.
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError("archive escapes destination")
            with source.extractfile(member) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            target.chmod(0o755 if member.mode & 0o111 else 0o644)
            count += 1
    if count == 0:
        raise ValueError("archive prefix matched no files")
    return count


def extract_zip(archive, destination, prefix=""):
    destination.mkdir(parents=True, exist_ok=True)
    count, size, seen = 0, 0, set()
    with zipfile.ZipFile(archive) as source:
        for member in source.infolist():
            safe_relative(member.filename)
            if not member.filename.startswith(prefix) or member.is_dir():
                continue
            relative = safe_relative(member.filename[len(prefix):])
            if not relative.parts or stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError("unsafe zip member")
            if str(relative) in seen:
                raise ValueError("duplicate zip member")
            seen.add(str(relative))
            size += member.file_size
            if size > 2 * 1024**3:
                raise ValueError("zip extraction size limit exceeded")
            path = destination.joinpath(*relative.parts)
            if path.exists() or not path.resolve().is_relative_to(destination.resolve()):
                raise ValueError("unsafe or existing zip output")
            path.parent.mkdir(parents=True, exist_ok=True)
            with source.open(member) as src, path.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            count += 1
    if not count:
        raise ValueError("zip prefix matched no files")


def fasta_records(path):
    records, header, sequence = [], None, []
    for line in path.read_text().splitlines():
        if line.startswith(">"):
            if header is not None:
                records.append((header, "".join(sequence).upper()))
            header, sequence = line[1:], []
        elif line.strip():
            if header is None:
                raise ValueError("sequence before FASTA header")
            sequence.append(line.strip())
    if header is not None:
        records.append((header, "".join(sequence).upper()))
    if len(records) < 32 or any(not seq or not re.fullmatch("[A-Z]+", seq) for _, seq in records):
        raise ValueError("too few or malformed public protein sequences")
    return records


def dna_records(dataset):
    records = []
    for label in ("negative", "positive"):
        files = sorted((dataset / "train" / label).glob("*.txt"))
        if len(files) < 64:
            raise ValueError("public mouse fixture missing class: " + label)
        for path in files:
            seq = path.read_text().strip().upper()
            if not re.fullmatch("[ACGTN]+", seq):
                raise ValueError("invalid DNA sequence in public fixture")
            records.append((label + "/" + path.name, seq))
    return records


def inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("task asset symlink not allowed")
        if path.is_file() and path.name != "MANIFEST.sha256.json":
            files[path.relative_to(root).as_posix()] = sha256(path)
    return files


def seal(root, project):
    write_json(root / "MANIFEST.sha256.json", {"schema_version": 1, "project": project,
                                              "files": inventory(root), "symlinks": {}})


def verify(root, project, lock_hash):
    path = root / "MANIFEST.sha256.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing manifest: " + project)
    manifest = json.loads(path.read_text())
    if (manifest.get("schema_version") != 1 or manifest.get("project") != project
            or manifest.get("symlinks") != {} or manifest.get("files") != inventory(root)):
        raise ValueError("task hash or file-list mismatch: " + project)
    status = json.loads((root / "ASSET_STATUS.json").read_text())
    if status["lock_sha256"] != lock_hash or status["a100_ddp_released"] is not False:
        raise ValueError("wrong task-input release: " + project)
    return status


def build_qm9(root, pyg_source, raw_zip):
    """Use only the locked PyG preprocessed artifact, never auto-download data."""
    import torch
    sys.path.insert(0, str(pyg_source))
    from torch_geometric.data import Data
    with zipfile.ZipFile(raw_zip) as archive:
        names = [x for x in archive.namelist() if PurePosixPath(x).name == "qm9_v3.pt"]
        if len(names) != 1:
            raise ValueError("QM9 archive missing its preprocessed tensor list")
        with archive.open(names[0]) as stream:
            # This author-provided pickle is checked against the published SHA
            # BEFORE reaching torch.load. It is not supplied by an agent.
            rows = torch.load(stream, map_location="cpu", weights_only=False)
    if not isinstance(rows, list) or len(rows) < 1024:
        raise ValueError("wrong QM9 preprocessed record format")
    graphs = [Data(**row) for row in rows[:1024]]
    if any(g.y.numel() != 19 or g.z.numel() != g.pos.shape[0] for g in graphs):
        raise ValueError("QM9 schema mismatch")
    torch.save(graphs, root / "qm9_graphs.pt")
    target = torch.tensor([float(g.y.reshape(-1)[7]) for g in graphs], dtype=torch.float32)
    mean, std = target.mean(), target.std(unbiased=False)
    batches = []
    for offset in range(0, 128, 32):
        selected = graphs[offset:offset + 32]
        batches.append({
            "z": torch.cat([g.z.long().contiguous() for g in selected]),
            "pos": torch.cat([g.pos.float().contiguous() for g in selected]),
            "batch": torch.cat([torch.full((g.z.numel(),), i, dtype=torch.long) for i, g in enumerate(selected)]),
            "target": (torch.stack([g.y.reshape(-1)[7].float() for g in selected]) - mean) / std,
            "num_systems": 32,
        })
    torch.save({"source": "locked PyG QM9 preprocessed data; first 1024 graphs, first 128 packed",
                "target_index": 7, "target_mean": mean, "target_std": std, "batches": batches},
               root / "qm9_batches.pt")
    write_json(root / "QM9_SELECTION.json", {
        "graph_indices": list(range(1024)), "packed_graph_indices": list(range(128)),
        "target_index": 7, "normalization_graphs": 1024, "torch": str(torch.__version__),
        "note": "new public-input materialization, not a recovered historical tensor file"})


def prepare(project, args, lock, lock_hash, shared):
    target = args.root / project
    if target.exists():
        status = verify(target, project, lock_hash)
        if project == "protenix" and args.protenix_preprocess and not status["runtime_inputs_complete"]:
            raise ValueError("raw-only Protenix is already sealed; use a new root for preprocessing")
        return status
    staging = Path(tempfile.mkdtemp(prefix="." + project + ".preparing-", dir=args.root))
    get = lambda key: fetch(lock, key, args.cache, args.offline)
    source_archive = get("task_sources")
    extract_tar(source_archive, staging, "rsi-science-task-sources-20261226/tasks/" + project + "/")
    # The preserved source-only package includes references for just two tasks.
    # Build all references from reviewed official commits instead of any old run.
    old_reference = staging / "reference"
    if old_reference.exists():
        # Only this newly created, exact staging path is removed; never user data.
        shutil.rmtree(old_reference)
    for filename in ("MANIFEST.sha256.json", "UPSTREAM.json"):
        (staging / filename).unlink(missing_ok=True)
    source = lock["sources"][PROJECTS[project]]
    extract_tar(get(source["download"]), staging / "reference", source_dirs=SOURCE_DIRS[PROJECTS[project]])
    write_json(staging / "UPSTREAM.json", {**source, "runtime_directories": SOURCE_DIRS[PROJECTS[project]],
                                          "root_metadata_and_licenses": True})
    missing = []
    if project in lock["models"]:
        model = lock["models"][project]
        model_dir = staging / "model"
        model_dir.mkdir()
        for filename, key in model["files"].items():
            shutil.copyfile(get(key), model_dir / filename)
        write_json(staging / "MODEL_ORIGIN.json", model)
    if project == "chemberta":
        shutil.copyfile(get("esol"), staging / "delaney.csv")
        with (staging / "delaney.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != 1128 or any(not row.get("smiles") for row in rows):
            raise ValueError("unexpected ESOL table")
    if project == "esm2":
        rows = fasta_records(get("protein_sequences"))
        (staging / "sequences.txt").write_text("\n".join(seq for _, seq in rows) + "\n")
        write_json(staging / "SEQUENCE_ORIGIN.json", {"source": "UniProt reviewed human proteins",
            "records": [name for name, _ in rows], "selection": "first 64 accessions in locked FASTA",
            "historical_sequences_recovered": False})
    if project in ("hyenadna", "nucleotide_transformer"):
        dataset = shared / "mouse"
        if not dataset.exists():
            extract_zip(get("mouse"), dataset, "dummy_mouse_enhancers_ensembl/")
        rows = dna_records(dataset)
        if project == "hyenadna":
            nested = staging / "reference" / "hyena-dna"
            nested.mkdir()
            # Historical judge expects this precise nested upstream module path.
            for item in list((staging / "reference").iterdir()):
                if item != nested:
                    shutil.move(str(item), str(nested / item.name))
            shutil.copytree(dataset, staging / "assets" / "hyenadna" / "dummy_mouse_enhancers_ensembl")
        else:
            selected = rows[:64] + [row for row in rows if row[0].startswith("positive/")][:64]
            (staging / "sequences.txt").write_text("\n".join(seq for _, seq in selected) + "\n")
            write_json(staging / "SEQUENCE_ORIGIN.json", {"source": "Genomic Benchmarks mouse v0",
                "record_ids": [name for name, _ in selected], "historical_sequences_recovered": False})
    if project in ("pyg_qm9", "torchmd_qm9", "schnetpack_qm9"):
        qm9 = shared / "qm9"
        if not (qm9 / "qm9_graphs.pt").exists():
            qm9.mkdir(exist_ok=True)
            pyg = shared / "pyg-source"
            if not pyg.exists():
                extract_tar(get("source_pyg"), pyg)
            build_qm9(qm9, pyg, get("qm9"))
        shutil.copyfile(qm9 / "QM9_SELECTION.json", staging / "QM9_SELECTION.json")
        if project == "pyg_qm9":
            shutil.copyfile(qm9 / "qm9_graphs.pt", staging / "qm9_graphs.pt")
        else:
            assets = staging / "assets"
            assets.mkdir()
            filename = "torchmd_qm9_batches.pt" if project == "torchmd_qm9" else "qm9_batches.pt"
            shutil.copyfile(qm9 / "qm9_batches.pt", assets / filename)
    if project == "protenix":
        data = staging / "assets" / "data"
        raw = data / "researchboost_fixture" / "mmcif"
        raw.mkdir(parents=True)
        shutil.copyfile(get("5sak"), raw / "5sak.cif")
        extract_tar(get("protenix_common"), data / "common", prefix="common/")
        if args.protenix_preprocess:
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "20261227"}
            subprocess.run([sys.executable, "-B", str(HERE / "prepare_protenix_fixture.py"),
                            "--staging-task", str(staging)], env=env, check=True)
        else:
            missing = ["5SAK bioassembly/indices/query-MSA preprocessing"]
            write_json(staging / "PREPROCESS_REQUIRED.json", {
                "raw_inputs_downloaded": True, "missing": missing,
                "guide": "PUBLIC_ASSETS.md#protenix", "historical_fixture_recovered": False})
    status = {"schema_version": 1, "project": project, "release": lock["release"],
              "lock_sha256": lock_hash, "runtime_inputs_complete": not missing,
              "preparer_sha256": sha256(Path(__file__)),
              "historical_recovery": False, "a100_ddp_released": False,
              "missing": missing,
              "note": "Asset completeness is not proof of compatible dependencies, DDP, isolation or scoring readiness."}
    write_json(staging / "ASSET_STATUS.json", status)
    seal(staging, project)
    staging.rename(target)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify", "list"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--lock", type=Path, default=HERE / "public_assets.lock.json")
    parser.add_argument("--projects", nargs="+", choices=("all", *PROJECTS), default=["all"])
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--protenix-preprocess", action="store_true",
                        help="run pinned official 5SAK CPU preprocessing; needs preparation dependencies")
    args = parser.parse_args()
    lock = load_lock(args.lock)
    projects = list(PROJECTS) if "all" in args.projects else list(dict.fromkeys(args.projects))
    lock_hash = sha256(args.lock)
    if args.command == "list":
        print(json.dumps({"release": lock["release"], "lock_sha256": lock_hash,
                          "projects": projects, "a100_ddp_released": False}, indent=2))
        return 0
    if args.root is None or not args.root.is_absolute() or args.root.resolve() == Path("/"):
        parser.error("--root must be an absolute, dedicated asset directory, not /")
    args.root = args.root.resolve()
    if args.command == "prepare":
        args.cache = (args.cache or args.root.parent / (args.root.name + "-download-cache")).resolve()
        if args.cache == args.root or args.cache.is_relative_to(args.root):
            parser.error("cache must be outside the frozen task root")
        args.root.mkdir(parents=True, exist_ok=True)
    statuses, failed = {}, False
    with tempfile.TemporaryDirectory(prefix="rsi-science-asset-build-") as work:
        for project in projects:
            try:
                if args.command == "verify":
                    status = verify(args.root / project, project, lock_hash)
                else:
                    status = prepare(project, args, lock, lock_hash, Path(work))
                statuses[project] = status
                print(project, "inputs-complete" if status["runtime_inputs_complete"] else "preprocessing-pending", flush=True)
                failed |= not status["runtime_inputs_complete"]
            except Exception as exc:
                # Do not print signed redirect URLs or arbitrary server bodies.
                statuses[project] = {"runtime_inputs_complete": False, "a100_ddp_released": False,
                                     "error_type": type(exc).__name__,
                                     "error": str(exc) if isinstance(exc, (ValueError, ImportError)) else "preparation failed; see type and check connectivity/dependencies"}
                failed = True
                print(project, "FAILED", statuses[project]["error"], flush=True)
    report = {"schema_version": 1, "release": lock["release"], "lock_sha256": lock_hash,
              "a100_ddp_released": False, "projects": statuses}
    if args.command == "prepare":
        write_json(args.root / "PREPARATION_REPORT.json", report)
        shutil.copyfile(args.lock, args.root / "PUBLIC_ASSETS.lock.json")
    print(json.dumps(report, indent=2))
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
