#!/usr/bin/env python3
"""Maintainer-only: resolve reviewed public sources into a checksummed release lock.

Normal users run prepare_public_assets.py, not this script. Regenerating this
lock creates a different task-input release and requires baseline calibration.
No model code is imported and no authentication token is read or required.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.parse
import urllib.request

REPOS = {
    "proteinmpnn": ("dauparas/ProteinMPNN", "8907e6671bfbfc92303b5f79c4b5e6ce47cdef57"),
    "transformers": ("huggingface/transformers", "8cb5963cc22174954e7dca2c0a3320b7dc2f4edc"),
    "pyg": ("pyg-team/pytorch_geometric", "d1f2f8642387b6e0563d6aee227c39130746c738"),
    "torchmd": ("torchmd/torchmd-net", "93de4eb9922fc7a1e9ac1ea6f33c842102937dcc"),
    "schnetpack": ("atomistic-machine-learning/schnetpack", "69d26f3842a012f1f1e461ad7f1984d353843c8d"),
    "fno": ("neuraloperator/neuraloperator", "a6648eeeb60fe0837f2d7d021517a945a159a0c8"),
    "hyenadna": ("HazyResearch/hyena-dna", "d553021b483b82980aa4b868b37ec2d4332e198a"),
    "protenix": ("bytedance/Protenix", "85767b811c40ed46e73a9b39519cf6bfca8701ba"),
}
MODELS = {
    "chemberta": ("DeepChem/ChemBERTa-77M-MLM", "ed8a5374f2024ec8da53760af91a33fb8f6a15ff"),
    "esm2": ("facebook/esm2_t12_35M_UR50D", "6fbf070e65b0b7291e7bbcd451118c216cff79d8"),
    "nucleotide_transformer": ("InstaDeepAI/nucleotide-transformer-v2-50m-multi-species", "81b29e5786726d891dbf929404ef20adca5b36f1"),
}
DATA = {
    "mouse": "https://zenodo.org/records/16605299/files/dummy_mouse_enhancers_ensembl_v0.zip?download=1",
    "qm9": "https://data.pyg.org/datasets/qm9_v3.zip",
    "esol": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/delaney-processed.csv",
    "protein_sequences": "https://rest.uniprot.org/uniprotkb/search?query=%28reviewed%3Atrue%29%20AND%20%28organism_id%3A9606%29&format=fasta&size=64&sort=accession%20asc",
    "5sak": "https://files.rcsb.org/download/5SAK.cif",
    "protenix_common": "https://protenix.tos-cn-beijing.volces.com/common.tar.gz",
    "task_sources": "https://raw.githubusercontent.com/micky-li-hd/RSI-Science-Bench/6ee49037f75d0518aac508a3cc9550703699363f/downloads/rsi-science-task-sources-20261226.tar.gz",
}


def read_url(url):
    request = urllib.request.Request(url, headers={"User-Agent": "RSI-Science-Bench-asset-lock/1"})
    return urllib.request.urlopen(request, timeout=120)


def freeze_file(key, url, cache):
    path = cache / key
    if not path.exists():
        print("download", key, flush=True)
        partial = path.with_suffix(".part")
        with read_url(url) as src, partial.open("wb") as dst:
            while block := src.read(1024 * 1024):
                dst.write(block)
        partial.replace(path)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"url": url, "sha256": digest, "bytes": path.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("refusing to replace an existing release lock")
    args.cache.mkdir(parents=True, exist_ok=True)
    jobs = dict(DATA)
    for name, (repo, commit) in REPOS.items():
        jobs["source_" + name] = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
    lock = {"schema_version": 1, "release": "public-assets-v2-20261227",
            "historical_recovery": False, "a100_ddp_released": False,
            "sources": {k: {"repository": r, "commit": c, "download": "source_" + k}
                        for k, (r, c) in REPOS.items()},
            "models": {}, "downloads": {}}
    for task, (repo, revision) in MODELS.items():
        with read_url(f"https://huggingface.co/api/models/{repo}/tree/{revision}?recursive=true") as stream:
            listing = json.load(stream)
        paths = {x["path"] for x in listing}
        weight = "model.safetensors" if "model.safetensors" in paths else "pytorch_model.bin"
        selected = [x for x in listing if x["type"] == "file" and "/" not in x["path"]
                    and (x["path"].endswith((".json", ".txt", ".py", ".md")) or x["path"] == weight)]
        model = {"repository": repo, "revision": revision, "files": {}}
        for item in selected:
            filename = item["path"]
            key = "model_" + task + "_" + filename
            url = f"https://huggingface.co/{repo}/resolve/{revision}/{urllib.parse.quote(filename)}"
            model["files"][filename] = key
            if "lfs" in item:
                lock["downloads"][key] = {"url": url, "sha256": item["lfs"]["oid"], "bytes": item["size"]}
            else:
                jobs[key] = url
        lock["models"][task] = model
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(freeze_file, k, u, args.cache): k for k, u in jobs.items()}
        for future in concurrent.futures.as_completed(futures):
            key = futures[future]
            lock["downloads"][key] = future.result()
            print("locked", key, flush=True)
    expected = "3b41ea44c75e58f049a337253479706071a409ecd8cebf352f1aec0ca193b31b"
    if lock["downloads"]["task_sources"]["sha256"] != expected:
        raise SystemExit("preserved task source package differs from reviewed release")
    args.output.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print("Lock written; independently review before publishing. This is not DDP task readiness.")


if __name__ == "__main__":
    main()
