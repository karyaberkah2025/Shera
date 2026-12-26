# M3 — Incremental proof-cache harness

Run `shera bench`. The harness generates and parses independent 200-act `.sx` source fixtures, verifies all acts through the tier-aware proof cache, modifies the pact and body of 2/200 acts and 6/200 acts, reparses, then counts cache hits and verifier calls. It is a controlled source-edit fixture, not a production workload benchmark.
