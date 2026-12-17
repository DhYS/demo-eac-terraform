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



class DevApplyCiTests(unittest.TestCase):
    """feature/fix branch pushes and PRs into main plan every root, then apply dev only."""

    wf = ROOT / ".github" / "workflows" / "terraform.yml"

    def jobs(self):
        import yaml
        return yaml.safe_load(read(self.wf))

    def test_workflow_runs_on_feature_and_fix_branch_pushes(self):
        wf = self.jobs()
        on = wf.get("on", wf.get(True))
        branches = on["push"]["branches"]
        for b in ["main", "feature/**", "fix/**"]:
            self.assertIn(b, branches, f"push trigger lacks {b}")
        self.assertIn("pull_request", on)

    def test_plan_runs_for_every_root_on_branch_pushes_and_prs(self):
        plan = self.jobs()["jobs"]["plan"]
        cond = str(plan.get("if", ""))
        self.assertIn("pull_request", cond)
        self.assertIn("refs/heads/feature/", cond)
        self.assertIn("refs/heads/fix/", cond)
        self.assertEqual(sorted(plan["strategy"]["matrix"]["dir"]), sorted(str(r.relative_to(ROOT)) for r in region_roots()))

    def test_dev_apply_only_on_dev_roots_after_successful_plan(self):
        jobs = self.jobs()["jobs"]
        self.assertIn("apply_dev", jobs, "apply_dev job missing")
        job = jobs["apply_dev"]
        needs = job["needs"] if isinstance(job["needs"], list) else [job["needs"]]
        self.assertIn("plan", needs, "dev apply does not depend on the plan job")
        cond = str(job.get("if", ""))
        self.assertNotIn("always()", cond, "dev apply must not run when plan failed")
        self.assertIn("pull_request", cond)
        self.assertIn("refs/heads/feature/", cond)
        self.assertIn("refs/heads/fix/", cond)
        self.assertNotIn("environment", job, "dev apply on branches must not wait for environment approval")
        dirs = sorted(job["strategy"]["matrix"]["dir"])
        self.assertEqual(dirs, ["envs/dev/us-east-1", "envs/dev/us-west-2"])
        steps = job["steps"]
        text = "\n".join(str(s) for s in steps)
        self.assertIn("terraform apply", text)
        self.assertIn("steps.creds.outputs.present == 'true'", text, "dev apply is not skipped without AWS credentials")
        self.assertIn("GITHUB_STEP_SUMMARY", text, "dev apply does not write a step summary")

    def test_prod_applies_only_on_push_to_main_with_approval(self):
        jobs = self.jobs()["jobs"]
        prod = [j for name, j in jobs.items() if name in ("apply", "apply_prod")]
        self.assertTrue(prod, "main apply job missing")
        job = prod[0]
        self.assertEqual(str(job.get("if", "")).strip(), "github.event_name == 'push' && github.ref == 'refs/heads/main'")
        self.assertIn("environment", job)
        dirs = sorted(m["dir"] for m in job["strategy"]["matrix"]["include"])
        self.assertEqual(dirs, ["envs/prod/us-east-1", "envs/prod/us-west-2"], "main apply must cover prod roots only")

    def test_readme_describes_dev_apply_on_branches(self):
        text = read(ROOT / "README.md").lower()
        for phrase in ["feature/**", "fix/**", "apply_dev", "step summary"]:
            self.assertIn(phrase, text, f"README lacks '{phrase}'")

if __name__ == "__main__":
    unittest.main()


ECS_MODULE = ROOT / "modules" / "ecs_fargate"
# Public registry modules (and the random provider) used by modules/ecs_fargate.
# Versions are pinned exactly; the weekly farm-break module-version scan reports
# newer releases (README, "Pinned module and provider versions").
REGISTRY_MODULES = [
    "terraform-aws-modules/ecs/aws",
    "terraform-aws-modules/alb/aws",
    "terraform-aws-modules/security-group/aws",
    "terraform-aws-modules/vpc/aws",
    "terraform-aws-modules/route53/aws",
]


def module_calls(text):
    """Return {source: version} for every module block that has a version argument."""
    found = {}
    for block in re.finditer(r'module\s+"[^"]+"\s*\{(.*?)\n\}', text, re.S):
        body = block.group(1)
        src = re.search(r'source\s*=\s*"([^"]+)"', body)
        ver = re.search(r'version\s*=\s*"([^"]+)"', body)
        if src and ver:
            found.setdefault(src.group(1), set()).add(ver.group(1))
    return found


class EcsFargateTests(unittest.TestCase):
    def ecs_text(self):
        return "\n".join(read(p) for p in ECS_MODULE.glob("*.tf"))

    def test_ecs_fargate_module_follows_standard_structure(self):
        for f in STANDARD_MODULE_FILES:
            self.assertTrue((ECS_MODULE / f).is_file(), f"modules/ecs_fargate/{f} missing")
        self.assertTrue(list((ECS_MODULE / "tests").glob("*.tftest.hcl")), "modules/ecs_fargate has no *.tftest.hcl")

    def test_every_region_root_calls_ecs_fargate(self):
        for r in region_roots():
            text = "\n".join(read(p) for p in r.glob("*.tf"))
            self.assertIn("modules/ecs_fargate", text, f"{r.relative_to(ROOT)} does not use modules/ecs_fargate")
            self.assertIn("module.networking.private_subnet_ids", text, f"{r.relative_to(ROOT)} does not pass private subnets to ECS")

    def test_ecs_fargate_uses_public_registry_modules_and_random(self):
        text = self.ecs_text()
        calls = module_calls(text)
        for src in REGISTRY_MODULES:
            self.assertTrue(any(s == src or s.startswith(src + "//") for s in calls), f"modules/ecs_fargate does not call {src}")
        self.assertRegex(text, r'resource\s+"random_(id|pet|string)"', "modules/ecs_fargate does not use the random provider")
        self.assertRegex(text, r'random\s*=\s*\{[^}]*source\s*=\s*"hashicorp/random"', "random provider not declared")

    def test_alb_and_nlb_are_both_created(self):
        text = self.ecs_text()
        self.assertRegex(text, r'load_balancer_type\s*=\s*"network"', "no NLB (load_balancer_type = network)")
        alb_calls = len(re.findall(r'source\s*=\s*"terraform-aws-modules/alb/aws"', text))
        self.assertGreaterEqual(alb_calls, 2, "expected one ALB and one NLB call of terraform-aws-modules/alb/aws")

    def test_registry_modules_and_random_are_exactly_pinned(self):
        calls = module_calls(self.ecs_text())
        for src, versions in calls.items():
            for v in versions:
                self.assertRegex(v, r"^\d+\.\d+\.\d+$", f"{src} version {v!r} is not an exact pin")
        text = self.ecs_text()
        m = re.search(r'random\s*=\s*\{[^}]*version\s*=\s*"([^"]+)"', text, re.S)
        self.assertIsNotNone(m, "random provider version missing")
        self.assertRegex(m.group(1), r"^\d+\.\d+\.\d+$", "random provider is not exactly pinned")

    def test_workflow_checks_ecs_fargate_module(self):
        self.assertIn("modules/ecs_fargate", read(CiTests.wf))

    def test_readme_documents_pinned_versions(self):
        text = read(ROOT / "README.md").lower()
        for phrase in ["ecs fargate", "modules/ecs_fargate", "farm-break", "pinned module and provider versions"]:
            self.assertIn(phrase, text, f"README lacks '{phrase}'")



# Upgrade targets applied by the 2026-12-17 farm-break run: the latest stable
# releases reported by gork_dev_infra tools/check_tf_versions.py on 2026-12-17.
UPGRADE_TARGETS = {
    "terraform-aws-modules/ecs/aws": "7.9.0",
    "terraform-aws-modules/alb/aws": "10.5.1",
    "terraform-aws-modules/security-group/aws": "6.0.0",
    "terraform-aws-modules/vpc/aws": "6.9.0",
    "terraform-aws-modules/route53/aws": "6.5.1",
    "hashicorp/random": "3.9.1",
}


def vtuple(v):
    return tuple(int(x) for x in v.split("."))


def base_source(src):
    return src.split("//", 1)[0]


class VersionUpgradeTests(unittest.TestCase):
    def ecs_text(self):
        return "\n".join(read(p) for p in ECS_MODULE.glob("*.tf"))

    def pinned(self):
        """{base source: set of pinned versions} for registry modules and the random provider."""
        found = {}
        for src, versions in module_calls(self.ecs_text()).items():
            found.setdefault(base_source(src), set()).update(versions)
        m = re.search(r'random\s*=\s*\{[^}]*version\s*=\s*"([^"]+)"', self.ecs_text(), re.S)
        if m:
            found.setdefault("hashicorp/random", set()).add(m.group(1))
        return found

    def test_registry_pins_meet_upgrade_targets(self):
        pinned = self.pinned()
        for src, target in UPGRADE_TARGETS.items():
            self.assertIn(src, pinned, f"{src} is not pinned in modules/ecs_fargate")
            for v in pinned[src]:
                self.assertGreaterEqual(vtuple(v), vtuple(target), f"{src} pinned at {v}, expected >= {target}")

    def test_lock_files_record_random_upgrade(self):
        for lock in [ECS_MODULE / ".terraform.lock.hcl"] + [r / ".terraform.lock.hcl" for r in region_roots()]:
            text = read(lock)
            m = re.search(r'provider "registry.terraform.io/hashicorp/random" \{\s*version\s*=\s*"([^"]+)"', text)
            self.assertIsNotNone(m, f"{lock.relative_to(ROOT)} does not lock hashicorp/random")
            self.assertGreaterEqual(vtuple(m.group(1)), vtuple(UPGRADE_TARGETS["hashicorp/random"]), f"{lock.relative_to(ROOT)} locks random {m.group(1)}")

    def test_readme_version_tables_match_pins(self):
        pinned = self.pinned()
        for doc in [ROOT / "README.md", ECS_MODULE / "README.md"]:
            text = read(doc)
            for src, versions in pinned.items():
                (v,) = versions
                self.assertRegex(text, r"\|\s*`" + re.escape(src) + r"`\s*\|\s*" + re.escape(v) + r"\s*\|",
                                 f"{doc.relative_to(ROOT)} does not list {src} pinned at {v}")
