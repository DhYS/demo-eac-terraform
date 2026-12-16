#!/usr/bin/env bash
# Runs fmt -check, init -backend=false, validate and terraform test for every
# shared module and every envs/<env>/<region> root module. No AWS credentials needed.
# Usage: scripts/check.sh [--fmt-fix]
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TF="${TERRAFORM:-terraform}"
cd "$ROOT"

mapfile -t DIRS < <(
  for d in modules/*/ envs/*/*/; do
    [ -n "$(find "$d" -maxdepth 1 -name '*.tf' -print -quit)" ] && echo "${d%/}"
  done
)

if [ "${#DIRS[@]}" -eq 0 ]; then
  echo "No modules or region roots found." >&2
  exit 1
fi

fail=0
if [ "${1:-}" = "--fmt-fix" ]; then
  "$TF" fmt -recursive .
fi

printf '%-28s %-10s %-10s %-10s %-10s\n' "DIRECTORY" "FMT" "INIT" "VALIDATE" "TEST"
for d in "${DIRS[@]}"; do
  fmt=ok; init=ok; validate=ok; test=ok
  "$TF" fmt -check -recursive "$d" >/dev/null 2>&1 || { fmt=FAIL; fail=1; }
  if "$TF" -chdir="$d" init -backend=false -input=false >/dev/null 2>&1; then
    "$TF" -chdir="$d" validate >/dev/null 2>&1 || { validate=FAIL; fail=1; }
    if ls "$d"/tests/*.tftest.hcl >/dev/null 2>&1; then
      "$TF" -chdir="$d" test >/dev/null 2>&1 || { test=FAIL; fail=1; }
    else
      test=MISSING; fail=1
    fi
  else
    init=FAIL; validate=SKIP; test=SKIP; fail=1
  fi
  printf '%-28s %-10s %-10s %-10s %-10s\n' "$d" "$fmt" "$init" "$validate" "$test"
done

echo
echo "Repository structure tests:"
python3 -m unittest discover -s tests -v || fail=1

if [ "$fail" -ne 0 ]; then
  echo "CHECKS FAILED" >&2
  exit 1
fi
echo "ALL CHECKS PASSED"
