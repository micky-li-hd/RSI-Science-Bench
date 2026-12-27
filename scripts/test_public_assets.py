"""Offline safety/consistency tests; no GPU, LLM or public network needed."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import prepare_public_assets as assets


class PublicAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def tar(self, entries):
        path = self.root / "source.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name, payload, kind in entries:
                info = tarfile.TarInfo(name)
                info.type = kind
                if kind == tarfile.REGTYPE:
                    info.size = len(payload)
                    archive.addfile(info, io.BytesIO(payload))
                else:
                    info.linkname = "../../outside"
                    archive.addfile(info)
        return path

    def test_source_extraction_removes_only_top_level(self):
        archive = self.tar([("repo/src/a.py", b"value=1\n", tarfile.REGTYPE)])
        assets.extract_tar(archive, self.root / "dest")
        self.assertEqual((self.root / "dest/src/a.py").read_bytes(), b"value=1\n")

    def test_tar_rejects_parent_traversal(self):
        archive = self.tar([("repo/../../outside", b"bad", tarfile.REGTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest")

    def test_tar_rejects_symlink(self):
        archive = self.tar([("repo/a", b"", tarfile.SYMTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest")

    def test_only_unused_docs_links_can_be_omitted(self):
        archive = self.tar([("repo/docs/link", b"", tarfile.SYMTYPE),
                            ("repo/src/a.py", b"a", tarfile.REGTYPE),
                            ("repo/LICENSE", b"license", tarfile.REGTYPE)])
        assets.extract_tar(archive, self.root / "dest", source_dirs=("src",))
        self.assertFalse((self.root / "dest/docs").exists())
        self.assertTrue((self.root / "dest/LICENSE").is_file())

    def test_selected_runtime_links_still_rejected(self):
        archive = self.tar([("repo/src/link", b"", tarfile.SYMTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest", source_dirs=("src",))

    def test_unused_top_level_directory_link_is_omitted(self):
        archive = self.tar([("repo/scripts", b"", tarfile.SYMTYPE),
                            ("repo/torchmdnet/model.py", b"a", tarfile.REGTYPE)])
        assets.extract_tar(archive, self.root / "dest", source_dirs=("torchmdnet",))
        self.assertFalse((self.root / "dest/scripts").exists())
        self.assertTrue((self.root / "dest/torchmdnet/model.py").is_file())

    def test_tar_rejects_hardlink(self):
        archive = self.tar([("repo/a", b"", tarfile.LNKTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest")

    def test_tar_rejects_device(self):
        archive = self.tar([("repo/a", b"", tarfile.CHRTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest")

    def test_tar_rejects_duplicates(self):
        archive = self.tar([("repo/a", b"a", tarfile.REGTYPE), ("repo/a", b"b", tarfile.REGTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest")

    def test_tar_size_gate(self):
        archive = self.tar([("repo/a", b"123", tarfile.REGTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, self.root / "dest", limit=2)

    def test_tar_omits_git_history(self):
        archive = self.tar([("repo/.git/config", b"secret", tarfile.REGTYPE),
                            ("repo/a.py", b"a", tarfile.REGTYPE)])
        assets.extract_tar(archive, self.root / "dest")
        self.assertFalse((self.root / "dest/.git").exists())

    def test_tar_cannot_overwrite_user_file(self):
        target = self.root / "dest"
        target.mkdir()
        (target / "a").write_text("keep")
        archive = self.tar([("repo/a", b"bad", tarfile.REGTYPE)])
        with self.assertRaises(ValueError):
            assets.extract_tar(archive, target)
        self.assertEqual((target / "a").read_text(), "keep")

    def test_zip_traversal(self):
        path = self.root / "a.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("../../outside", "bad")
        with self.assertRaises(ValueError):
            assets.extract_zip(path, self.root / "dest")

    def test_cache_verification_and_offline(self):
        payload = b"public bytes"
        cache = self.root / "cache"
        cache.mkdir()
        (cache / "a").write_bytes(payload)
        lock = {"downloads": {"a": {"url": "https://example.org/a", "bytes": len(payload),
                                   "sha256": hashlib.sha256(payload).hexdigest()}}}
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
            self.assertEqual(assets.fetch(lock, "a", cache, offline=True).read_bytes(), payload)
        (cache / "a").write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            assets.fetch(lock, "a", cache)
        self.assertEqual((cache / "a").read_bytes(), b"corrupt")

    def test_offline_missing_does_not_connect(self):
        lock = {"downloads": {"a": {"url": "https://example.org/a", "bytes": 1,
                                   "sha256": "0" * 64}}}
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
            with self.assertRaises(ValueError):
                assets.fetch(lock, "a", self.root / "cache", offline=True)

    def test_embedded_snapshot_is_checked_without_network(self):
        payload = b"fixed public snapshot"
        path = self.root / "snapshot"
        path.write_bytes(payload)
        lock = {"downloads": {"snapshot": {"url": "https://example.org/data", "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest()}}}
        with patch.dict(assets.EMBEDDED_INPUTS, {"snapshot": path}):
            with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
                self.assertEqual(assets.fetch(lock, "snapshot", self.root / "cache", True), path)
            path.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                assets.fetch(lock, "snapshot", self.root / "cache", True)

    def test_bad_download_is_not_promoted(self):
        lock = {"downloads": {"a": {"url": "https://example.org/a", "bytes": 3,
                                   "sha256": hashlib.sha256(b"yes").hexdigest()}}}
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                assets.fetch(lock, "a", self.root / "cache")
        self.assertFalse((self.root / "cache/a").exists())

    def test_lock_rejects_unchecksummed_source(self):
        path = self.root / "lock.json"
        assets.write_json(path, {"schema_version": 1, "historical_recovery": False,
            "downloads": {"a": {"url": "https://example.org/a", "bytes": 3, "sha256": ""}}})
        with self.assertRaises(ValueError):
            assets.load_lock(path)

    def test_fasta_record_order_is_preserved(self):
        path = self.root / "a.fasta"
        path.write_text("".join(f">record_{i}\nACDE\nFGHI\n" for i in range(64)))
        result = assets.fasta_records(path)
        self.assertEqual(len(result), 64)
        self.assertEqual(result[2], ("record_2", "ACDEFGHI"))

    def test_too_few_sequences_rejected(self):
        path = self.root / "a.fasta"
        path.write_text(">one\nACDE\n")
        with self.assertRaises(ValueError):
            assets.fasta_records(path)

    def test_task_manifest_detects_modified_or_extra_files(self):
        root = self.root / "proteinmpnn"
        root.mkdir()
        (root / "input").write_text("fixed")
        assets.write_json(root / "ASSET_STATUS.json", {"lock_sha256": "abc",
                          "a100_ddp_released": False, "runtime_inputs_complete": True})
        assets.seal(root, "proteinmpnn")
        self.assertTrue(assets.verify(root, "proteinmpnn", "abc")["runtime_inputs_complete"])
        (root / "REPORT.md").write_text("previous solution")
        with self.assertRaises(ValueError):
            assets.verify(root, "proteinmpnn", "abc")

    def test_symlink_cannot_enter_manifest(self):
        root = self.root / "task"
        root.mkdir()
        (root / "bad").symlink_to(self.root / "outside")
        with self.assertRaises(ValueError):
            assets.inventory(root)

    def test_asset_state_never_claims_ddp_release(self):
        root = self.root / "task"
        root.mkdir()
        assets.write_json(root / "ASSET_STATUS.json", {"lock_sha256": "abc",
                                                       "a100_ddp_released": True})
        assets.seal(root, "task")
        with self.assertRaises(ValueError):
            assets.verify(root, "task", "abc")


if __name__ == "__main__":
    unittest.main()
