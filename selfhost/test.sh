#!/bin/sh
# Behaviour and negative tests for build/shc. Run after build.sh.
set -eu
cd "$(dirname "$0")"
SHC="$(cd .. && pwd)/build/shc"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
FLAGS="-std=c11 -O1 -Wall -Werror -Wno-unused-function -I../native/selfhost"
fail() { echo "FAIL: $1" >&2; exit 1; }
build() { "$SHC" < "$1" > "$T/p.c" && ${CC:-cc} $FLAGS "$T/p.c" -o "$T/p"; }
run_ok() { # name body expected
    printf 'realm t\n%s\n' "$2" > "$T/p.sx"
    build "$T/p.sx" || fail "$1: did not build"
    got=$(printf '' | "$T/p") || fail "$1: aborted"
    [ "$got" = "$3" ] || fail "$1: got '$got'"
    echo "ok $1"
}
run_trap() { # name body
    printf 'realm t\n%s\n' "$2" > "$T/p.sx"
    build "$T/p.sx" || fail "$1: did not build"
    rc=0; printf '' | "$T/p" >/dev/null 2>&1 || rc=$?
    [ "$rc" = 70 ] || fail "$1: exit $rc, wanted guard exit 70"
    echo "ok $1"
}
rejects() { # name body
    printf 'realm t\n%s\n' "$2" > "$T/p.sx"
    rc=0; "$SHC" < "$T/p.sx" >/dev/null 2>&1 || rc=$?
    [ "$rc" = 70 ] || fail "$1: accepted (exit $rc)"
    echo "ok rejects $1"
}
run_ok shapes 'shape E { Lit[v ~ Int], Add[a ~ E, b ~ E] }
act ev[e ~ E] give Int { flow e | Lit[v] -> { give v } | Add[a, b] -> { give ev[a] + ev[b] } }
act main[s ~ Text] give Text { give text_from_byte[ev[Add[Lit[40], Lit[25]]]] }' A
run_ok loop_list 'act main[s ~ Text] give Text {
    hold xs ~ List<Text> = empty_list_of[Text]
    hold i ~ Int = 0
    flow i < 3 { xs = push[xs, "ab"]
        i = i + 1 }
    flow xs.len == 3 && xs[2] == "ab" | true -> { give "yes" } | _ -> { give "no" }
}' yes
run_trap ask 'act f[x ~ Int] give Int pact ask x > 0 { give x }
act main[s ~ Text] give Text { hold y ~ Int = f[0]
    give "" }'
run_trap vow 'act f[x ~ Int] give Int pact vow result > x { give x }
act main[s ~ Text] give Text { hold y ~ Int = f[1]
    give "" }'
run_trap overflow 'act main[s ~ Text] give Text { hold y ~ Int = 999999999999999999 * 999999999999999999
    give "" }'
run_trap bounds 'act main[s ~ Text] give Text { give slice[s, 0, 1] }'
rejects type_mismatch 'act f[] give Int { give "x" }'
rejects unknown_name 'act f[] give Int { give nope }'
rejects duplicate_binding 'act f[x ~ Int] give Int { hold x ~ Int = 1
    give x }'
rejects untyped_hold 'act f[] give Int { hold y = 1
    give y }'
rejects touch_effect 'act f[] give Int touch [net] { give 1 }'
rejects bond 'bond B { x ~ Int }'
rejects bring 'bring a.b'
rejects unterminated 'act f[] give Int { give 1'
## Multi-file bring: selected symbols, transitive graph, and source locations.
PROJECT="$T/project"
mkdir -p "$PROJECT/app"
## Isolate selective imports from transitive module traversal before combined coverage.
mkdir -p "$PROJECT/app"
cat > "$PROJECT/app/direct.sx" <<'SHERA'
realm app.direct
act chosen[x ~ Int] give Int { give x * 2 }
act hidden[x ~ Int] give Int { give x * 3 }
SHERA
cat > "$PROJECT/app/direct_entry.sx" <<'SHERA'
realm app.direct_entry
bring app.direct.{chosen}
act main[s ~ Text] give Text {
    flow chosen[21] == 42 | true -> { give "selective" } | _ -> { give "bad" }
}
SHERA
(cd "$PROJECT" && "$SHC" app/direct_entry.sx > "$T/direct.c") || fail "selective-only bring did not compile"
${CC:-cc} $FLAGS "$T/direct.c" -o "$T/direct"
got=$(printf '' | "$T/direct") || fail "selective-only program aborted"
[ "$got" = "selective" ] || fail "selective-only bring got '$got'"
echo "ok bring selective-only"

cat > "$PROJECT/app/leaf.sx" <<'SHERA'
realm app.leaf
act twice[x ~ Int] give Int { give x * 2 }
SHERA
cat > "$PROJECT/app/middle.sx" <<'SHERA'
realm app.middle
bring app.leaf
act double[x ~ Int] give Int { give twice[x] }
SHERA
cat > "$PROJECT/app/transitive_entry.sx" <<'SHERA'
realm app.transitive_entry
bring app.middle
act main[s ~ Text] give Text {
    flow double[21] == 42 then "transitive" else "bad"
}
SHERA
(cd "$PROJECT" && "$SHC" app/transitive_entry.sx > "$T/transitive.c") || fail "transitive-only bring did not compile"
${CC:-cc} $FLAGS "$T/transitive.c" -o "$T/transitive"
got=$(printf '' | "$T/transitive") || fail "transitive-only program aborted"
[ "$got" = "transitive" ] || fail "transitive-only bring got '$got'"
echo "ok bring transitive-only"

cat > "$PROJECT/app/base.sx" <<'SHERA'
realm app.base
act twice[x ~ Int] give Int { give x * 2 }
SHERA
cat > "$PROJECT/app/math.sx" <<'SHERA'
realm app.math
bring app.base.{twice}
act double[x ~ Int] give Int { give twice[x] }
act triple[x ~ Int] give Int { give x * 3 }
SHERA
cat > "$PROJECT/app/main.sx" <<'SHERA'
realm app.main
bring app.math.{double}
act main[s ~ Text] give Text {
    flow double[21] == 42 then "linked" else "bad"
}
SHERA
(cd "$PROJECT" && "$SHC" app/main.sx > "$T/bring.c") || fail "multi-file bring did not compile"
${CC:-cc} $FLAGS "$T/bring.c" -o "$T/bring"
got=$(printf '' | "$T/bring") || fail "multi-file program aborted"
[ "$got" = "linked" ] || fail "transitive/selected bring got '$got'"
echo "ok bring selected + transitive"

cat > "$PROJECT/app/types.sx" <<'SHERA'
realm app.types
form Point { x ~ Int }
act point_x[p ~ Point] give Int { give p.x }
SHERA
cat > "$PROJECT/app/types_entry.sx" <<'SHERA'
realm app.types_entry
bring app.types.{Point, point_x}
act main[s ~ Text] give Text {
    give text_from_byte[point_x[Point { x = 42 }]]
}
SHERA
(cd "$PROJECT" && "$SHC" app/types_entry.sx > "$T/types.c") || fail "imported form did not compile"
${CC:-cc} $FLAGS "$T/types.c" -o "$T/types"
got=$(printf '' | "$T/types") || fail "imported form program aborted"
[ "$got" = "*" ] || fail "imported form got '$got'"
echo "ok bring imported form + act"

mkdir -p "$PROJECT/stdlib"
cat > "$PROJECT/stdlib/math.sx" <<'SHERA'
realm std.math
act answer[] give Int { give 42 }
SHERA
cat > "$PROJECT/app/std.sx" <<'SHERA'
realm app.std
bring std.math.{answer}
act main[s ~ Text] give Text { give text_from_byte[answer[]] }
SHERA
(cd "$PROJECT" && "$SHC" app/std.sx > "$T/std.c") || fail "stdlib realm did not compile"
${CC:-cc} $FLAGS "$T/std.c" -o "$T/std"
got=$(printf '' | "$T/std") || fail "stdlib program aborted"
[ "$got" = "*" ] || fail "stdlib realm got '$got'"
echo "ok bring std realm mapping"

cat > "$PROJECT/app/all.sx" <<'SHERA'
realm app.all
bring app.math
act main[s ~ Text] give Text {
    flow triple[14] == 42 then "all" else "bad"
}
SHERA
(cd "$PROJECT" && "$SHC" app/all.sx > "$T/all.c") || fail "whole-module bring did not compile"
${CC:-cc} $FLAGS "$T/all.c" -o "$T/all"
got=$(printf '' | "$T/all") || fail "whole-module program aborted"
[ "$got" = "all" ] || fail "whole-module bring got '$got'"
echo "ok bring whole module"

cat > "$PROJECT/app/leak.sx" <<'SHERA'
realm app.leak
bring app.math.{double}
act main[s ~ Text] give Text { give text_from_byte[triple[1]] }
SHERA
cat > "$PROJECT/app/missing.sx" <<'SHERA'
realm app.missing
bring app.absent
act main[s ~ Text] give Text { give "no" }
SHERA
cat > "$PROJECT/app/not_exported.sx" <<'SHERA'
realm app.not_exported
bring app.math.{absent}
act main[s ~ Text] give Text { give "no" }
SHERA
cat > "$PROJECT/app/bad_selector.sx" <<'SHERA'
realm app.bad_selector
bring app.math.{double,}
act main[s ~ Text] give Text { give "no" }
SHERA
cat > "$PROJECT/app/invalid.sx" <<'SHERA'
realm app.invalid
act bad[x ~ Int] give Int { give "wrong type" }
SHERA
cat > "$PROJECT/app/invalid_entry.sx" <<'SHERA'
realm app.invalid_entry
bring app.invalid
act main[s ~ Text] give Text { give "no" }
SHERA
cat > "$PROJECT/app/wrong.sx" <<'SHERA'
realm wrong.realm
act value[] give Int { give 1 }
SHERA
cat > "$PROJECT/app/wrong_entry.sx" <<'SHERA'
realm app.wrong_entry
bring app.wrong
act main[s ~ Text] give Text { give "no" }
SHERA
cat > "$PROJECT/app/cycle_a.sx" <<'SHERA'
realm app.cycle_a
bring app.cycle_b
act a[] give Int { give 1 }
SHERA
cat > "$PROJECT/app/cycle_b.sx" <<'SHERA'
realm app.cycle_b
bring app.cycle_a
act b[] give Int { give 2 }
SHERA
cat > "$PROJECT/app/cycle_entry.sx" <<'SHERA'
realm app.cycle_entry
bring app.cycle_a
act main[s ~ Text] give Text { give "no" }
SHERA
reject_file() {
    label=$1
    path=$2
    expected=$3
    rc=0
    (cd "$PROJECT" && "$SHC" "$path") >/dev/null 2>"$T/bring.err" || rc=$?
    [ "$rc" = 70 ] || fail "$label accepted (exit $rc)"
    grep -Fq "$expected" "$T/bring.err" || fail "$label missing diagnostic '$expected': $(cat "$T/bring.err")"
    echo "ok rejects bring $label"
}
reject_file "selector leakage" app/leak.sx "app/leak.sx:3:52:"
reject_file "missing realm" app/missing.sx "app/missing.sx:2:1:"
cat > "$T/outside.sx" <<'SHERA'
realm app.escape
act value[] give Int { give 1 }
SHERA
ln -s "$T/outside.sx" "$PROJECT/app/escape.sx"
cat > "$PROJECT/app/escape_entry.sx" <<'SHERA'
realm app.escape_entry
bring app.escape
act main[s ~ Text] give Text { give "no" }
SHERA
reject_file "symlink escape" app/escape_entry.sx "app/escape_entry.sx:2:1:"
reject_file "missing selector" app/not_exported.sx "app/not_exported.sx:2:1:"
reject_file "trailing selector comma" app/bad_selector.sx "app/bad_selector.sx:2:24:"
reject_file "imported source type error" app/invalid_entry.sx "app/invalid.sx:2:29:"
reject_file "realm/path mismatch" app/wrong_entry.sx "app/wrong.sx:1:7:"
reject_file "import cycle" app/cycle_entry.sx "app/cycle_b.sx:2:1:"
cat > "$PROJECT/app/amb_left.sx" <<'SHERA'
realm app.amb_left
act value[] give Int { give 1 }
SHERA
cat > "$PROJECT/app/amb_right.sx" <<'SHERA'
realm app.amb_right
act value[] give Int { give 2 }
SHERA
cat > "$PROJECT/app/ambiguous.sx" <<'SHERA'
realm app.ambiguous
bring app.amb_left.{value}
bring app.amb_right.{value}
act main[s ~ Text] give Text { give "no" }
SHERA
reject_file "ambiguous symbols" app/ambiguous.sx "app/amb_right.sx:2:5:"
# A source on stdin has no root path, so a bring must fail closed.
rc=0
printf 'realm app.stdin\nbring app.math\nact main[s ~ Text] give Text { give "" }\n' | "$SHC" >/dev/null 2>"$T/bring-stdin.err" || rc=$?
[ "$rc" = 70 ] || fail "stdin bring accepted"
grep -Fq "bring requires path-based compilation" "$T/bring-stdin.err" || fail "stdin bring diagnostic missing"
echo "ok rejects bring stdin without project root"

echo "ALL TESTS PASS"
