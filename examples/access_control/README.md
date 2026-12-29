# Access-control dogfooding example

This three-file project exercises the module loader and the bounded DSA shape-match fragment:

- `types.sx` declares the closed `Role` shape.
- `logic.sx` implements `authorize_admin` with an exhaustive match.
- `main.sx` imports the policy and attempts the operation as `User`.

From the repository root:

```sh
shera check examples/access_control/main.sx
shera run examples/access_control/main.sx
shera verify --tier=2 examples/access_control/logic.sx
```

The entry program returns `false` for the User attempt. The logic act deliberately carries the universal claim `vow result == true`; Tier 2 must return `BREACH` with the `Role.User` case because the implementation denies that role. This is an adversarial negative control, not a claim that an unauthorized request is accepted. The proof is scoped to the supported closed-shape match model and this act; it is not interprocedural proof across the imported call.
