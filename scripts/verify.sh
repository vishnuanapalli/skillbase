#!/usr/bin/env bash
# Runs every test in this repo. Exits non-zero if any fails.
#
#   bash scripts/verify.sh
#
# Offline: standard-library Python only, no network, no installs.
set -u
cd "$(dirname "$0")/.." || exit 1

# Steps run four at a time, each in its own process with its own output; results print in the order listed below.
at_once=4
work=$(mktemp -d) || exit 1
trap 'rm -rf "$work"' EXIT
names=(); pids=()
step() {   # step <name> <command...>
  names+=("$1"); shift
  n=${#pids[@]}
  if [ "$n" -ge "$at_once" ]; then wait "${pids[$((n - at_once))]}"; fi  # the step four places back has ended
  ( "$@" >"$work/$n.out" 2>&1; echo $? >"$work/$n.code" ) &
  pids+=("$!")
}
report() {
  wait
  failed=0
  for n in "${!names[@]}"; do
    if [ "$(cat "$work/$n.code" 2>/dev/null)" = 0 ]; then
      printf 'PASS  %-30s %s\n' "${names[$n]}" "$(grep -E '^Ran [0-9]+ tests?|^lint: |^preflight coverage: ' "$work/$n.out" | sed 's/ in [0-9.]*s$//' | tail -n 1)"
    else
      failed=$((failed + 1))
      printf 'FAIL  %-30s\n' "${names[$n]}"
      tail -n 40 "$work/$n.out"
    fi
  done
}

step "my-voice check_draft"   python3 -I -B -m unittest discover -s tests/my_voice -p 'test_*.py'
step "build-compass gate 1/3" python3 -I -B scripts/run_part.py 1 3 tests/build_compass/test_gate.py skills/build-compass
step "build-compass gate 2/3" python3 -I -B scripts/run_part.py 2 3 tests/build_compass/test_gate.py skills/build-compass
step "build-compass gate 3/3" python3 -I -B scripts/run_part.py 3 3 tests/build_compass/test_gate.py skills/build-compass
step "repo installer"         python3 -I -B tests/install/test_install.py
step "research check_report"   python3 -I -B -m unittest discover -s tests/research -p 'test_*.py'
step "handoff check"           python3 -I -B -m unittest discover -s tests/handoff -p 'test_*.py'
step "skills index"            python3 -I -B tests/index/test_build_skills_index.py
step "submission checks"       python3 -I -B -m unittest discover -s tests/submission -p 'test_check_*.py'
step "submission holes"        python3 -I -B tests/submission/test_holes.py

report
if [ "$failed" -eq 0 ]; then
  echo "VERIFY: PASS (${#names[@]} steps)"
else
  echo "VERIFY: FAIL ($failed of ${#names[@]} steps failed)"
fi
[ "$failed" -eq 0 ]
