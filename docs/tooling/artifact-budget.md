# B8 — Measured Program Artifact Budget

## Measurement protocol

Measurements below come from the enforcing CI run for PR #81, not estimates. The executable baseline reproduces the pre-B8 native executable flags (`-std=c11 -O2 -Wl,--build-id=none`) without section garbage collection or post-link stripping. The optimized candidate uses the B8 executable flags and strips before manifest hashing. Startup is the arithmetic mean over **50 direct process invocations** per artifact; each invocation's JSON output and exit status are checked.

F1 is the original `suite/native_e4_max.sx` fixture, act `max_Int`, invoked with `7 3`. F2 is the original `examples/sssv_phase3/main.sx` fixture, act `main`, invoked with `417 true` and returning `Result<Int,Int>`. For F2, CI copies the module project to a temporary directory, runs `shera build --tier=2 --policy=development` to create the module ledger, then performs `build-native --exe --policy=strict`. The strict bring gate is not weakened.

## CI measurements

| Fixture | Executable before (bytes) | Executable after (bytes) | Delta (bytes) | Delta (%) | Startup before (ms) | Startup after (ms) | WASM (bytes) |
|---|---:|---:|---:|---:|---:|---:|---:|
| F1 `max_Int` | 16,272 | 14,376 | -1,896 | -11.65% | 0.568155 | 0.577521 | 294 |
| F2 `main` | 16,544 | 14,376 | -2,168 | -13.10% | 0.560737 | 0.570376 | 323 |

CI output identifiers: `B8_METRIC F1` and `B8_METRIC F2`. These numbers were produced by Runner #934 (run ID `53260709293`) at head `12b14765509ac40ec475b8d70193aa86f6c24e41`.

## `-O2` versus `-Os` selection

| Fixture | `-O2` bytes | `-Os` bytes | `-O2` startup (ms) | `-Os` startup (ms) |
|---|---:|---:|---:|---:|
| F1 | 14,376 | 14,376 | 0.554390 | 0.563922 |
| F2 | 14,376 | 14,376 | 0.560160 | 0.559837 |

Both optimization levels produced identical measured sizes. Across the two fixtures, mean candidate startup was 0.557275 ms for `-O2` and 0.561880 ms for `-Os`. **B8 selects `-O2`**: `-Os` delivered no size reduction and was slower in the aggregate. The normal `build-native` default remains `-O2`.

## Final per-target flags

- **Native executable (`.exe`):** `-std=c11 -O2 -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,--build-id=none`, followed by mandatory `strip --strip-all`. The strip operation completes before SHA-256 and signed manifest fields are computed. Program executables remain dynamically linked; `-static` is not used.
- **Native shared object (`.so`):** `-std=c11 -O2 -fPIC -shared -Wl,--build-id=none -Wl,--strip-debug`. No `--gc-sections` and no `--strip-all` are applied to shared objects, preserving exported symbols used by `ctypes`/`dlopen`.
- **WASM:** unchanged: `--target=wasm32-unknown-unknown -std=c11 -O2 -ffreestanding -fno-builtin -nostdlib -Wl,--no-entry -Wl,--export-all -Wl,--strip-all -Wl,--allow-undefined`. The measured sizes are reported as-is; no new WASM optimization is claimed.

## Hard CI budgets

| Artifact | Measured after (bytes) | Round up to 1 KiB | +10% rounded up to 1 KiB | Pinned hard budget (bytes) |
|---|---:|---:|---:|---:|
| F1 `.exe` | 14,376 | 15,360 | 17,408 | **17,408** |
| F2 `.exe` | 14,376 | 15,360 | 17,408 | **17,408** |
| F1 `.wasm` | 294 | 1,024 | 2,048 | **2,048** |
| F2 `.wasm` | 323 | 1,024 | 2,048 | **2,048** |

`tools/artifact_budget.py --enforce` rebuilds the original fixtures, remeasures them, prints the measurements and fails the CI step if the selected optimization changes or any artifact exceeds its pinned byte budget. The budget is a blocking gate, not an advisory warning.

## Preserved semantics and OPEN boundary

The complete CI workflow retains the E4, SSSV, B1–B7, P10 native suite, three-backend parity, JSON stdout, and runtime breach exit code 6 acceptance steps. The W6 differential test requires both native `--canonicalize` and native `verify` to reject trailing commas, comments, `.5`, `1.`, leading `+`, NaN/Infinity, and trailing garbage.

`examples/sssv/main.sx` remains **OPEN and outside executable scope** because it includes Text/List, capabilities, and foreign boundaries. B8 does not force it into `--exe` support. B8 does not modify DSA/checker semantics, SSSV fixtures, or the statically linked B7 `dist/shera` toolchain binary.