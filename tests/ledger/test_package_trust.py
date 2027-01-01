from __future__ import annotations

import base64
import unittest

from src.ledger.package_trust import TrustBudgetError, verify_package_trust


def make_manifest() -> dict:
    return {
        "schema_version": 1,
        "name": "acme.safe-math",
        "version": "1.2.3",
        "source_hash": "a" * 64,
        "mutation_score": 0.90,
        "mutation_unknown_count": 0,
        "obligations_summary": {
            "total": 3,
            "by_verdict": {"PROVEN": 3, "UNKNOWN": 0, "BREACH": 0, "NOT_RUN": 0},
            "realms": [{
                "realm": "acme.safe_math",
                "by_verdict": {"PROVEN": 3, "UNKNOWN": 0, "BREACH": 0, "NOT_RUN": 0},
            }],
        },
        "signature": {
            "algorithm": "Ed25519",
            "key_id": "b" * 64,
            "value": base64.b64encode(bytes(64)).decode("ascii"),
        },
    }


def make_policy() -> dict:
    return {
        "min_mutation_score": 0.80,
        "critical_realms": ["acme"],
        "allow_unknown": False,
    }


class PackageTrustTests(unittest.TestCase):
    def test_manifest_within_trust_budget_is_accepted(self):
        result = verify_package_trust(make_manifest(), make_policy())
        self.assertEqual(result["status"], "TRUSTED")
        self.assertEqual(result["name"], "acme.safe-math")

    def test_mutation_score_below_threshold_is_rejected(self):
        candidate = make_manifest()
        candidate["mutation_score"] = 0.79
        with self.assertRaisesRegex(TrustBudgetError, "below policy minimum"):
            verify_package_trust(candidate, make_policy())

    def test_unknown_in_critical_realm_is_rejected_by_default(self):
        candidate = make_manifest()
        counts = candidate["obligations_summary"]["by_verdict"]
        realm_counts = candidate["obligations_summary"]["realms"][0]["by_verdict"]
        counts["UNKNOWN"] = realm_counts["UNKNOWN"] = 1
        counts["PROVEN"] = realm_counts["PROVEN"] = 2
        with self.assertRaisesRegex(TrustBudgetError, "UNKNOWN obligations in critical realm"):
            verify_package_trust(candidate, make_policy())

    def test_unknown_in_critical_realm_can_only_pass_when_explicitly_allowed(self):
        candidate = make_manifest()
        counts = candidate["obligations_summary"]["by_verdict"]
        realm_counts = candidate["obligations_summary"]["realms"][0]["by_verdict"]
        counts["UNKNOWN"] = realm_counts["UNKNOWN"] = 1
        counts["PROVEN"] = realm_counts["PROVEN"] = 2
        result = verify_package_trust(candidate, {**make_policy(), "allow_unknown": True})
        self.assertEqual(result["critical_unknown_realms"], ["acme.safe_math"])

    def test_unknown_in_noncritical_realm_does_not_trigger_critical_gate(self):
        candidate = make_manifest()
        candidate["obligations_summary"]["by_verdict"]["UNKNOWN"] = 1
        candidate["obligations_summary"]["by_verdict"]["PROVEN"] = 2
        candidate["obligations_summary"]["realms"][0]["realm"] = "examples.experimental"
        candidate["obligations_summary"]["realms"][0]["by_verdict"]["UNKNOWN"] = 1
        candidate["obligations_summary"]["realms"][0]["by_verdict"]["PROVEN"] = 2
        result = verify_package_trust(candidate, make_policy())
        self.assertEqual(result["critical_unknown_realms"], [])

    def test_breach_and_not_run_in_critical_realm_are_rejected(self):
        candidate = make_manifest()
        counts = candidate["obligations_summary"]["by_verdict"]
        realm_counts = candidate["obligations_summary"]["realms"][0]["by_verdict"]
        counts["BREACH"] = realm_counts["BREACH"] = 1
        counts["PROVEN"] = realm_counts["PROVEN"] = 2
        with self.assertRaisesRegex(TrustBudgetError, "BREACH"):
            verify_package_trust(candidate, make_policy())

        candidate = make_manifest()
        counts = candidate["obligations_summary"]["by_verdict"]
        realm_counts = candidate["obligations_summary"]["realms"][0]["by_verdict"]
        counts["NOT_RUN"] = realm_counts["NOT_RUN"] = 1
        counts["PROVEN"] = realm_counts["PROVEN"] = 2
        with self.assertRaisesRegex(TrustBudgetError, "NOT_RUN"):
            verify_package_trust(candidate, make_policy())

    def test_unknown_mutation_budget_is_enforced_when_policy_sets_a_cap(self):
        candidate = make_manifest()
        candidate["mutation_unknown_count"] = 2
        with self.assertRaisesRegex(TrustBudgetError, "mutation_unknown_count"):
            verify_package_trust(candidate, {**make_policy(), "max_mutation_unknown_count": 1})

    def test_inconsistent_aggregate_summary_is_rejected(self):
        candidate = make_manifest()
        candidate["obligations_summary"]["total"] = 4
        with self.assertRaisesRegex(TrustBudgetError, "does not equal"):
            verify_package_trust(candidate, make_policy())

    def test_noncanonical_ed25519_signature_envelope_is_rejected(self):
        candidate = make_manifest()
        candidate["signature"]["algorithm"] = "RSA"
        with self.assertRaisesRegex(TrustBudgetError, "Ed25519"):
            verify_package_trust(candidate, make_policy())


if __name__ == "__main__":
    unittest.main()
