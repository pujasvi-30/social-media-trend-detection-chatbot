import json
import os
import shutil
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import select, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

import database as dbmod
from pipeline_data import PipelineData

ROOT = Path(__file__).resolve().parents[1]


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.url = "sqlite:///" + str(self.path / "test.sqlite3")
        self.db = dbmod.Database(self.url)
        self.db.initialize()
        self.source = ROOT / "runs" / "demo"

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_schema_initialization_idempotent(self):
        self.db.initialize()
        with self.db.engine.connect() as c:
            self.assertEqual(c.execute(select(func.count()).select_from(dbmod.versions)).scalar(), 1)

    def test_postgres_ddl_compiles(self):
        for table in dbmod.metadata.sorted_tables:
            sql = str(CreateTable(table).compile(dialect=postgresql.dialect()))
            self.assertIn("CREATE TABLE", sql)
        self.assertIn("JSONB", str(CreateTable(dbmod.posts).compile(dialect=postgresql.dialect())))

    def test_import_relational_counts_and_repeat(self):
        rid = self.db.import_package(self.source, run_id="demo")
        counts = self.db.counts(rid)
        self.assertEqual(counts["ma_posts"], 6)
        self.assertEqual(counts["ma_labels"], 6)
        self.assertEqual(counts["ma_episodes"], 1)
        self.assertEqual(counts["ma_evidence"], 4)
        self.assertEqual(self.db.import_package(self.source, run_id="demo"), rid)
        self.assertEqual(counts, self.db.counts(rid))

    def test_reads_without_source_files(self):
        copy = self.path / "package"
        shutil.copytree(self.source, copy)
        rid = self.db.import_package(copy, run_id="one")
        copy.rename(self.path / "source-not-at-original-location")
        knowledge, bundle = self.db.load(rid)
        pipeline = PipelineData(self.path / "missing", None, knowledge, bundle)
        self.assertTrue(pipeline.loaded)
        self.assertEqual(len(pipeline.candidates), 1)
        self.assertEqual(pipeline.unique_candidate_records, 4)
        self.assertEqual(pipeline.warnings, [])

    def test_review_history_survives_reconnect(self):
        rid = self.db.import_package(self.source, run_id="one")
        knowledge, _ = self.db.load(rid)
        sid = knowledge["signals"][0]["signal_id"]
        self.db.save_review(rid, sid, {"status": "Watch", "notes": "First review"}, "analyst-a")
        self.db.save_review(rid, sid, {"status": "Not a signal", "notes": "Verified"}, "analyst-b")
        self.db.close()
        self.db = dbmod.Database(self.url)
        self.assertEqual(len(self.db.history(rid)), 2)
        self.assertEqual(self.db.current_reviews(rid)[sid]["status"], "Not a signal")
        self.db.import_package(self.source, run_id="one")
        self.assertEqual(len(self.db.history(rid)), 2)

    def test_run_isolation(self):
        a = self.db.import_package(self.source, run_id="a")
        b = self.db.import_package(self.source, run_id="b")
        sid = self.db.load(a)[0]["signals"][0]["signal_id"]
        self.db.save_review(a, sid, {"status": "Watch"})
        self.assertEqual(self.db.current_reviews(b), {})

    def test_changed_completed_run_rejected(self):
        self.db.import_package(self.source, run_id="one")
        copy = self.path / "changed"
        shutil.copytree(self.source, copy)
        knowledge = json.loads((copy / "knowledge.json").read_text())
        knowledge["signals"][0]["name"] = "different"
        (copy / "knowledge.json").write_text(json.dumps(knowledge))
        with self.assertRaises(ValueError):
            self.db.import_package(copy, run_id="one")
        self.assertEqual(self.db.resolve("one"), "one")

    def test_missing_cluster_rolls_back_publication(self):
        copy = self.path / "bad"
        shutil.copytree(self.source, copy)
        (copy / "cluster_summary.csv").write_text("cluster_id,signal_category\n")
        with self.assertRaises(Exception):
            self.db.import_package(copy, run_id="bad")
        with self.assertRaises(ValueError):
            self.db.resolve("bad")
        self.assertEqual(self.db.counts("bad")["ma_episodes"], 0)

    def test_unknown_review_target_rejected(self):
        self.db.import_package(self.source, run_id="one")
        with self.assertRaises(ValueError):
            self.db.save_review("one", "invented", {"status": "Watch"})
        self.assertEqual(self.db.history("one"), [])

    def test_dashboard_uses_db_without_disk(self):
        import app
        self.db.import_package(self.source, run_id="one")
        with patch.dict(os.environ, {"MEDALERT_BACKEND": "postgres", "DATABASE_URL": self.url, "MEDALERT_RUN_ID": "one"}):
            with patch.object(app, "find_knowledge_path", side_effect=AssertionError("Unexpected file read")):
                repository = app.Repository()
                self.assertEqual(repository.load_error, "")
                self.assertEqual(repository.summary["source_records"], 6)
                self.assertEqual(repository.summary["run_id"], "one")
                sid = repository.signals[0]["signal_id"]
                repository.save_review({"signal_id": sid, "status": "Watch"})
                self.assertEqual(len(self.db.history("one")), 1)
                repository.database.close()

    def test_legacy_reviews_migrate_once(self):
        copy = self.path / "legacy"
        shutil.copytree(self.source, copy)
        sid = json.loads((copy / "knowledge.json").read_text())["signals"][0]["signal_id"]
        (copy / "reviews.json").write_text(json.dumps({sid: {"status": "Watch", "notes": "Prior decision"}}))
        self.db.import_package(copy, run_id="legacy")
        self.db.import_package(copy, run_id="legacy")
        self.assertEqual(len(self.db.history("legacy")), 1)

    def test_pipeline_publishes_to_database(self):
        env = dict(os.environ, DATABASE_URL=self.url, MEDALERT_BACKEND="postgres", MEDALERT_PROVIDER="gemini", MEDALERT_MODEL="")
        env.pop("PG_PASSWORD_FILE", None)
        result = subprocess.run([sys.executable, str(ROOT / "pipeline.py"), str(ROOT / "examples" / "synthetic.json"),
                                 "--demo", "--out", str(self.path / "run")], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        rid = self.db.resolve()
        self.assertEqual(self.db.counts(rid)["ma_posts"], 6)
        self.assertEqual(self.db.load(rid)[0]["snapshot"]["source_records"], 6)


if __name__ == "__main__":
    unittest.main()
