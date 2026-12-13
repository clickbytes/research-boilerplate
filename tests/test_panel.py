"""Offline unit tests with synthetic records and mocked compatible endpoint calls."""

import unittest
from unittest.mock import MagicMock
from unittest.mock import patch

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import panel as P


FLAGS = {"agents": {"delegation": True, "independent_review": True, "track_costs": True}}


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.records = {
            "C-0001": {
                "id": "C-0001",
                "kind": "claim",
                "fields": {"title": "Synthetic", "sources": ["S-0001"]},
                "body": "Synthetic claim.",
            },
            "S-0001": {
                "id": "S-0001",
                "kind": "source",
                "fields": {"title": "Synthetic source", "reading_level": "abstract"},
                "body": "Synthetic abstract only.",
            },
        }

    def test_no_remote_attempt_is_not_a_success(self):
        with patch.object(P.R, "load_all", return_value=self.records), patch.object(
                P.settings, "load", return_value=FLAGS), patch.object(Path, "write_text"):
            self.assertEqual(P.main(["review", "C-0001", "--remote", "--endpoint", "https://example.invalid"]), 1)
        for rate in ("nan", "-1", "inf"):
            with self.assertRaises(ValueError):
                P._parse_prices([f"model={rate},1"])

    def test_panel_rejects_another_project_root(self):
        with self.assertRaisesRegex(ValueError, "checkout"):
            P.load_evidence(["C-0001"], root=Path(P.R.ROOT).parent)

    def test_blind_role_prompts_share_only_same_snapshot(self):
        with (
            patch.object(P.R, "load_all", return_value=self.records),
            patch.object(P.settings, "load", return_value=FLAGS),
        ):
            plan = P.build_session(
                ["C-0001", "S-0001"],
                models={"researcher": "large-a", "reviewer": "large-b"},
                roles=("researcher", "reviewer"),
            )
        self.assertNotEqual(plan["roles"][0]["model"], plan["roles"][1]["model"])
        self.assertEqual(plan["roles"][0]["input_fingerprint"], plan["roles"][1]["input_fingerprint"])
        self.assertIn("reading_level", plan["roles"][0]["prompt"])
        self.assertNotIn("other role output", plan["roles"][1]["prompt"])

    def test_exact_citation_ids_flag_unknown(self):
        audit = P.audit_citations("HYPOTHESIS: See C-0001 and Q-9999.", ["C-0001"])
        self.assertEqual(audit["cited_ids"], ["C-0001", "Q-9999"])
        self.assertEqual(audit["unknown_ids"], ["Q-9999"])

    def test_mocked_review_tracks_success_failure_and_cost(self):
        with patch.object(P.settings, "load", return_value=FLAGS):
            plan = {
                "allowed_ids": ["C-0001"],
                "roles": [
                    {"role": "researcher", "model": "small", "prompt": "evidence C-0001"},
                    {"role": "reviewer", "model": "large", "prompt": "blind evidence C-0001"},
                ],
            }

            def fake(endpoint, model, prompt, **kwargs):
                if model == "large":
                    raise TimeoutError("synthetic timeout")
                return {
                    "text": "HYPOTHESIS: C-0001 supports review.",
                    "input_tokens": 9,
                    "output_tokens": 5,
                    "total_tokens": 14,
                }

            receipt = P.run_review(
                plan,
                endpoint="http://fixture.invalid",
                transport=fake,
                prices={"small": (1, 2), "large": (3, 4)},
            )
        self.assertEqual(receipt["attempts"][0]["classification"], "hypothesis")
        self.assertEqual(receipt["attempts"][0]["citations"]["unknown_ids"], [])
        self.assertEqual(receipt["attempts"][1]["status"], "failed")
        self.assertEqual(receipt["attempts"][1]["cost_status"], "failed-call input estimate")
        self.assertEqual(receipt["manual_acceptance"], "pending")
        self.assertEqual(receipt["totals"]["attempts"], 2)

    def test_shared_researcher_reviewer_model_is_rejected(self):
        with (
            patch.object(P.R, "load_all", return_value=self.records),
            patch.object(P.settings, "load", return_value=FLAGS),
        ):
            with self.assertRaises(ValueError):
                P.build_session(
                    ["C-0001"],
                    models={"researcher": "same", "reviewer": "same"},
                    roles=("researcher", "reviewer"),
                )

    def test_settings_flag_can_disable_delegation(self):
        flags = {"agents": {"delegation": False, "independent_review": True, "track_costs": True}}
        with patch.object(P.settings, "load", return_value=flags):
            with self.assertRaisesRegex(ValueError, "delegation is disabled"):
                P.build_session(["C-0001"], roles=("reviewer",))

    def test_receipt_acceptance_rejects_dry_run_and_unknown_citations(self):
        with self.assertRaisesRegex(ValueError, "remote panel"):
            P.accept_receipt({"schema": "researchgraph-panel-plan/1"}, "reviewed")
        receipt = {
            "schema": "researchgraph-panel-receipt/1",
            "remote_enabled_by_explicit_request": True,
            "manual_acceptance": "pending",
            "attempts": [{"status": "completed", "citations": {"unknown_ids": ["Q-9999"]}}],
        }
        with self.assertRaisesRegex(ValueError, "outside"):
            P.accept_receipt(receipt, "reviewed")

    def test_over_budget_success_is_marked_for_nonzero_cli_result(self):
        with patch.object(P.settings, "load", return_value=FLAGS):
            plan = {
                "allowed_ids": ["C-0001"],
                "roles": [{"role": "researcher", "model": "priced", "prompt": "evidence"}],
            }
            result = P.run_review(
                plan,
                endpoint="http://fixture.invalid",
                transport=lambda *a, **k: {
                    "text": "HYPOTHESIS C-0001",
                    "input_tokens": 100000,
                    "output_tokens": 10,
                },
                prices={"priced": (100, 100)},
                max_cost=0.3,
            )
        self.assertTrue(result["limits"]["cost_overrun"])

    def test_compatible_endpoint_gets_no_api_key_unless_supplied(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"choices": [{"message": {"content": "ok"}}]}'
        with patch.object(P.urllib.request, "urlopen", return_value=response) as open_url:
            P.compatible_call("http://localhost:9000/v1", "fixture", "prompt")
        request = open_url.call_args.args[0]
        self.assertIsNone(request.get_header("Authorization"))


if __name__ == "__main__":
    unittest.main()
