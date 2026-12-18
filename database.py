"""Authoritative relational run storage. PostgreSQL in deployment, SQLite in unit tests.

Schema v1: fresh installs and existing portable checkpoint databases are supported.
Published runs are immutable. Reviews are append-only through this application.
"""
from __future__ import annotations
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import (create_engine, MetaData, Table, Column, String, Text, Integer,
                        Float, Boolean, JSON, DateTime, ForeignKey, ForeignKeyConstraint,
                        Index, select, func, text, event)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL


def utcnow():
    return datetime.now(timezone.utc)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def configured_url():
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    secret = os.getenv("PG_PASSWORD_FILE")
    if secret:
        return URL.create("postgresql+psycopg", username=os.getenv("PG_USER", "medalert"),
                          password=Path(secret).read_text().strip(), host=os.getenv("PG_HOST", "db"),
                          port=int(os.getenv("PG_PORT", "5432")), database=os.getenv("PG_DATABASE", "medalert"))
    return None


metadata = MetaData()
document = JSON().with_variant(JSONB(), "postgresql")
versions = Table("ma_schema_versions", metadata, Column("version", Integer, primary_key=True))
datasets = Table("ma_datasets", metadata,
    Column("dataset_id", String(64), primary_key=True), Column("name", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False))
runs = Table("ma_runs", metadata,
    Column("run_id", String(64), primary_key=True),
    Column("dataset_id", String(64), ForeignKey("ma_datasets.dataset_id"), nullable=False),
    Column("status", String(20), nullable=False), Column("demo", Boolean, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False), Column("completed_at", DateTime(timezone=True)),
    Column("config", document, nullable=False), Column("knowledge_meta", document),
    Column("metrics", document), Column("manifest", document), Column("content_hash", String(64)))
Index("ix_ma_runs_status_completed", runs.c.status, runs.c.completed_at)
posts = Table("ma_posts", metadata,
    Column("run_id", String(64), ForeignKey("ma_runs.run_id"), primary_key=True),
    Column("record_id", String(180), primary_key=True), Column("original_text", Text),
    Column("redacted_text", Text), Column("published_at", String(80)), Column("source", Text),
    Column("language", Text), Column("engagement", Float), Column("payload", document, nullable=False))
Index("ix_ma_posts_run_date", posts.c.run_id, posts.c.published_at)
labels = Table("ma_labels", metadata,
    Column("run_id", String(64), primary_key=True), Column("record_id", String(180), primary_key=True),
    Column("candidate", Boolean), Column("payload", document, nullable=False),
    ForeignKeyConstraint(["run_id", "record_id"], ["ma_posts.run_id", "ma_posts.record_id"]))
clusters = Table("ma_clusters", metadata,
    Column("run_id", String(64), ForeignKey("ma_runs.run_id"), primary_key=True),
    Column("cluster_id", String(180), primary_key=True), Column("category", Text),
    Column("payload", document, nullable=False))
episodes = Table("ma_episodes", metadata,
    Column("run_id", String(64), primary_key=True), Column("episode_id", String(180), primary_key=True),
    Column("cluster_id", String(180), nullable=False), Column("category", Text), Column("status", String(40)),
    Column("priority", Float), Column("payload", document, nullable=False),
    ForeignKeyConstraint(["run_id", "cluster_id"], ["ma_clusters.run_id", "ma_clusters.cluster_id"]))
Index("ix_ma_episodes_run_priority", episodes.c.run_id, episodes.c.priority)
evidence = Table("ma_evidence", metadata,
    Column("run_id", String(64), primary_key=True), Column("episode_id", String(180), primary_key=True),
    Column("record_id", String(180), primary_key=True), Column("payload", document, nullable=False),
    ForeignKeyConstraint(["run_id", "episode_id"], ["ma_episodes.run_id", "ma_episodes.episode_id"]),
    ForeignKeyConstraint(["run_id", "record_id"], ["ma_posts.run_id", "ma_posts.record_id"]))
signals = Table("ma_signals", metadata,
    Column("run_id", String(64), ForeignKey("ma_runs.run_id"), primary_key=True),
    Column("signal_id", String(180), primary_key=True), Column("priority", Float),
    Column("payload", document, nullable=False))
signal_evidence = Table("ma_signal_evidence", metadata,
    Column("run_id", String(64), primary_key=True), Column("signal_id", String(180), primary_key=True),
    Column("record_id", String(180), primary_key=True), Column("payload", document, nullable=False),
    ForeignKeyConstraint(["run_id", "signal_id"], ["ma_signals.run_id", "ma_signals.signal_id"]),
    ForeignKeyConstraint(["run_id", "record_id"], ["ma_posts.run_id", "ma_posts.record_id"]))
audits = Table("ma_audits", metadata,
    Column("audit_id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", String(64), ForeignKey("ma_runs.run_id"), nullable=False),
    Column("kind", String(40), nullable=False), Column("payload", document, nullable=False))
Index("ix_ma_audits_run_kind", audits.c.run_id, audits.c.kind)
targets = Table("ma_review_targets", metadata,
    Column("run_id", String(64), ForeignKey("ma_runs.run_id"), primary_key=True),
    Column("item_id", String(180), primary_key=True), Column("item_type", String(30), nullable=False))
reviews = Table("ma_review_events", metadata,
    Column("event_id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", String(64), nullable=False), Column("item_id", String(180), nullable=False),
    Column("actor", Text, nullable=False), Column("created_at", DateTime(timezone=True), nullable=False),
    Column("payload", document, nullable=False),
    ForeignKeyConstraint(["run_id", "item_id"], ["ma_review_targets.run_id", "ma_review_targets.item_id"]))
Index("ix_ma_reviews_run_item_event", reviews.c.run_id, reviews.c.item_id, reviews.c.event_id)


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def read_csv(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Database:
    def __init__(self, url=None):
        url = url or configured_url()
        if not url:
            raise ValueError("Database not configured; use the Docker setup or DATABASE_URL")
        self.engine = create_engine(url, pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            @event.listens_for(self.engine, "connect")
            def fk(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")

    def initialize(self):
        with self.engine.begin() as conn:
            if self.engine.dialect.name == "postgresql":
                conn.execute(text("SELECT pg_advisory_xact_lock(7319236)"))
            versions.create(conn, checkfirst=True)
            current = conn.execute(select(func.max(versions.c.version))).scalar()
            if current not in (None, 1):
                raise RuntimeError("Unsupported database schema version; use the matching application release")
            metadata.create_all(conn)
            if current is None:
                conn.execute(versions.insert().values(version=1))

    def close(self):
        self.engine.dispose()

    def ping(self):
        with self.engine.connect() as conn:
            conn.execute(select(versions.c.version)).scalar_one()

    def _lock_run(self, conn, run_id):
        return conn.execute(select(runs).where(runs.c.run_id == run_id).with_for_update()).mappings().first()

    def stage(self, run_id, dataset_id, name, config, normalized, demo=False):
        with self.engine.begin() as conn:
            # Serialize registration; publication and review writes use row locks.
            if self.engine.dialect.name == "postgresql":
                conn.execute(text("SELECT pg_advisory_xact_lock(7319237)"))
            if not conn.execute(select(datasets.c.dataset_id).where(datasets.c.dataset_id == dataset_id)).first():
                conn.execute(datasets.insert().values(dataset_id=dataset_id, name=name, created_at=utcnow()))
            old = self._lock_run(conn, run_id)
            if old and old["status"] == "complete":
                return
            if old and (old["dataset_id"] != dataset_id or old["config"] != config):
                raise ValueError("Incomplete run ID belongs to different inputs/configuration; use a new run ID")
            if not old:
                conn.execute(runs.insert().values(run_id=run_id, dataset_id=dataset_id, status="processing", demo=demo,
                                                  created_at=utcnow(), config=config))
            else:
                conn.execute(runs.update().where(runs.c.run_id == run_id).values(status="processing"))
            existing = set(conn.execute(select(posts.c.record_id).where(posts.c.run_id == run_id)).scalars())
            for row in normalized:
                if row["record_id"] not in existing:
                    self._post(conn, run_id, row)
                    existing.add(row["record_id"])

    def _post(self, conn, run_id, row):
        conn.execute(posts.insert().values(run_id=run_id, record_id=row["record_id"],
                     original_text=row.get("original_text"), redacted_text=row.get("text") or row.get("content"),
                     published_at=row.get("date") or row.get("analysis_date"), source=row.get("source"),
                     language=row.get("language"), engagement=row.get("engagement"), payload=row))

    def mark_incomplete(self, run_id):
        with self.engine.begin() as conn:
            conn.execute(runs.update().where((runs.c.run_id == run_id) & (runs.c.status != "complete")).values(status="incomplete"))

    def list_runs(self):
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(select(runs.c.run_id, datasets.c.name, runs.c.status, runs.c.demo,
                        runs.c.created_at, runs.c.completed_at).join(datasets).order_by(runs.c.created_at.desc())).mappings()]

    def resolve(self, run_id=None):
        with self.engine.connect() as conn:
            statement = select(runs.c.run_id).where(runs.c.status == "complete")
            if run_id:
                statement = statement.where(runs.c.run_id == run_id)
            else:
                statement = statement.order_by(runs.c.demo.asc(), runs.c.completed_at.desc())
            found = conn.execute(statement.limit(1)).scalar()
            if not found:
                raise ValueError("No completed run found; process or import a dataset first")
            return found

    def import_package(self, folder, run_id=None, name=None):
        folder = Path(folder)
        manifest = read_json(folder / "run.json", {})
        if manifest and manifest.get("status") != "complete":
            raise ValueError("Cannot publish an incomplete run")
        knowledge = read_json(folder / "knowledge.json", {})
        if knowledge.get("package_type") != "medalert_grounded_signal_knowledge":
            raise ValueError("Not a MedAlert knowledge package")
        for file in ("candidate_signals.csv", "episode_evidence.csv", "cluster_summary.csv"):
            if not (folder / file).is_file():
                raise ValueError("Missing required results file: " + file)
        config = read_json(folder / "config.snapshot.json", {})
        normalized = read_json(folder / "normalized_records.json", [])
        classified = read_json(folder / "classifications.json", {})
        bundle = {"candidates": read_csv(folder / "candidate_signals.csv"), "evidence": read_csv(folder / "episode_evidence.csv"),
                  "clusters": read_csv(folder / "cluster_summary.csv"), "exclusions": read_csv(folder / "curation_exclusions.csv"),
                  "final_evidence": read_csv(folder / "final_signal_evidence.csv"),
                  "metrics": read_json(folder / "clustering_metrics.json", {}),
                  "issues": read_json(folder / "normalization_issues.json", []),
                  "project_metadata": read_json(folder / "project_metadata.json", {})}
        batch_audit = []
        if (folder / "api_audit.jsonl").is_file():
            batch_audit = [json.loads(line) for line in (folder / "api_audit.jsonl").read_text().splitlines() if line.strip()]
        content_hash = fingerprint([knowledge, config, normalized, classified, bundle])
        run_id = run_id or manifest.get("signature") or content_hash
        if not run_id or len(run_id) > 64:
            raise ValueError("Run ID must be 1 to 64 characters")
        dataset_id = fingerprint(normalized or [bundle["evidence"], knowledge.get("snapshot", {})])
        demo = bool(knowledge.get("methodology", {}).get("demo"))
        self.stage(run_id, dataset_id, name or folder.name, config, normalized, demo)
        try:
            with self.engine.begin() as conn:
                previous = self._lock_run(conn, run_id)
                if previous["status"] == "complete":
                    if previous["content_hash"] != content_hash:
                        raise ValueError("Run ID already contains different results; use a new run ID, never overwrite reviewed results")
                    return run_id
                known_posts = set(conn.execute(select(posts.c.record_id).where(posts.c.run_id == run_id)).scalars())
                def ensure_post(row):
                    rid = row.get("record_id")
                    if not rid:
                        raise ValueError("Evidence has missing record_id")
                    if rid not in known_posts:
                        self._post(conn, run_id, dict(row, original_text_missing=True))
                        known_posts.add(rid)
                for row in bundle["evidence"]:
                    ensure_post(row)
                for signal in knowledge.get("signals", []):
                    for row in signal.get("evidence", []):
                        ensure_post(row)
                for row in bundle["final_evidence"]:
                    ensure_post(row)
                for rid, label in classified.items():
                    ensure_post({"record_id": rid})
                    conn.execute(labels.insert().values(run_id=run_id, record_id=rid, candidate=label.get("candidate"), payload=label))
                for row in bundle["clusters"]:
                    conn.execute(clusters.insert().values(run_id=run_id, cluster_id=row["cluster_id"], category=row.get("signal_category"), payload=row))
                for row in bundle["candidates"]:
                    conn.execute(episodes.insert().values(run_id=run_id, episode_id=row["episode_id"], cluster_id=row["cluster_id"],
                                 category=row.get("signal_category"), status=row.get("status"), priority=float(row["priority_score"]), payload=row))
                    conn.execute(targets.insert().values(run_id=run_id, item_id=row["episode_id"], item_type="candidate_episode"))
                for row in bundle["evidence"]:
                    conn.execute(evidence.insert().values(run_id=run_id, episode_id=row["episode_id"], record_id=row["record_id"], payload=row))
                for signal in knowledge.get("signals", []):
                    sid = signal["signal_id"]
                    conn.execute(signals.insert().values(run_id=run_id, signal_id=sid, priority=signal.get("scores", {}).get("priority", 0), payload=signal))
                    conn.execute(targets.insert().values(run_id=run_id, item_id=sid, item_type="surfaced_signal"))
                links = {(s["signal_id"], e["record_id"]): dict(e, signal_id=s["signal_id"])
                         for s in knowledge.get("signals", []) for e in s.get("evidence", [])}
                links.update({(e["signal_id"], e["record_id"]): e for e in bundle["final_evidence"]})
                for (sid, rid), row in links.items():
                    conn.execute(signal_evidence.insert().values(run_id=run_id, signal_id=sid, record_id=rid, payload=row))
                for kind, records in (("exclusion", bundle["exclusions"]), ("normalization", bundle["issues"]), ("api_batch", batch_audit)):
                    if records:
                        conn.execute(audits.insert(), [dict(run_id=run_id, kind=kind, payload=r) for r in records])
                # Existing current reviews migrate once as events, never replay on repeat import.
                target_ids = set(conn.execute(select(targets.c.item_id).where(targets.c.run_id == run_id)).scalars())
                for item_id, review in read_json(folder / "reviews.json", {}).items():
                    if item_id not in target_ids:
                        raise ValueError("Legacy review refers to an unknown item")
                    self._review(conn, run_id, item_id, review, "legacy-import")
                meta = {k: v for k, v in knowledge.items() if k != "signals"}
                if not meta.get("snapshot", {}).get("source_records"):
                    meta.setdefault("snapshot", {})["source_records"] = bundle["project_metadata"].get("source_records", len(normalized))
                conn.execute(runs.update().where(runs.c.run_id == run_id).values(status="complete", completed_at=utcnow(),
                             knowledge_meta=meta, metrics=bundle["metrics"], manifest=manifest, content_hash=content_hash))
        except BaseException:
            self.mark_incomplete(run_id)
            raise
        return run_id

    def load(self, run_id):
        with self.engine.connect() as conn:
            run = conn.execute(select(runs).where((runs.c.run_id == run_id) & (runs.c.status == "complete"))).mappings().first()
            if not run:
                raise ValueError("Requested run is not complete")
            get = lambda table: list(conn.execute(select(table.c.payload).where(table.c.run_id == run_id)).scalars())
            knowledge = dict(run["knowledge_meta"])
            knowledge["signals"] = get(signals)
            bundle = {"candidates": get(episodes), "evidence": get(evidence), "clusters": get(clusters),
                      "final_evidence": get(signal_evidence), "metrics": run["metrics"],
                      "exclusions": list(conn.execute(select(audits.c.payload).where((audits.c.run_id == run_id) & (audits.c.kind == "exclusion"))).scalars())}
            return knowledge, bundle

    def _review(self, conn, run_id, item_id, review, actor):
        if review.get("status") not in ("Confirmed signal", "Watch", "Not a signal"):
            raise ValueError("Invalid review status")
        target = conn.execute(select(targets).where((targets.c.run_id == run_id) & (targets.c.item_id == item_id)).with_for_update()).mappings().first()
        if not target:
            raise ValueError("Unknown review target")
        review = dict(review, item_type=target["item_type"])
        created = utcnow()
        review.setdefault("reviewed_at", created.isoformat())
        event_id = conn.execute(reviews.insert().values(run_id=run_id, item_id=item_id, actor=actor, created_at=created, payload=review).returning(reviews.c.event_id)).scalar_one()
        return dict(review, event_id=event_id, actor=actor)

    def save_review(self, run_id, item_id, review, actor="local-analyst"):
        with self.engine.begin() as conn:
            if not conn.execute(select(runs.c.run_id).where((runs.c.run_id == run_id) & (runs.c.status == "complete"))).first():
                raise ValueError("Cannot review an incomplete run")
            return self._review(conn, run_id, item_id, review, actor)

    def history(self, run_id):
        with self.engine.connect() as conn:
            return [dict(row["payload"], signal_id=row["item_id"], event_id=row["event_id"], actor=row["actor"])
                    for row in conn.execute(select(reviews).where(reviews.c.run_id == run_id).order_by(reviews.c.event_id)).mappings()]

    def current_reviews(self, run_id):
        return {row["signal_id"]: {k: v for k, v in row.items() if k not in ("signal_id", "event_id", "actor")} for row in self.history(run_id)}

    def counts(self, run_id):
        with self.engine.connect() as conn:
            return {t.name: conn.execute(select(func.count()).select_from(t).where(t.c.run_id == run_id)).scalar_one()
                    for t in (posts, labels, clusters, episodes, evidence, signals, reviews, audits)}
