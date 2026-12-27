"""Generate the separate grammar-informed prompt packet paired to M2 v2 tasks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from . import score_v2

HERE = Path(__file__).resolve().parent
TEMPLATE_PATH = HERE / "prompt_template_grammar_informed_v1.txt"
REFERENCE_PATH = HERE / "grammar_reference_m2_v1.md"
PROTOCOL_VERSION = "sherabench-m2-grammar-informed-v1"


def build_packet() -> dict:
    template_bytes = TEMPLATE_PATH.read_bytes()
    reference_bytes = REFERENCE_PATH.read_bytes()
    template = template_bytes.decode("utf-8")
    reference = reference_bytes.decode("utf-8")
    template_digest = hashlib.sha256(template_bytes).hexdigest()
    reference_digest = hashlib.sha256(reference_bytes).hexdigest()
    task_digest = score_v2.task_set_sha256()

    prompts = []
    for task in score_v2.TASKS:
        prompt = template.replace("{task_id}", task["id"])
        prompt = prompt.replace("{task_set_sha256}", task_digest)
        prompt = prompt.replace("{grammar_reference_sha256}", reference_digest)
        prompt = prompt.replace("{grammar_reference}", reference)
        prompt = prompt.replace("{task}", task["task"])
        prompts.append({
            "task_id": task["id"],
            "prompt": prompt,
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        })

    return {
        "protocol_version": PROTOCOL_VERSION,
        "paired_zero_shot_protocol": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": task_digest,
        "prompt_template_sha256": template_digest,
        "grammar_reference_sha256": reference_digest,
        "task_count": len(prompts),
        "prompts": prompts,
        "comparison_rules": {
            "zero_shot_baseline": "The latest 20 owner-supplied zero-shot responses are frozen and never rewritten.",
            "same_task_set": True,
            "same_five_provider_families": ["xai", "deepseek", "alibaba", "anthropic", "google"],
            "same_model_versions_required_for_paired_analysis": True,
            "fresh_session_per_provider_and_task": True,
            "do_not_show_zero_shot_outputs_to_models": True,
            "do_not_merge_prompt_conditions_or_denominators": True,
        },
        "evidence_rules": {
            "preserve_complete_raw_responses": True,
            "preserve_model_and_exact_version": True,
            "record_task_session_id": True,
            "record_task_collected_at_with_timezone": True,
            "record_prompt_sha256_per_task": True,
            "retain_parse_and_verification_failures": True,
        },
        "interpretation": (
            "This is a separate prompt-condition diagnostic using the identical task set and scoring engine. "
            "It is not an official M2 v2 evidence bundle and does not change M2/G4 status."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("m2-grammar-informed-v1-prompt-packet.json"))
    args = parser.parse_args()
    packet = build_packet()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "GRAMMAR_INFORMED_PACKET_READY",
        "output": str(args.output),
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
        "task_count": packet["task_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
