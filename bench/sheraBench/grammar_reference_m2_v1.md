# Shera v0.1.1 — grammar reference for the M2 grammar-informed track

This is a compact, task-facing reference derived from `grammar/shera.ebnf`,
`src/lexer/lexer.py`, and `src/parser/parser.py`. It describes the subset
needed by the four M2 v2 tasks and Tier-2's currently supported expression-body
fragment. It is not a replacement for the full language specification.

## Required source structure

A complete source file starts with a realm declaration. An act declaration
uses square brackets for parameters, `~` between each parameter name and
type, and the keyword `give` before its return type:

```shera
realm benchmark.example

act function_name [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        vow result * b == a
{
    give a / b
}
```

The example illustrates syntax only. It is not a benchmark answer.

## Exact syntax rules

- The first declaration is `realm <dotted-name>`. It is required.
- An act header is `act <name> [<name> ~ <type>, ...] give <return-type>`.
  An act with no parameters uses `[]`.
- A contract is introduced by `pact`, followed by one or more separate
  `ask <boolean-expression>` and/or `vow <boolean-expression>` lines.
  The `pact` section has no braces.
- The act body is enclosed in `{ ... }`. Return a value with `give <expression>`.
  Do not use `return`.
- Conditional expressions use
  `flow <condition> then <true-expression> else <false-expression>`.
  Do not use `if`.
- Parameter and local type annotations use `~`, not `:`. Act return types
  use `give`, not `->`.
- Use ASCII operators: `==`, `!=`, `<`, `<=`, `>`, `>=`, `&&`,
  `||`, and the implication keyword `implies`. Arithmetic operators are
  `+`, `-`, `*`, `/`, and `%`. Do not substitute Unicode symbols or
  `=>`.
- Relevant types for these tasks are `Int` and signed `Int8`.
- Separate declarations and pact clauses by newlines. Semicolons are also
  tokenized as separators, but newlines are preferred for readability.

## Tier-2 DSA boundary for this benchmark

The current Tier-2 encoder proves a single direct `give` expression in an
act body. For this benchmark, use exactly one direct `give` statement and
keep the returned computation in that expression (including a `flow`
expression when needed). Do not use statement-level loops, local mutation,
external calls, records, or unsupported data structures. A source program can
parse and type-check while still receiving `UNKNOWN` if its body exceeds this
verified fragment.

Every task's required `ask` and `vow` clauses remain mandatory. Passing the
parser alone is not a correct answer; the same checked-in v2 type checker,
required-contract rubric, and Tier-2 DSA verifier decide the outcome.
