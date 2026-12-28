"""Deterministic diagnostics and bounded iterative-repair orchestration for M2 v2.

This module exposes an injected model-call interface. It does not contact providers
or collect real model data during CI; callers must explicitly provide model_call.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

MAX_ATTEMPTS = 3
ARMS = ("shera", "baseline")


def _map_result_identifier(message: str, arm: str) -> str:
    """Map the result identifier between arms without changing surrounding logic."""
    source, target = ("result", "r") if arm == "baseline" else ("r", "result")
    out = []
    i = 0
    while i < len(message):
        if message.startswith(source, i):
            before = message[i - 1] if i else ""
            end = i + len(source)
            after = message[end] if end < len(message) else ""
            if not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_"):
                out.append(target)
                i = end
                continue
        out.append(message[i])
        i += 1
    return "".join(out)


def _find_counterexample(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        for key in ("counterexample", "model", "witness"):
            candidate = value.get(key)
            if isinstance(candidate, dict) and candidate:
                return candidate
        for child in value.values():
            found = _find_counterexample(child)
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for child in value:
            found = _find_counterexample(child)
            if found:
                return found
    return None


def _format_counterexample(counterexample: dict[str, Any]) -> str:
    return ", ".join(f"{key}={value}" for key, value in counterexample.items())


def generate_diagnostic(task_id: str, attempt_text: str,
                        scorer_result: dict[str, Any], arm: str = "shera",
                        attempt_number: int = 1) -> dict[str, Any]:
    """Return a stable diagnostic envelope with equivalent arm-specific identifiers."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm: {arm}")
    stage = str(scorer_result.get("stage") or scorer_result.get("failure_stage") or "UNKNOWN").upper()
    details = scorer_result.get("diagnostic", scorer_result.get("error", scorer_result.get("errors", "")))
    intent = scorer_result.get("intent")
    code = stage
    if stage == "PARSE":
        # Preserve the parser's own diagnostic verbatim; do not paraphrase it.
        observation = str(details)
        code = "PARSER_DIAGNOSTIC"
    elif stage in ("DSA", "VERIFY"):
        counterexample = _find_counterexample(details) or _find_counterexample(scorer_result)
        verdict = scorer_result.get("verdict")
        if counterexample:
            observation = f"BREACH: {_format_counterexample(counterexample)}. This counterexample violates the pact's vow."
            code = "DSA_BREACH"
        else:
            observation = f"DSA verification did not prove the pact (verdict={verdict or 'UNKNOWN'}). Details: {details}"
            code = "DSA_NOT_PROVEN"
    elif stage == "INTENT":
        reason = (intent or {}).get("reason", "INTENT_CHECK_FAILED")
        counterexample = (intent or {}).get("counterexample")
        if task_id == "inc8_safe":
            observation = (f"FAIL: pact must admit every Int8 x in [-128, 126], reject x=127, "
                           f"and entail result > x for every result satisfying the vows. Reason: {reason}.")
        elif task_id == "add8_safe":
            observation = ("FAIL: pact must constrain the mathematical result of x+27 to [-128, 127] "
                           "and entail result == x+27; bounding inputs alone is insufficient. "
                           f"Reason: {reason}.")
        else:
            observation = f"FAIL: task intent was not established. Reason: {reason}."
        if counterexample:
            observation += f" Counterexample: {_format_counterexample(counterexample)}."
        code = reason
    elif stage == "TYPECHECK":
        observation = f"TYPECHECK: {details}"
        code = "TYPECHECK_ERROR"
    elif stage == "MUTATION":
        observation = f"MUTATION: required score >= 0.8 and zero untestable mutants. Details: {details or scorer_result.get('mutation')}"
        code = "MUTATION_THRESHOLD"
    else:
        observation = str(details or scorer_result)
    observation = _map_result_identifier(observation, arm)
    return {
        "task_id": task_id,
        "attempt_number": attempt_number,
        "failed_stage": stage,
        "diagnostic_code": code,
        "semantic_observation": observation,
        "repair_request": (
            "Perbaiki hanya pact/contract berdasarkan diagnostik di atas. "
            "Jangan ubah body, signature, domain task, atau Natural Language Intent. "
            "Kembalikan hanya pact/contract lengkap."
        ),
    }


def render_diagnostic(diagnostic: dict[str, Any]) -> str:
    """Render the common envelope as a compact, model-readable repair message."""
    return (
        f"[{diagnostic['failed_stage']} / {diagnostic['diagnostic_code']}] "
        f"Task {diagnostic['task_id']}, attempt {diagnostic['attempt_number']}.\n"
        f"{diagnostic['semantic_observation']}\n"
        f"Perbaiki berdasarkan error ini: {diagnostic['repair_request']}"
    )


def run_task_repair_loop(*, task: dict[str, Any], provider: str, arm: str,
                         initial_prompt: str, model_call: Callable[[str], str],
                         output_dir: Path | str,
                         scorer_fn: Callable[[dict[str, Any], str, str], dict[str, Any]]):
    """Run at most 3 attempts, persist each raw response verbatim, stop on qualification."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm: {arm}")
    task_id = task["id"]
    destination = Path(output_dir) / provider / arm
    destination.mkdir(parents=True, exist_ok=True)
    prompt = initial_prompt
    attempts = []
    final = None
    for number in range(1, MAX_ATTEMPTS + 1):
        raw = model_call(prompt)
        if not isinstance(raw, str):
            raise TypeError("model_call must return the complete raw response as str")
        raw_path = destination / f"attempt_{number}.txt"
        raw_path.write_text(raw, encoding="utf-8", newline="")
        result = scorer_fn(task, raw, arm)
        row = {"attempt": number, "raw_path": str(raw_path), "score": result}
        attempts.append(row)
        final = result
        if result.get("qualified"):
            break
        if number < MAX_ATTEMPTS:
            diagnostic = generate_diagnostic(task_id, raw, result, arm=arm, attempt_number=number)
            prompt = initial_prompt + "\n\n" + render_diagnostic(diagnostic)
    status = "QUALIFIED" if final and final.get("qualified") else "FAILED"
    return {"task_id": task_id, "provider": provider, "arm": arm,
            "status": status, "attempt_count": len(attempts), "attempts": attempts,
            "final_score": final}


def run_repair_loop(*args, **kwargs):
    """Compatibility alias for the task-scoped bounded repair loop."""
    return run_task_repair_loop(*args, **kwargs)
