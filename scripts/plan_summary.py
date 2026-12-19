#!/usr/bin/env python3
"""Summarise a saved Terraform plan and guard against destroys.

Usage:
  terraform show -json tfplan | python3 scripts/plan_summary.py - [--label NAME] [--allow-destroy]
  python3 scripts/plan_summary.py plan.json [--allow-destroy]

Counts resource_changes by action: add (create), change (update), destroy (any
action list containing "delete": a destroy or a replacement), replace (delete
together with create). Prints key=value lines (add, change, destroy, replace,
allow_destroy, guard). With --label, appends a Markdown table to the file named
by GITHUB_STEP_SUMMARY when that variable is set.

Exit codes: 0 = guard passed; 3 = destroy > 0 and --allow-destroy not given
(blocked: destroys detected); 2 = the plan JSON could not be read
(skipped: plan not clean).
"""
import argparse
import json
import os
import sys

BLOCKED = 3
NOT_CLEAN = 2


def count_actions(plan):
    counts = {"add": 0, "change": 0, "destroy": 0, "replace": 0}
    for rc in plan.get("resource_changes") or []:
        actions = list((rc.get("change") or {}).get("actions") or [])
        if "delete" in actions:
            counts["destroy"] += 1
            if "create" in actions:
                counts["replace"] += 1
        elif actions == ["create"]:
            counts["add"] += 1
        elif actions == ["update"]:
            counts["change"] += 1
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan_json", help="file with 'terraform show -json tfplan' output, or - for stdin")
    ap.add_argument("--allow-destroy", action="store_true", help="pass the guard even when destroys are planned")
    ap.add_argument("--label", help="root directory shown in the step summary")
    args = ap.parse_args(argv)

    try:
        raw = sys.stdin.read() if args.plan_json == "-" else open(args.plan_json, encoding="utf-8").read()
        plan = json.loads(raw)
        if not isinstance(plan, dict):
            raise ValueError("plan JSON is not an object")
    except (OSError, ValueError) as exc:
        print(f"skipped: plan not clean ({exc})")
        return NOT_CLEAN

    c = count_actions(plan)
    blocked = c["destroy"] > 0 and not args.allow_destroy
    guard = "blocked: destroys detected" if blocked else (
        "passed: destroys allowed by allow-dev-destroy" if c["destroy"] > 0 else "passed")
    for k in ("add", "change", "destroy", "replace"):
        print(f"{k}={c[k]}")
    print(f"allow_destroy={str(args.allow_destroy).lower()}")
    print(f"guard={guard}")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if args.label and summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"### terraform plan: {args.label}\n\n")
            fh.write("| add | change | destroy | replace | guard |\n| --- | --- | --- | --- | --- |\n")
            fh.write(f"| {c['add']} | {c['change']} | {c['destroy']} | {c['replace']} | {guard} |\n\n")
    return BLOCKED if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
