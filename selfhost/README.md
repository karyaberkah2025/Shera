# shc: self-hosted Shera compiler (core subset)

`shc.sx` is a Shera-to-C compiler written in Shera. It compiles itself.

    sh selfhost/build.sh && sh selfhost/test.sh     # needs sh, gzip and a C compiler; no Python
    build/shc < program.sx > program.c
    cc -std=c11 -Inative/selfhost program.c -o program     # needs `act main[input ~ Text] give Text`

The bootstrap seed is kept as `native/selfhost/seed.c.gz`; the build inflates
it to the ignored `build/seed.c` before compiling. After editing `shc.sx`:
run `sh selfhost/build.sh --update-seed`, then run the tests. A change that
needs new syntax inside shc itself takes two steps: teach shc the syntax and
update the seed first, then use it.

## Supported
Multi-file projects rooted at the current working directory: `bring realm` and `bring realm.{symbol}` (including transitive imports; cycles, missing modules/symbols, realm/path mismatches, and ambiguous imported names are rejected). Invoke `build/shc path/to/entry.sx` from the project root. Stdin mode remains for single-file source; `bring` on stdin is rejected because no project root can be established.

`form`, `shape`, `act`, `pact ask/vow` (runtime checks only), `hold`
with a type, assignment, `give`, `flow` loops and match, `flow..then..else`,
Int (64-bit, overflow traps), Bool, Text, List<T>, Text builtins.

## Not supported (rejected, not ignored)
`bond`, `seal`, `touch`, generics, Option/Result, IntN, concurrency, FFI.

## Not claimed
No static verification (no DSA/Z3) and no linear-ownership checking. The C
compiler, libc, `shera_rt.h` and the committed compressed C `seed.c` are
trusted. The runtime never frees memory. Module paths are relative `.sx` paths below the current project root; absolute paths, `.`/`..` path components, symlink escapes, and source files above 1 MiB are rejected. Parser and import diagnostics use `file:line:column` locations (columns count source bytes).
