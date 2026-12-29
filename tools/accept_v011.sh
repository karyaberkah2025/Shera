#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[accept-v0.1.1] full unit suite"
python -m unittest discover -s tests -v
python -m compileall -q src tests bench

echo "[accept-v0.1.1] official Qwen ten-task M2 pack + ask-skip controls"
python -m unittest tests.test_official_m2_pack -v
python -m unittest tests.test_official_m2_scorer -v
python -m unittest tests.test_official_m2_collection -v

echo "[accept-v0.1.1] positive G1 fixtures"
shera parse tests/golden/g1_bond_decl.sx >/dev/null
shera check tests/golden/g1_bond_decl.sx >/dev/null
shera parse tests/golden/g1_assignment.sx >/dev/null
shera check tests/golden/g1_assignment.sx >/dev/null
shera parse tests/golden/g1_steps_bound.sx >/dev/null
shera check tests/golden/g1_steps_bound.sx >/dev/null

assignment_output="$(shera run tests/golden/g1_assignment.sx --act increment)"
python -c 'import json,sys; result=json.load(sys.stdin); assert result["result"] == 10, result' <<< "$assignment_output"

echo "[accept-v0.1.1] temporary .sx parser positive and negative controls"
# The malformed fixture is tracked as .sx.invalid, outside the Shera-source
# domain. Materialize it as .sx for parser testing so the expected exit 2 must
# come from syntax rejection, never from the extension/domain gate.
positive_fixture="$(mktemp --suffix=.sx)"
cp examples/hello.sx "$positive_fixture"
set +e
shera parse "$positive_fixture" >/dev/null 2>&1
positive_status=$?
set -e
rm -f "$positive_fixture"
test "$positive_status" -eq 0

negative_fixture="$(mktemp --suffix=.sx)"
cp tests/parser/fixtures/g1_neg_syntax.sx.invalid "$negative_fixture"
set +e
shera parse "$negative_fixture" >/dev/null 2>&1
parse_status=$?
set -e
rm -f "$negative_fixture"
# Exact syntax exit code is required; any other failure is not an acceptable negative control.
test "$parse_status" -eq 2

echo "[accept-v0.1.1] mutation calibration: strong golden suite >= tau=0.8 and vow true trap = 0"
python - <<'PY'
from pathlib import Path
from src.parser.parser import parse
from src.mutate.mutate import mutation_report

root = Path("tests/golden")
strong_names = ("clamp_strong.sx", "diskon_strong.sx", "max_ok.sx", "safe_div_fixed.sx", "inc_safe.sx")
reports = []
for name in strong_names:
    program = parse((root / name).read_text(encoding="utf-8"))
    reports.extend(mutation_report(program, act, 2) for act in program.acts)
killed = sum(item["killed"] for item in reports)
gaps = sum(item["survived_spec_gap"] for item in reports)
score = killed / (killed + gaps) if killed + gaps else None
assert score is not None and score >= 0.8, {"score": score, "killed": killed, "gaps": gaps}

trap = parse((root / "m2_trap_vow_true.sx").read_text(encoding="utf-8"))
trap_reports = [mutation_report(trap, act, 2) for act in trap.acts]
assert len(trap_reports) == 1 and trap_reports[0]["score"] == 0.0, trap_reports
print({"strong_mutation_score": score, "killed": killed, "survived_spec_gap": gaps, "vow_true_trap_score": 0.0})
PY

echo "[accept-v0.1.1] weak Int8 pact must BREACH at x=127"
set +e
overflow_output="$(shera verify --tier=2 tests/golden/inc_overflow.sx)"
overflow_status=$?
set -e
test "$overflow_status" -eq 4
python -c 'import json,sys; reports=json.load(sys.stdin); assert any(r.get("counter_example",{}).get("x") == 127 for r in reports), reports' <<< "$overflow_output"

echo "ACCEPTANCE: PASS"
