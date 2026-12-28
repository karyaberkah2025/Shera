#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[accept-v0.1.1] full unit suite"
python -m unittest discover -s tests -v
python -m compileall -q src tests bench

echo "[accept-v0.1.1] positive G1 fixtures"
shera parse tests/golden/g1_bond_decl.sx >/dev/null
shera check tests/golden/g1_bond_decl.sx >/dev/null
shera parse tests/golden/g1_assignment.sx >/dev/null
shera check tests/golden/g1_assignment.sx >/dev/null
shera parse tests/golden/g1_steps_bound.sx >/dev/null
shera check tests/golden/g1_steps_bound.sx >/dev/null

assignment_output="$(shera run tests/golden/g1_assignment.sx --act increment)"
python -c 'import json,sys; result=json.load(sys.stdin); assert result["result"] == 10, result' <<< "$assignment_output"

echo "[accept-v0.1.1] negative parser control"
set +e
shera parse tests/golden/g1_neg_syntax.sx >/dev/null 2>&1
parse_status=$?
set -e
test "$parse_status" -eq 2

echo "[accept-v0.1.1] mutation calibration: strong pact >= tau=0.8"
strong_output="$(shera mutate --suggest tests/golden/clamp_strong.sx)"
python -c 'import json,sys; report=json.load(sys.stdin); assert report["score"] is not None and report["score"] >= 0.8, report' <<< "$strong_output"

echo "[accept-v0.1.1] mutation calibration: vow true trap scores zero"
set +e
trap_output="$(shera mutate --suggest tests/golden/m2_trap_vow_true.sx)"
trap_status=$?
set -e
test "$trap_status" -eq 7
python -c 'import json,sys; report=json.load(sys.stdin); assert report["score"] == 0.0, report' <<< "$trap_output"

echo "[accept-v0.1.1] weak Int8 pact must BREACH at x=127"
set +e
overflow_output="$(shera verify --tier=2 tests/golden/inc_overflow.sx)"
overflow_status=$?
set -e
test "$overflow_status" -eq 4
python -c 'import json,sys; reports=json.load(sys.stdin); assert any(r.get("counter_example",{}).get("x") == 127 for r in reports), reports' <<< "$overflow_output"

echo "ACCEPTANCE: PASS"
