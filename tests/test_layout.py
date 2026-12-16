#!/usr/bin/env python3
"""Repository structure tests for the EAC multi-region layout (stdlib unittest).

Run: python3 -m unittest discover -s tests -v
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENVS = ROOT / "envs"
MODULES = ["networking", "iam"]
STANDARD_MODULE_FILES = ["main.tf", "variables.tf", "outputs.tf", "versions.tf", "README.md"]


def region_roots():
    return sorted(p.parent for p in ENVS.glob("*/*/main.tf"))


def read(p):
    return p.read_text(encoding="utf-8")


class LayoutTests(unittest.TestCase):
    def test_at_least_two_regions_for_one_env(self):
        roots = region_roots()
        self.assertTrue(roots, "no envs/<env>/<region> root modules found")
        by_env = {}
        for r in roots:
            by_env.setdefault(r.parent.name, []).append(r.name)
        self.assertTrue(
            any({"us-east-1", "us-west-2"} <= set(v) for v in by_env.values()),
            f"expected one env with us-east-1 and us-west-2, got {by_env}",
        )

    def test_modules_follow_standard_structure(self):
        for m in MODULES:
            for f in STANDARD_MODULE_FILES:
                self.assertTrue((ROOT / "modules" / m / f).is_file(), f"modules/{m}/{f} missing")

    def test_modules_and_roots_have_tests(self):
        for m in MODULES:
            self.assertTrue(list((ROOT / "modules" / m / "tests").glob("*.tftest.hcl")), f"modules/{m} has no *.tftest.hcl")
        for r in region_roots():
            self.assertTrue(list((r / "tests").glob("*.tftest.hcl")), f"{r.relative_to(ROOT)} has no *.tftest.hcl")

    def test_versions_are_pinned(self):
        dirs = [ROOT / "modules" / m for m in MODULES] + region_roots()
        for d in dirs:
            text = "\n".join(read(p) for p in d.glob("*.tf"))
            self.assertRegex(text, r'required_version\s*=\s*"', f"{d.relative_to(ROOT)}: required_version not pinned")
            self.assertRegex(text, r'version\s*=\s*"~>', f"{d.relative_to(ROOT)}: provider version not pinned")


class StateIsolationTests(unittest.TestCase):
    def test_each_region_has_its_own_s3_backend_key_and_lock(self):
        keys = {}
        for r in region_roots():
            backend = r / "backend.tf"
            self.assertTrue(backend.is_file(), f"{backend.relative_to(ROOT)} missing")
            text = read(backend)
            self.assertRegex(text, r'backend\s+"s3"')
            self.assertRegex(text, r"dynamodb_table\s*=")
            self.assertRegex(text, r"encrypt\s*=\s*true")
            m = re.search(r'key\s*=\s*"([^"]+)"', text)
            self.assertIsNotNone(m, f"{backend.relative_to(ROOT)}: no state key")
            key = m.group(1)
            env, region = r.parent.name, r.name
            self.assertIn(env, key)
            self.assertIn(region, key)
            self.assertNotIn(key, keys, f"state key {key} reused by {keys.get(key)}")
            keys[key] = str(r.relative_to(ROOT))
        self.assertEqual(len(keys), len(region_roots()))

    def test_each_region_root_calls_shared_modules(self):
        for r in region_roots():
            text = "\n".join(read(p) for p in r.glob("*.tf"))
            for m in MODULES:
                self.assertIn(f"modules/{m}", text, f"{r.relative_to(ROOT)} does not use modules/{m}")

    def test_no_cli_workspaces_used_for_isolation(self):
        for p in ROOT.rglob("*.tf"):
            if ".terraform" in p.parts:
                continue
            self.assertNotIn("terraform.workspace", read(p), f"{p.relative_to(ROOT)} uses terraform.workspace")


class CiTests(unittest.TestCase):
    wf = ROOT / ".github" / "workflows" / "terraform.yml"

    def test_workflow_has_region_matrix_and_gates(self):
        self.assertTrue(self.wf.is_file(), "workflow missing")
        text = read(self.wf)
        for r in region_roots():
            self.assertIn(str(r.relative_to(ROOT)), text)
        for cmd in ["fmt -check", "init -backend=false", "validate", "terraform test", "plan", "apply"]:
            self.assertIn(cmd, text, f"workflow lacks {cmd}")
        self.assertRegex(text, r"environment:\s*", "apply is not gated by a GitHub environment")
        self.assertIn("refs/heads/main", text)

    def test_local_check_script_exists(self):
        self.assertTrue((ROOT / "Makefile").is_file())
        self.assertTrue((ROOT / "scripts" / "check.sh").is_file())

    def test_readme_explains_layout(self):
        text = read(ROOT / "README.md").lower()
        for phrase in ["environment-as-code", "workspaces", "state", "add a region", "modules/"]:
            self.assertIn(phrase, text, f"README lacks '{phrase}'")


if __name__ == "__main__":
    unittest.main()
