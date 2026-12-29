# Three-file verified discount example

This example exercises the real `bring` resolver and CLI across three realms:

- `types.sx`: shared policy bounds and a Tier 2-verifiable amount predicate.
- `logic.sx`: imports the bounds transitively and implements a bounded discount calculation.
- `main.sx`: imports the calculation as the application entry module. Select the imported act with `--act`.

From the repository root:

```sh
shera check examples/real_world_demo/main.sx
shera verify --tier=2 examples/real_world_demo/types.sx
shera verify --tier=2 examples/real_world_demo/logic.sx
shera verify --tier=2 examples/real_world_demo/main.sx
shera run --tier=1 examples/real_world_demo/main.sx --act discounted_total --args '[10000,15]'
```

Expected runtime result: `8500`. The run response reports the linked realm order:
`examples.real_world_demo.types`, `examples.real_world_demo.logic`,
`examples.real_world_demo.main`.

The Tier 2 entry verification resolves the imported `discounted_total` act and reports its contract. The runtime command uses Tier 1 runtime pact guards. The demo does not claim interprocedural DSA proof across act calls.
