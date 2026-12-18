import os
import sys
import json
import shutil
import tempfile
import types
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["MEDALERT_KNOWLEDGE_PATH"] = str(ROOT / "tests" / "fixtures" / "knowledge.json")
os.environ["MEDALERT_PIPELINE_DATA"] = str(ROOT / "tests" / "fixtures")
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)
sys.path.insert(0, str(ROOT))

import app
import release_check
import evaluate_reviews
from pipeline_data import PipelineData


class MedAlertTests(unittest.TestCase):
    def test_signal_view_exposes_explicit_last_post_date(self):
        signal = app.REPO.signals[0]
        self.assertEqual(signal["last_post_date"], signal["week"])

    def test_review_metrics_use_episode_ids_and_do_not_deflate_partial_reviews(self):
        candidates = [{"episode_id": f"EP-{index}"} for index in range(1, 15)]
        reviews = {
            "EP-1": {"status": "Confirmed signal"},
            "EP-2": {"status": "Confirmed signal"},
            "EP-3": {"status": "Not a signal"},
        }
        metrics = evaluate_reviews.calculate_metrics(candidates, reviews)
        self.assertEqual(metrics["effective_k_at_25"], 14)
        self.assertAlmostEqual(metrics["precision_among_decided_at_10"], 2 / 3)
        self.assertIsNone(metrics["precision_at_10"])

    def test_blank_exclusion_rows_are_ignored(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in (
                "candidate_signals.csv", "episode_evidence.csv",
                "cluster_summary.csv", "clustering_metrics.json",
                "curation_exclusions.csv",
            ):
                shutil.copy2(ROOT / "tests" / "fixtures" / name, directory / name)
            with (directory / "curation_exclusions.csv").open("a", encoding="utf-8") as handle:
                handle.write("\n,,,,,,")
            old_pipeline = os.environ.get("MEDALERT_PIPELINE_DATA")
            try:
                os.environ["MEDALERT_PIPELINE_DATA"] = str(directory)
                pipeline = PipelineData(ROOT, directory / "knowledge.json", app.REPO.knowledge)
            finally:
                if old_pipeline is None:
                    os.environ.pop("MEDALERT_PIPELINE_DATA", None)
                else:
                    os.environ["MEDALERT_PIPELINE_DATA"] = old_pipeline
            self.assertTrue(all(row["record_id"] and row["reason"] for row in pipeline.exclusions))
            self.assertTrue(any("blank record_id" in warning for warning in pipeline.warnings))

    def test_validated_summary_is_loaded(self):
        self.assertEqual(app.REPO.summary["source_records"], 9788)
        self.assertEqual(app.REPO.summary["surfaced_signals"], 2)
        self.assertEqual(app.REPO.summary["evidence_records"], 3)
        self.assertEqual(len(app.REPO.signals), 2)
        self.assertEqual(app.REPO.summary["candidate_episodes"], 2)
        self.assertEqual(app.REPO.summary["candidate_evidence_records"], 3)
        self.assertEqual(app.REPO.summary["semantic_clusters"], 2)

    def test_zero_surfaced_signals_is_a_valid_result(self):
        old_knowledge = os.environ.get("MEDALERT_KNOWLEDGE_PATH")
        old_pipeline = os.environ.get("MEDALERT_PIPELINE_DATA")
        try:
            with tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                empty_package = {
                    "package_type": "medalert_grounded_signal_knowledge",
                    "snapshot": {"surfaced_evidence_records": 0, "curation_excluded_records": 0},
                    "signals": [],
                }
                (directory / "knowledge.json").write_text(json.dumps(empty_package), encoding="utf-8")
                for name in ("candidate_signals.csv", "episode_evidence.csv"):
                    shutil.copy2(ROOT / "tests" / "fixtures" / name, directory / name)
                os.environ["MEDALERT_KNOWLEDGE_PATH"] = str(directory / "knowledge.json")
                os.environ["MEDALERT_PIPELINE_DATA"] = str(directory)
                repository = app.Repository()
                self.assertEqual(repository.load_error, "")
                self.assertEqual(repository.summary["surfaced_signals"], 0)
                self.assertEqual(repository.summary["candidate_episodes"], 2)
        finally:
            if old_knowledge is None:
                os.environ.pop("MEDALERT_KNOWLEDGE_PATH", None)
            else:
                os.environ["MEDALERT_KNOWLEDGE_PATH"] = old_knowledge
            if old_pipeline is None:
                os.environ.pop("MEDALERT_PIPELINE_DATA", None)
            else:
                os.environ["MEDALERT_PIPELINE_DATA"] = old_pipeline

    def test_nested_score_components_are_validated_as_numeric_leaves(self):
        errors = []
        release_check.validate_score_tree(
            {
                "growth_score": 0.75,
                "recency_score": 0.525788,
                "nested": {"source_diversity_score": 1.0},
            },
            "emergence_components",
            errors,
            "SIG-TEST",
        )
        self.assertEqual(errors, [])

    def test_invalid_nested_score_leaf_is_reported(self):
        errors = []
        release_check.validate_score_tree(
            {"growth_score": 1.2},
            "emergence_components",
            errors,
            "SIG-TEST",
        )
        self.assertEqual(len(errors), 1)
        self.assertIn("emergence_components.growth_score", errors[0])

    def test_signal_detail_has_evidence_and_trend(self):
        signal = app.REPO.signals[0]
        detail = app.REPO.detail(signal["signal_id"])
        self.assertTrue(detail["evidence"])
        self.assertTrue(detail["trend"])
        self.assertIn("interpretation", detail)

    def test_facets_match_final_signals(self):
        facets = app.REPO.facets()
        self.assertIn("languages", facets)
        self.assertIn("topics", facets)
        self.assertEqual({row["value"] for row in facets["states"]}, {"Emerging", "Watchlist"})

    def test_chat_status_reports_fallback(self):
        status = app.REPO.chat_status()
        self.assertFalse(status["gemini_configured"])
        self.assertTrue(status["fallback_available"])
        self.assertTrue(status["knowledge_loaded"])
        self.assertTrue(status["candidate_data_loaded"])

    def test_candidate_queue_and_audit_are_loaded(self):
        candidates = app.REPO.list_candidates({})
        self.assertEqual(len(candidates), 2)
        detail = app.REPO.candidate_detail("EP-LANTUS")
        self.assertEqual(len(detail["evidence"]), 2)
        self.assertEqual(detail["decision_state"], "Contributed to surfaced signal")
        self.assertEqual(app.REPO.candidate_detail("EP-TOUJEO")["decision_state"], "Candidate review queue")
        audit = app.REPO.audit()
        self.assertEqual(audit["clusters"], 2)
        self.assertEqual(audit["curation_exclusions"], 1)

    def test_candidate_chat_answer_cites_episode_ids(self):
        answer = app.REPO.answer("Show all candidate episodes")
        self.assertEqual(answer["mode"], "deterministic")
        self.assertIn("EP-LANTUS", answer["cited_episode_ids"])
        self.assertIn("EP-TOUJEO", answer["cited_episode_ids"])

    def test_deterministic_answer_is_grounded(self):
        answer = app.REPO.answer("Show the emerging Lantus signal")
        self.assertEqual(answer["mode"], "deterministic")
        self.assertEqual(answer["cited_signal_ids"], ["SIG-LANTUS"])
        self.assertIn("SIG-LANTUS", answer["answer"])

    def test_product_query_prefers_matching_candidate(self):
        answer = app.REPO.answer("toujeo")
        self.assertEqual(answer["mode"], "deterministic")
        self.assertEqual(answer["cited_signal_ids"], [])
        self.assertEqual(answer["cited_episode_ids"], ["EP-TOUJEO"])
        self.assertIn("Toujeo", answer["answer"])
        self.assertNotIn("Lantus supply shortage", answer["answer"])

    def test_direct_product_match_excludes_secondary_comparison_episode(self):
        candidates, _ = app.REPO.retrieve_candidates("Toujeo")
        self.assertEqual(
            [row["episode_id"] for row in candidates],
            ["EP-TOUJEO"],
        )

    def test_close_product_typo_is_corrected_without_substitution(self):
        answer = app.REPO.answer("tujeo")
        self.assertEqual(answer["cited_episode_ids"], ["EP-TOUJEO"])
        self.assertEqual(answer["cited_signal_ids"], [])
        self.assertIn("Toujeo", answer["answer"])

    def test_longest_entity_phrase_wins(self):
        self.assertEqual(
            app.REPO.mentioned_entities("Tell me about Lantus Solostar"),
            {"lantus solostar"},
        )

    def test_exact_entity_scanner_detects_cross_product_text(self):
        self.assertEqual(
            app.REPO.exact_entities("Toujeo evidence, not Lantus"),
            {"toujeo", "lantus"},
        )

    def test_entity_retrieval_never_crosses_product_metadata(self):
        for entity in app.REPO.entity_names:
            signals, _ = app.REPO.retrieve(entity)
            candidates, _ = app.REPO.retrieve_candidates(entity)
            self.assertTrue(signals or candidates, entity)
            self.assertTrue(all(entity in app.REPO._signal_entity_keys(row) for row in signals))
            self.assertTrue(all(entity in app.REPO._candidate_entity_keys(row) for row in candidates))

    def test_multi_product_query_can_retrieve_both_layers(self):
        signals, _ = app.REPO.retrieve("Compare Lantus and Toujeo")
        candidates, _ = app.REPO.retrieve_candidates("Compare Lantus and Toujeo")
        self.assertIn("SIG-LANTUS", {row["signal_id"] for row in signals})
        self.assertEqual(
            {"EP-LANTUS", "EP-TOUJEO"},
            {row["episode_id"] for row in candidates},
        )

    def test_gemini_missing_citations_are_rejected(self):
        candidate = app.REPO.pipeline.candidate_by_id["EP-TOUJEO"]
        payload = {
            "answer": "Toujeo has a candidate episode in the supplied evidence.",
            "cited_signal_ids": [],
            "cited_episode_ids": [],
            "cited_record_ids": [],
            "limitations": "Candidate evidence only.",
            "follow_up_options": [],
        }

        class FakeClient:
            def __init__(self, **kwargs):
                self.models = self

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def generate_content(self, **kwargs):
                return types.SimpleNamespace(text=json.dumps(payload))

        fake_genai = types.SimpleNamespace(Client=FakeClient)
        fake_google = types.SimpleNamespace(genai=fake_genai)
        with patch.object(app, "generate_json", return_value=payload):
            with self.assertRaises(ValueError):
                app.REPO._gemini("Toujeo", [], [candidate], "test-key")

    def test_gemini_citation_ids_are_case_normalized(self):
        candidate = app.REPO.pipeline.candidate_by_id["EP-TOUJEO"]
        payload = {
            "answer": "Toujeo has a candidate episode in the supplied evidence.",
            "cited_signal_ids": [],
            "cited_episode_ids": ["ep-toujeo"],
            "cited_record_ids": [],
            "limitations": "Candidate evidence only.",
            "follow_up_options": [],
        }

        class FakeClient:
            def __init__(self, **kwargs):
                self.models = self

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def generate_content(self, **kwargs):
                return types.SimpleNamespace(text=json.dumps(payload))

        fake_genai = types.SimpleNamespace(Client=FakeClient)
        fake_google = types.SimpleNamespace(genai=fake_genai)
        with patch.object(app, "generate_json", return_value=payload):
            result = app.REPO._gemini("Toujeo", [], [candidate], "test-key")
        self.assertEqual(result["cited_episode_ids"], ["EP-TOUJEO"])

    def test_unknown_product_does_not_substitute_top_signal(self):
        answer = app.REPO.answer("Tell me about Levemir")
        self.assertNotIn("SIG-LANTUS", answer["cited_signal_ids"])
        self.assertNotIn("Lantus supply shortage", answer["answer"])

    def test_medical_advice_guardrail(self):
        answer = app.REPO.answer("What dose should I take?")
        self.assertEqual(answer["mode"], "safety_guardrail")
        self.assertFalse(answer["cited_signal_ids"])

    def test_out_of_scope_guardrail(self):
        answer = app.REPO.answer("What is the weather in Paris?")
        self.assertEqual(answer["mode"], "out_of_scope_guardrail")


if __name__ == "__main__":
    unittest.main()
