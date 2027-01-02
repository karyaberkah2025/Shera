from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITERATIONS = 50
FIXTURES = {
    "F1": {
        "source": "suite/native_e4_max.sx",
        "act": "max_Int",
        "args": ["7", "3"],
        "policy": "development",
        "policy_file": None,
    },
    "F2": {
        "source": "examples/sssv_phase3/main.sx",
        "act": "main",
        "args": ["417", "true"],
        "policy": "strict",
        "policy_file": "examples/sssv_phase3/sssv.policy",
    },
}
# Replaced with CI-measured values before the enforcing B8 commit.
PINNED_BUDGETS = {
    "F1.exe": 17408,
    "F2.exe": 17408,
    "F1.wasm": 2048,
    "F2.wasm": 2048,
}


def run(command, *, cwd=ROOT, env=None):
    result = subprocess.run(
        [str(item) for item in command],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(map(str, command))}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def cli():
    executable = shutil.which("shera")
    if not executable:
        raise RuntimeError("installed shera CLI was not found on PATH")
    return [executable]


def copy_f2_project(destination: Path) -> Path:
    for relative in (
        "examples/sssv_phase3/main.sx",
        "examples/sssv_phase3/strict_ledger.sx",
        "examples/sssv_phase3/sssv.policy",
        "spec/SHERA-SPEC-v0.1.2.md",
    ):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    return destination


def prepare_project(name: str, temp_root: Path) -> tuple[Path, Path, dict]:
    fixture = FIXTURES[name]
    if name == "F1":
        return ROOT, Path(fixture["source"]), fixture
    project = copy_f2_project(temp_root / "f2-project")
    run(
        [
            *cli(), "build", "--tier=2", "--policy=development",
            "--policy-file", fixture["policy_file"],
        ],
        cwd=project,
    )
    return project, Path(fixture["source"]), fixture


def make_key(temp_root: Path) -> Path:
    private_key = temp_root / "b8-native-private.pem"
    run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", private_key])
    return private_key


def build_fixture(
    name: str,
    target: str,
    output: Path,
    temp_root: Path,
    *,
    opt_level: str = "2",
    profile: str = "optimized",
    signing_key: Path | None = None,
) -> tuple[Path, dict]:
    project, source, fixture = prepare_project(name, temp_root)
    command = [
        *cli(), "build-native", source, "--target", target,
        "--cc", "clang-18" if target == "wasm32" else "cc",
        "--tier", "2", "--policy", fixture["policy"],
        "--output", output, "--opt-level", opt_level,
    ]
    if fixture["policy_file"]:
        command.extend(["--policy-file", fixture["policy_file"]])
    if target == "native":
        command.extend(["--exe", "--signing-key", signing_key])
    environment = dict(os.environ)
    environment["SOURCE_DATE_EPOCH"] = "0"
    if profile == "baseline":
        environment["SHERA_NATIVE_ARTIFACT_PROFILE"] = "baseline"
        environment["SHERA_NATIVE_MEASURE_BASELINE"] = "1"
    else:
        environment.pop("SHERA_NATIVE_ARTIFACT_PROFILE", None)
        environment.pop("SHERA_NATIVE_MEASURE_BASELINE", None)
    run(command, cwd=project, env=environment)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    artifact = next(
        item for item in manifest["artifacts"]
        if item.get("act") == fixture["act"]
        and item.get("kind") == ("standalone-executable" if target == "native" else "wasm-module")
    )
    binary = output / artifact["binary"]
    if not binary.is_file():
        raise RuntimeError(f"manifest artifact is missing: {binary}")
    return binary, manifest


def measure_startup(binary: Path, args: list[str]) -> float:
    samples = []
    for _ in range(ITERATIONS):
        start = time.perf_counter()
        result = subprocess.run(
            [str(binary), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        elapsed = time.perf_counter() - start
        if result.returncode != 0:
            raise RuntimeError(
                f"artifact invocation failed: {binary}\n"
                f"stdout={result.stdout}\nstderr={result.stderr}"
            )
        json.loads(result.stdout)
        samples.append(elapsed)
    return statistics.mean(samples) * 1000.0


def rounded_budget(size: int) -> int:
    kib_rounded = math.ceil(size / 1024) * 1024
    return math.ceil((kib_rounded * 1.10) / 1024) * 1024


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--discover", action="store_true",
        help="print measured candidates and proposed budgets without enforcing pins",
    )
    parser.add_argument(
        "--enforce", action="store_true",
        help="fail when measured optimized artifacts exceed the pinned byte budgets",
    )
    args = parser.parse_args()
    if args.discover == args.enforce:
        parser.error("choose exactly one of --discover or --enforce")

    results = {}
    with tempfile.TemporaryDirectory(prefix="shera-b8-budget-") as temporary:
        temp_root = Path(temporary)
        signing_key = make_key(temp_root)
        for name, fixture in FIXTURES.items():
            baseline, _ = build_fixture(
                name, "native", temp_root / f"{name}-baseline",
                temp_root, profile="baseline", signing_key=signing_key,
            )
            baseline_startup = measure_startup(baseline, fixture["args"])
            candidates = {}
            for level in ("2", "s"):
                binary, manifest = build_fixture(
                    name, "native", temp_root / f"{name}-O{level}",
                    temp_root, opt_level=level, profile="optimized",
                    signing_key=signing_key,
                )
                candidates[level] = {
                    "path": binary,
                    "size": binary.stat().st_size,
                    "startup_ms": measure_startup(binary, fixture["args"]),
                    "flags": manifest["flags"],
                    "post_link": manifest.get("post_link", []),
                }
            results[name] = {
                "baseline_bytes": baseline.stat().st_size,
                "baseline_startup_ms": baseline_startup,
                "candidates": {
                    level: {key: value for key, value in item.items() if key != "path"}
                    for level, item in candidates.items()
                },
            }

        total_o2 = sum(results[name]["candidates"]["2"]["size"] for name in FIXTURES)
        total_os = sum(results[name]["candidates"]["s"]["size"] for name in FIXTURES)
        mean_o2 = statistics.mean(results[name]["candidates"]["2"]["startup_ms"] for name in FIXTURES)
        mean_os = statistics.mean(results[name]["candidates"]["s"]["startup_ms"] for name in FIXTURES)
        selected = "s" if total_os < total_o2 and mean_os <= mean_o2 * 1.10 else "2"
        results["selection"] = {
            "opt_level": selected,
            "reason": (
                f"aggregate bytes -Os={total_os}, -O2={total_o2}; "
                f"mean startup ms -Os={mean_os:.6f}, -O2={mean_o2:.6f}; "
                "select -Os only when smaller and no more than 10% slower"
            ),
        }

        for name, fixture in FIXTURES.items():
            after, _ = build_fixture(
                name, "native", temp_root / f"{name}-selected",
                temp_root, opt_level=selected, profile="optimized",
                signing_key=signing_key,
            )
            wasm, wasm_manifest = build_fixture(
                name, "wasm32", temp_root / f"{name}-wasm",
                temp_root, opt_level="2", profile="optimized",
                signing_key=signing_key,
            )
            results[name]["after_bytes"] = after.stat().st_size
            results[name]["after_startup_ms"] = measure_startup(after, fixture["args"])
            results[name]["wasm_bytes"] = wasm.stat().st_size
            results[name]["wasm_flags"] = wasm_manifest["flags"]

    budgets = {
        f"{name}.exe": rounded_budget(results[name]["after_bytes"])
        for name in FIXTURES
    }
    budgets.update({
        f"{name}.wasm": rounded_budget(results[name]["wasm_bytes"])
        for name in FIXTURES
    })
    results["proposed_budgets_bytes"] = budgets

    for name in FIXTURES:
        item = results[name]
        print(
            f"B8_METRIC {name} "
            f"exe_before_bytes={item['baseline_bytes']} "
            f"exe_after_bytes={item['after_bytes']} "
            f"exe_delta_bytes={item['after_bytes'] - item['baseline_bytes']} "
            f"startup_before_ms={item['baseline_startup_ms']:.6f} "
            f"startup_after_ms={item['after_startup_ms']:.6f} "
            f"wasm_bytes={item['wasm_bytes']}"
        )
        for level in ("2", "s"):
            candidate = item["candidates"][level]
            print(
                f"B8_CANDIDATE {name} -O{level} "
                f"bytes={candidate['size']} startup_ms={candidate['startup_ms']:.6f} "
                f"flags={json.dumps(candidate['flags'])} "
                f"post_link={json.dumps(candidate['post_link'])}"
            )
    print(f"B8_SELECTED_OPT_LEVEL={selected}")
    print(f"B8_HARD_BUDGETS_BYTES={json.dumps(budgets, sort_keys=True)}")
    print("B8_METRICS_JSON=" + json.dumps(results, sort_keys=True))

    if args.enforce:
        if selected != "2":
            print("B8 budget pin expects -O2; measured selection changed", flush=True)
            return 1
        failures = []
        for name in FIXTURES:
            measured = {
                f"{name}.exe": results[name]["after_bytes"],
                f"{name}.wasm": results[name]["wasm_bytes"],
            }
            for key, size in measured.items():
                budget = PINNED_BUDGETS[key]
                if budget <= 0 or size > budget:
                    failures.append(f"{key}: {size} bytes > pinned budget {budget}")
        if failures:
            print("B8 ARTIFACT BUDGET: FAIL")
            for failure in failures:
                print(failure)
            return 1
        print("B8 ARTIFACT BUDGET: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
