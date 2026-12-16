#!/usr/bin/env python3
"""Validate a commit message: conventional subject plus Summary, Changes,
Reasons, Tests and Knowledge sync sections. Usage: check_commit_msg.py MSGFILE
"""
import re
import sys

SECTIONS = ["Summary", "Changes", "Reasons", "Tests", "Knowledge sync"]
SUBJECT = re.compile(r"^(feat|fix|docs|test|refactor|chore|ci)(\([A-Za-z0-9._/-]+\))?: .+$")


def validate(text):
    lines = [l for l in text.splitlines() if not l.startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return ["empty commit message"]
    subject = lines[0].strip()
    if subject.startswith(("Merge ", "Revert ")):
        return []
    errors = []
    if len(subject) > 72:
        errors.append("subject exceeds 72 characters")
    if not SUBJECT.match(subject):
        errors.append("subject must be conventional: type(scope): summary or type: summary")
    found, current = {}, None
    names = {s.lower(): s for s in SECTIONS}
    for line in lines[1:]:
        key = names.get(line.strip().lower())
        if key:
            current = key
            found[current] = []
        elif current:
            found[current].append(line)
    for s in SECTIONS:
        if s not in found:
            errors.append(f"missing required section: {s}")
        elif not "\n".join(found[s]).strip():
            errors.append(f"empty required section: {s}")
    if "Changes" in found and not any(re.match(r"^\s*-\s+\S", l) for l in found["Changes"]):
        errors.append("Changes section must contain at least one bullet")
    return errors


def main():
    if len(sys.argv) != 2:
        print("usage: check_commit_msg.py MSGFILE", file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8") as fh:
        errors = validate(fh.read())
    for e in errors:
        print(f"commit message error: {e}", file=sys.stderr)
    if not errors:
        print("commit message ok")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
