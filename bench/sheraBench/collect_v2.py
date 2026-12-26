"""Create deterministic, model-neutral prompts for an independent SheraBench M2 v2 run."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from . import score_v2

HERE = Path(__file__).resolve().parent
TEMPLATE_PATH = HERE / "prompt_template_v2.txt"


def build_packet() -> dict:
    template_bytes = TEMPLATE_PATH.read_bytes()
    template = template_bytes.decode("utf-8")
    template_digest = hashlib.sha256(template_bytes).hexdigest()
    task_digest = score_v2.task_set_sha256()
    prompts = []
    for task in score_v2.TASKS:
        prompt = template.replace("{task_id}", task["id"])
        prompt = prompt.replace("{task_set_sha256}", task_digest)
        prompt = prompt.replace("{task}", task["task"])
        prompts.append({
            "task_id": task["id"],
            "prompt": prompt,
            # Hash the exact rendered bytes sent to the provider, not the template.
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        })
    return {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": task_digest,
        "prompt_template_sha256": template_digest,
        "task_count": len(prompts),
        "prompts": prompts,
        "collection_rules": {
            "independent_sessions": True,
            "same_prompt_for_each_provider": True,
            "preserve_complete_raw_responses": True,
            "include_failures_in_denominator": True,
            "do_not_share_other_model_outputs": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("m2-v2-collection-packet.json"))
    args = parser.parse_args()
    packet = build_packet()
    args.output.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "task_count": packet["task_count"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
