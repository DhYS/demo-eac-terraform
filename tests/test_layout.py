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
    """Hardened CI (phase 1): plan and dev apply run only on pull requests into
    main; dev apply uses the saved plan behind a destroy guard; pushes to main
    re-apply dev and prod; AWS access uses GitHub OIDC roles."""

    wf = ROOT / ".github" / "workflows" / "terraform.yml"

    def jobs_doc(self):
        import yaml
        return yaml.safe_load(read(self.wf))

    def jobs(self):
        return self.jobs_doc()["jobs"]

    @staticmethod
    def step_text(job):
        return "\n".join(str(s) for s in job["steps"])

    @staticmethod
    def matrix_dirs(job):
        m = job["strategy"]["matrix"]
        if "dir" in m:
            return sorted(m["dir"])
        return sorted(x["dir"] for x in m["include"])

    # 1. pull-request-only plan and apply_dev
    def test_triggers_are_pull_requests_and_pushes_to_main_only(self):
        wf = self.jobs_doc()
        on = wf.get("on", wf.get(True))
        self.assertEqual(sorted(on), ["pull_request", "push"], "workflow must trigger on pull_request and push only")
        self.assertEqual(on["push"]["branches"], ["main"], "push trigger must be limited to main")
        self.assertEqual(on["pull_request"]["branches"], ["main"])
        types = on["pull_request"].get("types", [])
        self.assertIn("labeled", types, "adding the allow-dev-destroy label must re-run the workflow")
        text = read(self.wf)
        self.assertNotIn("feature/**", text)
        self.assertNotIn("refs/heads/feature/", text)
        self.assertNotIn("refs/heads/fix/", text)

    def test_plan_and_dev_apply_run_only_on_pull_requests(self):
        jobs = self.jobs()
        for name in ("plan", "apply_dev"):
            cond = str(jobs[name].get("if", ""))
            self.assertIn("github.event_name == 'pull_request'", cond, f"{name} must run on pull_request")
            self.assertNotIn("push", cond, f"{name} must not run on push")
            self.assertNotIn("feature", cond)
            self.assertNotIn("fix/", cond)
        self.assertEqual(self.matrix_dirs(jobs["plan"]), sorted(str(r.relative_to(ROOT)) for r in region_roots()))

    def test_dev_apply_only_on_dev_roots_after_successful_plan(self):
        job = self.jobs()["apply_dev"]
        needs = job["needs"] if isinstance(job["needs"], list) else [job["needs"]]
        self.assertIn("plan", needs, "dev apply does not depend on the plan job")
        self.assertIn("needs.plan.result == 'success'", str(job.get("if", "")), "dev apply must not run when plan failed")
        self.assertNotIn("always()", str(job.get("if", "")))
        self.assertNotIn("environment", job, "dev apply on pull requests must not wait for environment approval")
        self.assertEqual(self.matrix_dirs(job), ["envs/dev/us-east-1", "envs/dev/us-west-2"])
        text = self.step_text(job)
        self.assertIn("GITHUB_STEP_SUMMARY", text, "dev apply does not write a step summary")

    # 2. per-root concurrency
    def test_state_touching_jobs_serialize_per_root(self):
        jobs = self.jobs()
        for name in ("plan", "apply_dev", "apply"):
            conc = jobs[name].get("concurrency")
            self.assertIsInstance(conc, dict, f"{name} has no job-level concurrency")
            self.assertEqual(conc.get("group"), "terraform-${{ matrix.dir }}", f"{name} concurrency group is not per root")
            self.assertIs(conc.get("cancel-in-progress"), False, f"{name} must not cancel an in-progress run")

    # 3. saved tfplan and destroy guard
    def test_plan_saves_inspects_and_uploads_tfplan(self):
        text = self.step_text(self.jobs()["plan"])
        self.assertIn("terraform plan -lock-timeout=5m -out=tfplan", text)
        self.assertIn("terraform show -json tfplan", text, "plan does not inspect the saved plan")
        self.assertIn("actions/upload-artifact@v4", text, "plan does not upload tfplan")
        up = [s for s in self.jobs()["plan"]["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact")]
        self.assertEqual(len(up), 1)
        with_ = up[0]["with"]
        self.assertIn("matrix.dir", str(with_["name"]), "artifact name must be unique per matrix dir")
        self.assertEqual(with_.get("retention-days"), 1)
        self.assertIn("tfplan", str(with_["path"]))
        self.assertIn("GITHUB_STEP_SUMMARY", text, "plan does not summarise add/change/destroy counts")

    def test_dev_apply_uses_saved_plan_behind_destroy_guard(self):
        job = self.jobs()["apply_dev"]
        text = self.step_text(job)
        self.assertIn("actions/download-artifact@v4", text, "dev apply does not download the saved plan")
        down = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/download-artifact")]
        self.assertIn("matrix.dir", str(down[0]["with"]["name"]), "download must pick the artifact of this dev root")
        self.assertIn("terraform show -json tfplan", text, "dev apply does not inspect the saved plan")
        self.assertIn("allow-dev-destroy", text, "no explicit destroy opt-in")
        self.assertIn("contains(github.event.pull_request.labels.*.name, 'allow-dev-destroy')", read(self.wf))
        self.assertRegex(text, r"terraform apply -lock-timeout=5m tfplan", "dev apply must apply the exact saved plan")
        self.assertNotIn("-auto-approve", text, "dev apply must not run a fresh auto-approved apply")
        self.assertIn("blocked: destroys detected", text)
        self.assertIn("skipped: plan not clean", text)

    def test_plan_summary_script_counts_and_guards_destroys(self):
        import json, subprocess, sys, tempfile
        script = ROOT / "scripts" / "plan_summary.py"
        self.assertTrue(script.is_file(), "scripts/plan_summary.py missing")

        def rc(actions):
            return {"address": "x", "change": {"actions": actions}}

        cases = [
            ([rc(["create"]), rc(["update"]), rc(["no-op"])], False, 0, (1, 1, 0)),
            ([rc(["delete"]), rc(["create"])], False, 3, (1, 0, 1)),
            ([rc(["delete", "create"])], False, 3, (0, 0, 1)),
            ([rc(["create", "delete"])], False, 3, (0, 0, 1)),
            ([rc(["delete"])], True, 0, (0, 0, 1)),
        ]
        for changes, allow, code, (add, change, destroy) in cases:
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "plan.json"
                f.write_text(json.dumps({"resource_changes": changes}))
                args = [sys.executable, str(script), str(f)] + (["--allow-destroy"] if allow else [])
                res = subprocess.run(args, capture_output=True, text=True)
                self.assertEqual(res.returncode, code, res.stdout + res.stderr)
                self.assertIn(f"add={add}", res.stdout)
                self.assertIn(f"change={change}", res.stdout)
                self.assertIn(f"destroy={destroy}", res.stdout)

    # 4. re-apply dev on push to main
    def test_main_apply_heals_dev_and_gates_prod(self):
        job = self.jobs()["apply"]
        self.assertEqual(str(job.get("if", "")).strip(), "github.event_name == 'push' && github.ref == 'refs/heads/main'")
        include = job["strategy"]["matrix"]["include"]
        envs = {m["dir"]: m["environment"] for m in include}
        self.assertEqual(envs, {
            "envs/dev/us-east-1": "dev-us-east-1",
            "envs/dev/us-west-2": "dev-us-west-2",
            "envs/prod/us-east-1": "prod-us-east-1",
            "envs/prod/us-west-2": "prod-us-west-2",
        }, "push to main must re-apply both dev roots and both prod roots")
        self.assertEqual(job.get("environment"), "${{ matrix.environment }}")

    # 5. GitHub OIDC
    def test_aws_auth_uses_oidc_roles_and_skips_when_unset(self):
        doc = self.jobs_doc()
        jobs = doc["jobs"]
        text = read(self.wf)
        self.assertNotIn("AWS_ACCESS_KEY_ID", text, "static AWS keys must be replaced by OIDC")
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", text)
        top = doc.get("permissions", {})
        for name in ("plan", "apply_dev", "apply"):
            perms = jobs[name].get("permissions", top)
            self.assertEqual(perms.get("id-token"), "write", f"{name} lacks id-token: write")
            self.assertEqual(perms.get("contents"), "read", f"{name} must keep contents: read")
            steps = jobs[name]["steps"]
            cfg = [s for s in steps if str(s.get("uses", "")).startswith("aws-actions/configure-aws-credentials@v4")]
            self.assertEqual(len(cfg), 1, f"{name} does not configure AWS credentials through OIDC")
            self.assertIn("role-to-assume", cfg[0]["with"])
            self.assertIn("steps.creds.outputs.present == 'true'", str(cfg[0].get("if", "")), f"{name}: OIDC step not skipped without a role")
            jtext = self.step_text(jobs[name])
            self.assertIn("AWS_DEV_ROLE_ARN", jtext, f"{name} does not select the dev role")
            self.assertIn("AWS_PROD_ROLE_ARN", jtext, f"{name} does not select the prod role")
            self.assertIn("present=false", jtext, f"{name} does not skip cleanly without a role ARN")

    def test_readme_documents_hardened_ci(self):
        text = read(ROOT / "README.md")
        low = text.lower()
        for phrase in ["apply_dev", "step summary", "aws_dev_role_arn", "aws_prod_role_arn", "oidc",
                       "allow-dev-destroy", "concurrency", "saved plan", "pull_request", "id-token"]:
            self.assertIn(phrase, low, f"README lacks '{phrase}'")
        self.assertNotIn("AWS_ACCESS_KEY_ID", text, "README still documents static AWS keys")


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
