# Three-file verified discount example

This example exercises the real `bring` resolver and CLI across three realms:

- `types.sx`: shared policy bounds and a Tier 2-verifiable amount predicate.
- `logic.sx`: imports the bounds transitively and implements a bounded discount calculation.
- `main.sx`: imports the calculation as the application entry module. It intentionally declares no act; select the imported act with `--act`.

From the repository root, after installing Shera and its native Z3 runtime:

```sh
shera check examples/real_world_demo/main.sx
shera verify --tier=2 examples/real_world_demo/types.sx
shera verify --tier=2 examples/real_world_demo/logic.sx
shera run --tier=1 examples/real_world_demo/main.sx --act discounted_total --args '[10000,15]'
```

Expected runtime result: `8500`. The run response also reports the linked realm order:
`examples.real_world_demo.types`, `examples.real_world_demo.logic`,
`examples.real_world_demo.main`.

The Tier 2 commands prove the contracts on the two proof-bearing modules. The entry module is a composition/launch module with no own act, so its empty verification report is not presented as a proof. The execution command uses Tier 1 runtime pact guards; the imported logic contract is independently verified by the preceding Tier 2 command. The demo does not claim interprocedural DSA proof of act calls.
