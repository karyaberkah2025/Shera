#!/usr/bin/env python3
"""Collect authentic Shera M2 v2 model responses through provider APIs.

No fixture, fallback, or synthetic response path exists. Every saved attempt is
the exact text returned by the provider SDK/API response content.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bench.m2.v2.collector import MAX_ATTEMPTS, generate_diagnostic, render_diagnostic
from bench.m2.v2.scorer import score_raw_contract
from bench.sheraBench import official_m2

ROOT = Path(__file__).resolve().parents[3]
PROMPT_DIR = ROOT / "bench/m2/v2/prompts"
RAW_DIR = ROOT / "bench/m2/v2/raw"
MANIFEST_PATH = ROOT / "bench/m2/v2/collection_manifest.json"

PROVIDERS = ("anthropic", "google", "deepseek", "xai", "alibaba")
ARMS = ("shera", "baseline")
INTENTS = {
    "max2": "The returned value must be the maximum of a and b, and must equal one of the two inputs.",
    "min2": "The returned value must be the minimum of a and b, and must equal one of the two inputs.",
    "absx": "The returned value must be the absolute value of x and must be non-negative.",
    "clamp10": "The returned value must be within [0, 10], equal 0 below 0, equal 10 above 10, and equal x inside the interval.",
    "inc8_safe": "Accept exactly Int8 inputs x < 127. For every accepted input, the returned Int8 value must be strictly greater than x. Reject x = 127; wrapping to -128 is not safe increment.",
    "diskon": "Accept non-negative x. Return x when x <= 1000; otherwise return x - 100. The result must remain between zero and x.",
    "fee": "Accept non-negative x. Return 0 when x >= 500 and 25 when x < 500.",
    "signx": "Return 1 for positive x, -1 for negative x, and 0 for zero.",
    "pick100": "Return the greater of x and 100.",
    "add8_safe": "For every accepted Int8 input, compute mathematical x + 27 without Int8 overflow; the returned Int8 value must equal that mathematical sum. Exclude any input for which the mathematical sum is outside [-128, 127].",
}
ENV = {
    "anthropic": ("ANTHROPIC_API_KEY", "SHERA_M2_V2_ANTHROPIC_MODEL"),
    "google": ("GOOGLE_API_KEY", "SHERA_M2_V2_GOOGLE_MODEL"),
    "deepseek": ("DEEPSEEK_API_KEY", "SHERA_M2_V2_DEEPSEEK_MODEL"),
    "xai": ("XAI_API_KEY", "SHERA_M2_V2_XAI_MODEL"),
    "alibaba": ("DASHSCOPE_API_KEY", "SHERA_M2_V2_ALIBABA_MODEL"),
}

def http_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Provider HTTP {exc.code}: {detail[:2000]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Provider connection failed: {exc.reason}") from exc

def provider_text(provider: str, prompt: str) -> str:
    key_name, model_name = ENV[provider]
    api_key, model = os.environ.get(key_name), os.environ.get(model_name)
    if not api_key:
        raise RuntimeError(f"Missing required environment variable {key_name}")
    if not model:
        raise RuntimeError(f"Missing required environment variable {model_name}; set the exact model ID used")
    if provider == "anthropic":
        url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        data = http_json(url, {
            "x-api-key": api_key, "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }, {"model": model, "max_tokens": 4096, "temperature": 0, "messages": [{"role": "user", "content": prompt}]})
        blocks = data.get("content", [])
        content = "".join(part.get("text", "") for part in blocks if part.get("type") == "text")
    elif provider == "google":
        base = os.environ.get("GOOGLE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        url = f"{base}/models/{urllib.parse.quote(model, safe='')}:generateContent?key={urllib.parse.quote(api_key)}"
        data = http_json(url, {"content-type": "application/json"}, {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0},
        })
        candidates = data.get("candidates", [])
        content = "".join(part.get("text", "") for part in candidates[0].get("content", {}).get("parts", [])) if candidates else ""
    else:
        defaults = {
            "deepseek": "https://api.deepseek.com/v1",
            "xai": "https://api.x.ai/v1",
            "alibaba": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        }
        base = os.environ.get(f"{provider.upper()}_BASE_URL", defaults[provider]).rstrip("/")
        data = http_json(base + "/chat/completions", {
            "authorization": f"Bearer {api_key}", "content-type": "application/json",
        }, {"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt}]})
        choices = data.get("choices", [])
        message = choices[0].get("message", {}) if choices else {}
        content_value = message.get("content", "")
        if isinstance(content_value, str):
            content = content_value
        elif isinstance(content_value, list):
            content = "".join(part.get("text", "") for part in content_value if isinstance(part, dict))
        else:
            content = ""
    if not isinstance(content, str) or content == "":
        raise RuntimeError(f"{provider} returned no text content; no attempt file was written")
    return content

def render_prompt(template: str, task: dict[str, Any]) -> str:
    signature = ", ".join(f"{p['name']}: {p['type']}" for p in task["params"])
    signature += f" -> {task['return']}"
    replacements = {
        "{{TASK_ID}}": task["id"],
        "{{SIGNATURE}}": signature,
        "{{BODY}}": task["body"],
        "{{NATURAL_LANGUAGE_INTENT}}": INTENTS[task["id"]],
        "{{DIAGNOSTIC_FEEDBACK}}": "",
    }
    for marker, value in replacements.items():
        template = template.replace(marker, value)
    unresolved = [marker for marker in ("{{TASK_ID}}", "{{SIGNATURE}}", "{{BODY}}",
                  "{{NATURAL_LANGUAGE_INTENT}}", "{{DIAGNOSTIC_FEEDBACK}}") if marker in template]
    if unresolved:
        raise ValueError(f"Unresolved prompt placeholders: {unresolved}")
    return template

def append_diagnostic(initial_prompt: str, task_id: str, raw: str,
                      score: dict[str, Any], arm: str, attempt: int) -> str:
    diagnostic = generate_diagnostic(task_id, raw, score, arm=arm, attempt_number=attempt)
    return initial_prompt + "\n\n" + render_diagnostic(diagnostic)

def collect_one(provider: str, model: str, arm: str, task: dict[str, Any],
                template: str, raw_root: Path, resume: bool) -> dict[str, Any]:
    target = raw_root / provider / arm
    target.mkdir(parents=True, exist_ok=True)
    existing = [target / f"attempt_{i}.txt" for i in range(1, MAX_ATTEMPTS + 1)]
    present = [i for i, path in enumerate(existing, 1) if path.exists()]
    if present and not resume:
        raise FileExistsError(f"{target} already contains attempt files; use --resume (never overwrite raw evidence)")
    if present and present != list(range(1, max(present) + 1)):
        raise ValueError(f"Non-contiguous attempt archive in {target}: {present}")
    prompt = render_prompt(template, task)
    attempts: list[dict[str, Any]] = []
    final_score = None
    start = 1
    if present:
        for number in present:
            raw = existing[number - 1].read_text(encoding="utf-8")
            result = score_raw_contract(task, raw, arm)
            attempts.append({"attempt": number, "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                             "qualified": bool(result.get("qualified")), "stage": result.get("stage")})
            final_score = result
            if result.get("qualified"):
                return {"provider": provider, "model": model, "arm": arm, "task_id": task["id"],
                        "status": "QUALIFIED", "attempt_count": number, "attempts": attempts}
            if number < MAX_ATTEMPTS:
                prompt = append_diagnostic(prompt, task["id"], raw, result, arm, number)
        start = max(present) + 1
    for number in range(start, MAX_ATTEMPTS + 1):
        raw = provider_text(provider, prompt)
        path = target / f"attempt_{number}.txt"
        # Exclusive creation prevents accidental replacement of immutable raw evidence.
        with path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(raw)
        result = score_raw_contract(task, raw, arm)
        attempts.append({"attempt": number, "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                         "qualified": bool(result.get("qualified")), "stage": result.get("stage")})
        final_score = result
        print(f"{provider}/{arm}/{task['id']} attempt {number}: "
              f"{'QUALIFIED' if result.get('qualified') else 'NOT_QUALIFIED'} "
              f"stage={result.get('stage')} sha256={attempts[-1]['sha256']}", flush=True)
        if result.get("qualified"):
            break
        if number < MAX_ATTEMPTS:
            prompt = append_diagnostic(render_prompt(template, task), task["id"], raw, result, arm, number)
    return {"provider": provider, "model": model, "arm": arm, "task_id": task["id"],
            "status": "QUALIFIED" if final_score and final_score.get("qualified") else "FAILED",
            "attempt_count": len(attempts), "attempts": attempts}

def main() -> int:
    parser = argparse.ArgumentParser(description="Collect authentic M2 v2 responses from five provider APIs.")
    parser.add_argument("--provider", choices=PROVIDERS, action="append",
                        help="Limit to one or more providers; default: all five.")
    parser.add_argument("--arm", choices=ARMS, action="append",
                        help="Limit to one or both arms; default: Shera and baseline.")
    parser.add_argument("--output-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    parser.add_argument("--resume", action="store_true",
                        help="Rescore contiguous archived attempts and continue without overwriting them.")
    args = parser.parse_args()
    providers = tuple(dict.fromkeys(args.provider or PROVIDERS))
    arms = tuple(dict.fromkeys(args.arm or ARMS))
    pack, _, task_hash = official_m2.load_pack()
    tasks = pack["tasks"]
    templates = {arm: (PROMPT_DIR / f"{arm}.txt").read_text(encoding="utf-8") for arm in ARMS}
    # Validate credentials/model IDs before starting any partial collection.
    for provider in providers:
        key_name, model_name = ENV[provider]
        if not os.environ.get(key_name) or not os.environ.get(model_name):
            parser.error(f"{provider} requires both {key_name} and {model_name}")
    results = []
    for provider in providers:
        model = os.environ[ENV[provider][1]]
        for arm in arms:
            for task in tasks:
                results.append(collect_one(provider, model, arm, task, templates[arm],
                                           args.output_dir, args.resume))
    manifest = {
        "protocol": "shera-m2-iterative-repair-v2.0",
        "task_pack_sha256": task_hash,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "providers": [{"provider": p, "model": os.environ[ENV[p][1]]} for p in providers],
        "arms": list(arms),
        "combination_count": len(results),
        "qualified_combinations": sum(row["status"] == "QUALIFIED" for row in results),
        "failed_combinations": sum(row["status"] == "FAILED" for row in results),
        "results": results,
        "raw_files": [],
    }
    for path in sorted(args.output_dir.glob("*/*/attempt_*.txt")):
        raw = path.read_bytes()
        manifest["raw_files"].append({
            "path": path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
        })
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("protocol", "combination_count",
          "qualified_combinations", "failed_combinations", "raw_files")}, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, FileExistsError, ValueError) as exc:
        print(f"COLLECTION STOPPED: {exc}", file=sys.stderr)
        raise SystemExit(2)
