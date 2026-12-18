import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pipeline
import providers


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((pipeline.ROOT / "config.example.json").read_text())

    def test_mapping_and_unknown_values(self):
        df = pd.DataFrame([{"body": "A change", "created_at": "2026-09-01", "platform": "Reddit"}])
        rows, issues, cols = pipeline.normalize(df, self.config, "sample")
        self.assertEqual(cols["text"], "body")
        self.assertIsNone(rows[0]["engagement"])
        self.assertTrue(rows[0]["date"])

    def test_duplicates_preserve_distinct_dose_and_negation(self):
        df = pd.DataFrame({"text": ["Need 10 units", "need 10 units", "Need 20 units", "Do not need 10 units"]})
        rows, issues, _ = pipeline.normalize(df, self.config, "sample")
        self.assertEqual(len(rows), 3)
        self.assertEqual(issues[0]["reason"], "exact_duplicate")

    def test_ambiguous_date_requires_format(self):
        df = pd.DataFrame([{"text": "Report", "date": "03/04/2026"}])
        rows, _, _ = pipeline.normalize(df, self.config, "sample")
        self.assertIsNone(rows[0]["date"])
        self.config["date_format"] = "%d/%m/%Y"
        rows, _, _ = pipeline.normalize(df, self.config, "sample")
        self.assertTrue(rows[0]["date"].startswith("2026-04-03"))

    def test_explicit_mapping_and_missing_text(self):
        df = pd.DataFrame({"strange": ["Report"]})
        with self.assertRaises(ValueError):
            pipeline.mapping(df, {})
        self.assertEqual(pipeline.mapping(df, {"text": "strange"})["text"], "strange")

    def test_redaction(self):
        self.assertEqual(pipeline.redact("Email me a@b.com @person https://example.com/u"), "Email me [EMAIL] [HANDLE] [URL]")

    def test_provider_request_shapes(self):
        for p in providers.KEYS:
            url, headers, body = providers.request_spec(p, "model-id", "secret", "system", "prompt")
            self.assertNotIn("secret", url)
            self.assertNotIn("secret", json.dumps(body))
            self.assertTrue(url.startswith("https://"))
        self.assertFalse(providers.request_spec("openai", "m", "k", "s", "p")[2]["store"])

    def test_provider_extraction(self):
        self.assertEqual(providers.extract("openai", {"output": [{"content": [{"type": "output_text", "text": "{}"}]}]}), "{}")
        self.assertEqual(providers.extract("anthropic", {"content": [{"type": "text", "text": "{}"}]}), "{}")
        self.assertEqual(providers.extract("gemini", {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}), "{}")

    def test_truncation_rejected(self):
        with self.assertRaises(ValueError):
            providers.extract("anthropic", {"stop_reason": "max_tokens"})

    def test_bad_labels_not_accepted(self):
        with self.assertRaises(ValueError):
            pipeline.validate_labels({"posts": []}, ["r1"], self.config["categories"])
        bad = {"record_id": "r1", "relevant": True, "candidate": True, "categories": ["invented"], "summary": "", "product": "", "reason": ""}
        with self.assertRaises(ValueError):
            pipeline.validate_labels({"posts": [bad]}, ["r1"], self.config["categories"])

    def test_no_dates_no_trend(self):
        row = {"record_id": "r", "date": None}
        label = {"r": {"candidate": True}}
        with tempfile.TemporaryDirectory() as tmp:
            self.config["source_records"] = 1
            self.assertEqual(pipeline.analyze([row], label, self.config, Path(tmp), True), 0)
            self.assertEqual(json.loads((Path(tmp) / "knowledge.json").read_text())["signals"], [])

    def test_short_baseline_does_not_become_emerging(self):
        rows = [{"date": f"2026-09-0{i}", "source": str(i), "engagement": 0, "category": "availability"} for i in range(1, 6)]
        result = pipeline.score_episode(rows, rows, rows, self.config)
        self.assertFalse(result["baseline_coverage"])
        self.assertEqual(result["status"], "watchlist")

    def test_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in (".csv", ".tsv", ".xlsx", ".json", ".jsonl"):
                path = Path(tmp) / ("input" + suffix)
                df = pd.DataFrame([{"body": "hello", "platform": "Forum"}])
                if suffix == ".xlsx":
                    df.to_excel(path, index=False)
                elif suffix in (".csv", ".tsv"):
                    df.to_csv(path, sep="\t" if suffix == ".tsv" else ",", index=False)
                else:
                    path.write_text('{"body":"hello"}\n' if suffix == ".jsonl" else '[{"body":"hello"}]')
                self.assertEqual(pipeline.load(path, self.config).iloc[0]["body"], "hello")

    def test_checkpoint_resume_uses_no_second_api_call(self):
        from store import Store
        row = {"record_id": "r", "text": "A supply report", "product": "DemoMed"}
        result = {"posts": [{"record_id": "r", "candidate": True, "relevant": True,
                             "categories": ["availability"], "summary": "Supply report", "product": "DemoMed", "reason": "Report"}]}
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {"DATABASE_URL": ""}):
            store = Store(Path(tmp) / "cache.db")
            try:
                with patch.object(pipeline, "settings", return_value=("openai", "test-model", "fake")), patch.object(pipeline, "generate_json", return_value=result) as call:
                    first, count = pipeline.classify([row], self.config, store, Path(tmp) / "audit.jsonl")
                    second, count2 = pipeline.classify([row], self.config, store, Path(tmp) / "audit.jsonl")
                    self.assertEqual(count, 1)
                    self.assertEqual(count2, 0)
                    self.assertEqual(first, second)
                    self.assertEqual(call.call_count, 1)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
