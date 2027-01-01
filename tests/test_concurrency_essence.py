from __future__ import annotations

import json
import unittest

from src.cache.essence import canonical_act, essence_hash
from src.parser.parser import parse


class ConcurrencyEssenceTests(unittest.TestCase):
    def test_channel_payload_type_is_bound_into_act_essence(self):
        source = """realm tests.essence_channel
act make_queue [] give Bool {
    hold queue ~ channel<Int32> = channel<Int32>
    give false
}
"""
        int32_act = parse(source).acts[0]
        int64_act = parse(source.replace("channel<Int32>", "channel<Int64>")).acts[0]

        self.assertNotEqual(essence_hash(int32_act), essence_hash(int64_act))

    def test_spawn_and_await_cancellation_are_canonical_json(self):
        source = """realm tests.essence_lifecycle
act lifecycle [] give Bool {
    hold queue ~ channel<Int32> = channel<Int32>
    spawn[worker] move[item] {
        give false
    }
    await receive[queue] on_cancel {
        give false
    }
    give true
}
"""
        act = parse(source).acts[0]
        canonical = canonical_act(act)

        # Fingerprints must include the spawned realm, ownership transfer, body,
        # awaited operation, and cancellation handler without leaking AST objects.
        encoded = json.dumps(canonical, sort_keys=True)
        self.assertIn('"spawn"', encoded)
        self.assertIn('"worker"', encoded)
        self.assertIn('"moves"', encoded)
        self.assertIn('"await"', encoded)
        self.assertIn('"on_cancel"', encoded)
        self.assertIn('"receive"', encoded)


if __name__ == "__main__":
    unittest.main()
