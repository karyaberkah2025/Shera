#!/bin/sh
# Behaviour and negative tests for build/shc. Run after build.sh.
set -eu
cd "$(dirname "$0")"
SHC=../build/shc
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
echo "ALL TESTS PASS"
