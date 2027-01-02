# shc: self-hosted Shera compiler (core subset)

`shc.sx` is a Shera-to-C compiler written in Shera. It compiles itself.

    sh selfhost/build.sh && sh selfhost/test.sh     # needs sh and a C compiler, no Python
    build/shc < program.sx > program.c
    cc -std=c11 -Inative/selfhost program.c -o program     # needs `act main[input ~ Text] give Text`

After editing `shc.sx`: `sh selfhost/build.sh --update-seed`, then run the tests.
A change that needs new syntax inside shc itself takes two steps: teach shc the
syntax and update the seed first, then use it.

## Supported
Single file: `form`, `shape`, `act`, `pact ask/vow` (runtime checks only), `hold`
with a type, assignment, `give`, `flow` loops and match, `flow..then..else`,
Int (64-bit, overflow traps), Bool, Text, List<T>, Text builtins.

## Not supported (rejected, not ignored)
`bring`, `bond`, `seal`, `touch`, generics, Option/Result, IntN, concurrency, FFI.

## Not claimed
No static verification (no DSA/Z3) and no linear-ownership checking. The C
compiler, libc, `shera_rt.h` and the committed `seed.c`
(both in `native/selfhost/`) are trusted. The runtime
never frees memory.
