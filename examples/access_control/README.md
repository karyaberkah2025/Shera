# Access-control dogfooding example

This three-file project exercises the module loader and the bounded DSA shape-match fragment:

- `types.sx` declares the closed `Role` shape.
- `logic.sx` implements `authorize_admin` with an exhaustive match: User is denied and Admin is allowed.
- `main.sx` imports the policy and attempts the operation as `User`.

From the repository root:

```sh
shera check examples/access_control/main.sx
shera run examples/access_control/main.sx
shera verify --tier=2 examples/access_control/logic.sx
```

The entry program returns `false` for the User attempt. A separate negative-control act, `claim_every_role_is_admin`, deliberately states the false universal claim `vow result == true`. Tier 2 must return `BREACH` with the `Role.User` case because the implementation denies that role. The invalid claim is never executed as part of the application demo, so the runtime pact guard remains intact. This proves the bounded counterexample behavior, not interprocedural proof across the imported act call.
