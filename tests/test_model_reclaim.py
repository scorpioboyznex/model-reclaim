#!/usr/bin/env python3
"""Synthetic-fixture tests: 4 store layouts, cross-tool duplicate,
orphan blobs, HF symlinks, sole-copy safety, apply-to-trash."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import model_reclaim as mr

MB = 1024 * 1024


class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.roots = {k: [v] for k, v in mr.make_demo(self.base).items()}
        self.result = mr.run_scan(self.roots, min_size=0, fast=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_four_stores_found(self):
        tools = {f.tool for f in self.result.files}
        self.assertEqual(tools, {"ollama", "lmstudio", "huggingface", "comfyui"})

    def test_cross_tool_duplicate_group(self):
        big = max(self.result.groups, key=lambda g: g.size_each)
        self.assertEqual(big.size_each, 6 * MB)
        self.assertEqual(len(big.files), 3)
        self.assertEqual({f.tool for f in big.files},
                         {"ollama", "lmstudio", "huggingface"})
        self.assertEqual(big.reclaimable, 12 * MB)

    def test_orphans_flagged(self):
        orphans = [f for f in self.result.files if f.orphan]
        self.assertEqual(len(orphans), 2)
        self.assertEqual({f.tool for f in orphans}, {"ollama", "huggingface"})

    def test_hf_symlink_counted_once(self):
        hf = [f for f in self.result.files if f.tool == "huggingface"]
        self.assertEqual(len({f.real_path for f in hf}), 2)  # 2 blobs, not 3

    def test_reclaimable_total(self):
        # 2 redundant copies of 6 MB + both 3 MB orphan copies = 18 MB.
        self.assertEqual(self.result.reclaimable_bytes, 18 * MB)
        self.assertEqual(self.result.total_bytes, 28 * MB)

    def test_sole_copy_never_redundant(self):
        redundant_paths = {f.real_path for f in self.result.redundant}
        comfy = [f for f in self.result.files if f.tool == "comfyui"]
        self.assertTrue(comfy)
        for f in comfy:
            self.assertNotIn(f.real_path, redundant_paths)
        # Exactly one copy of the 6 MB model survives the plan.
        survivors = [f for f in self.result.files
                      if f.size == 6 * MB and f.real_path not in redundant_paths]
        self.assertEqual(len(survivors), 1)
        self.assertFalse(survivors[0].orphan)

    def test_human_model_names(self):
        names = {f.model for f in self.result.files}
        self.assertTrue(any("llama3.1:8b" in n for n in names))
        self.assertTrue(any("bartowski/Meta-Llama-3.1-8B-GGUF" == n for n in names))

    def test_apply_moves_to_trash_with_manifest(self):
        old = time.time() - 3600
        for f in self.result.redundant:
            os.utime(f.real_path, (old, old))
        trash = self.base / "trash"
        outcome = mr.apply_plan(self.result, trash, assume_yes=True)
        self.assertEqual(len(outcome["moved"]), 4)
        manifest = json.loads(
            (Path(outcome["trash"]) / "recovery-manifest.json").read_text())
        self.assertEqual(len(manifest["entries"]), 4)
        for entry in manifest["entries"]:
            self.assertFalse(Path(entry["original_path"]).exists())
            self.assertTrue(Path(entry["trash_path"]).exists())
            self.assertTrue(entry["sha256"])
        # The surviving copy and the sole ComfyUI model are untouched.
        rescan = mr.run_scan(self.roots, min_size=0, fast=False)
        self.assertEqual(rescan.reclaimable_bytes, 0)

    def test_json_and_dashboard(self):
        data = mr.result_to_dict(self.result)
        self.assertEqual(data["reclaimable_bytes"], 18 * MB)
        out = self.base / "dashboard.html"
        mr.write_dashboard(self.result, out)
        page = out.read_text(encoding="utf-8")
        self.assertIn("You can reclaim", page)
        self.assertIn("Pause motion", page)
        self.assertIn("prefers-reduced-motion", page)

    def test_fast_mode_labels_estimate(self):
        result = mr.run_scan(self.roots, min_size=0, fast=True)
        self.assertTrue(result.groups)
        self.assertTrue(all(g.estimated for g in result.groups))


if __name__ == "__main__":
    unittest.main(verbosity=2)
