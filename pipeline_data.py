"""Read MedAlert pipeline audit outputs without requiring pandas."""

from __future__ import annotations

import csv
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


CATEGORY_LABELS = {
    "availability": "Availability & access",
    "product_switch": "Switching & comparison",
    "formulation": "Formulation & delivery",
    "unusual_behaviour": "Unusual behaviour",
}


def clean(value: Any, limit: int | None = None) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit] if limit else text


def number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def integer(value: Any, default: int = 0) -> int:
    return int(number(value, default))


def split(value: Any) -> list[str]:
    output: list[str] = []
    for item in re.split(r"[;|]", clean(value)):
        item = item.strip()
        if item and item.casefold() != "nan" and item not in output:
            output.append(item)
    return output


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def candidate_data_directories(root: Path, knowledge_path: Path | None) -> list[Path]:
    configured = clean(os.getenv("MEDALERT_PIPELINE_DATA"))
    options = [
        Path(configured).expanduser() if configured else None,
        knowledge_path.parent if knowledge_path else None,
        root.parent / "data",
        root.parent.parent / "data",
        Path.cwd() / "data",
        root / "data",
    ]
    result: list[Path] = []
    seen: set[str] = set()
    for option in options:
        if option is None:
            continue
        resolved = option.resolve()
        if str(resolved) not in seen:
            result.append(resolved)
            seen.add(str(resolved))
    return result


class PipelineData:
    """In-memory view of the candidate queue and auditable clustering outputs."""

    def __init__(self, root: Path, knowledge_path: Path | None, knowledge: dict[str, Any], database_bundle=None):
        self.database_bundle = database_bundle
        self.root = root
        self.data_dir: Path | None = None
        self.warnings: list[str] = []
        self.candidates: list[dict[str, Any]] = []
        self.candidate_by_id: dict[str, dict[str, Any]] = {}
        self.evidence_by_episode: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.clusters: list[dict[str, Any]] = []
        self.exclusions: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {}
        self.unique_candidate_records = 0
        self.retained_candidate_records = 0
        self.reload(knowledge_path, knowledge)

    @property
    def loaded(self) -> bool:
        return bool(self.candidates)

    def reload(self, knowledge_path: Path | None, knowledge: dict[str, Any]) -> None:
        self.warnings = []
        self.candidates = []
        self.candidate_by_id = {}
        self.evidence_by_episode = defaultdict(list)
        self.clusters = []
        self.exclusions = []
        self.metrics = {}

        if self.database_bundle is not None:
            self.data_dir = None
            candidate_rows = self.database_bundle["candidates"]
            evidence_rows = self.database_bundle["evidence"]
            cluster_rows = self.database_bundle["clusters"]
            exclusion_rows = self.database_bundle["exclusions"]
            self.metrics = self.database_bundle["metrics"]
            final_rows = self.database_bundle["final_evidence"]
        else:
            directories = candidate_data_directories(self.root, knowledge_path)
            self.data_dir = next((directory for directory in directories
                if (directory / "candidate_signals.csv").is_file()
                and (directory / "episode_evidence.csv").is_file()), None)
            if self.data_dir is None:
                self.warnings.append("Candidate audit files not found; select a completed run or set MEDALERT_PIPELINE_DATA.")
                return
            candidate_rows = read_csv(self.data_dir / "candidate_signals.csv")
            evidence_rows = read_csv(self.data_dir / "episode_evidence.csv")
            cluster_rows = read_csv(self.data_dir / "cluster_summary.csv")
            exclusion_rows = read_csv(self.data_dir / "curation_exclusions.csv")
            self.metrics = read_json(self.data_dir / "clustering_metrics.json")
            final_rows = read_csv(self.data_dir / "final_signal_evidence.csv")

        required = {"episode_id", "signal_name", "signal_category", "priority_score"}
        if candidate_rows and not required.issubset(candidate_rows[0]):
            self.warnings.append("candidate_signals.csv has an incompatible schema.")
            return
        if evidence_rows and not {"episode_id", "record_id"}.issubset(evidence_rows[0]):
            self.warnings.append("episode_evidence.csv has an incompatible schema.")
            return

        valid_episode_ids = {clean(row.get("episode_id")) for row in candidate_rows}
        final_record_to_signals: dict[str, set[str]] = defaultdict(set)
        for signal in knowledge.get("signals", []):
            signal_id = clean(signal.get("signal_id"))
            for item in signal.get("evidence", []):
                record_id = clean(item.get("record_id"))
                if record_id:
                    final_record_to_signals[record_id].add(signal_id)
        # Use the untruncated final evidence file when available. This keeps
        # candidate-to-signal linkage complete even if a future knowledge
        # package limits evidence excerpts for size.
        for row in final_rows:
            signal_id = clean(row.get("signal_id"))
            record_id = clean(row.get("record_id"))
            if signal_id and record_id:
                final_record_to_signals[record_id].add(signal_id)

        exclusion_by_record: dict[str, list[str]] = defaultdict(list)
        for row in exclusion_rows:
            record_id = clean(row.get("record_id"))
            reason = clean(row.get("reason"))
            if not record_id or not reason:
                self.warnings.append(
                    "Ignored a curation exclusion with a blank record_id or reason."
                )
                continue
            if reason not in exclusion_by_record[record_id]:
                exclusion_by_record[record_id].append(reason)
            self.exclusions.append({
                "record_id": record_id,
                "reason": reason,
                "date": clean(row.get("analysis_date"))[:10],
                "source": clean(row.get("source")),
                "brand": clean(row.get("focal_brand")),
                "summary": clean(row.get("english_summary")),
                "episode_ids": split(row.get("originating_episode_ids")),
            })

        seen_episode_records: set[tuple[str, str]] = set()
        all_candidate_records: set[str] = set()
        for row in evidence_rows:
            episode_id = clean(row.get("episode_id"))
            record_id = clean(row.get("record_id"))
            if episode_id not in valid_episode_ids or not record_id:
                continue
            key = (episode_id, record_id)
            if key in seen_episode_records:
                continue
            seen_episode_records.add(key)
            all_candidate_records.add(record_id)
            retained_signals = sorted(final_record_to_signals.get(record_id, set()))
            self.evidence_by_episode[episode_id].append({
                "record_id": record_id,
                "date": clean(row.get("analysis_date"))[:10],
                "source": clean(row.get("source")),
                "language": clean(row.get("language")) or "Not available",
                "brand": clean(row.get("focal_brand")),
                "title": clean(row.get("title")),
                "content": clean(row.get("content"), 1000),
                "summary": clean(row.get("english_summary"), 1000),
                "classification_reason": clean(row.get("classification_reason"), 600),
                "classification_confidence": number(row.get("classification_confidence")),
                "cluster_probability": number(row.get("cluster_probability")),
                "low_engagement": bool(integer(row.get("low_engagement_flag"))),
                "representative": bool(integer(row.get("is_representative"))),
                "retained_in_final": bool(retained_signals),
                "linked_signal_ids": retained_signals,
                "exclusion_reasons": exclusion_by_record.get(record_id, []),
            })

        final_records = set(final_record_to_signals)
        self.unique_candidate_records = len(all_candidate_records)
        self.retained_candidate_records = len(all_candidate_records & final_records)

        for row in candidate_rows:
            episode_id = clean(row.get("episode_id"))
            evidence = self.evidence_by_episode.get(episode_id, [])
            linked = sorted({signal_id for item in evidence for signal_id in item["linked_signal_ids"]})
            view = {
                "episode_id": episode_id,
                "cluster_id": clean(row.get("cluster_id")),
                "title": clean(row.get("signal_name")) or episode_id,
                "category": clean(row.get("signal_category")),
                "topic": CATEGORY_LABELS.get(
                    clean(row.get("signal_category")),
                    clean(row.get("signal_category")).replace("_", " ").title(),
                ),
                "brands": split(row.get("brands")),
                "status": clean(row.get("status")),
                "priority_band": clean(row.get("priority_band")),
                "emergence_score": number(row.get("emergence_score")),
                "confidence_score": number(row.get("confidence_score")),
                "impact_score": number(row.get("impact_score")),
                "priority_score": number(row.get("priority_score")),
                "post_count": integer(row.get("episode_post_count"), len(evidence)),
                "cluster_post_count": integer(row.get("cluster_total_post_count")),
                "start_date": clean(row.get("episode_start"))[:10],
                "end_date": clean(row.get("episode_end"))[:10],
                "active_days": integer(row.get("active_days")),
                "recent_post_count": integer(row.get("recent_post_count")),
                "baseline_post_count": integer(row.get("baseline_post_count")),
                "growth_ratio": number(row.get("growth_ratio_smoothed")),
                "source_count": integer(row.get("source_count")),
                "sources": split(row.get("sources")),
                "language_count": integer(row.get("language_count")),
                "languages": split(row.get("languages")),
                "low_engagement_fraction": number(row.get("low_engagement_fraction_known")),
                "first_person_fraction": number(row.get("first_person_fraction")),
                "peer_query_fraction": number(row.get("peer_query_fraction")),
                "top_keywords": split(row.get("top_keywords")),
                "representative_record_ids": split(row.get("representative_record_ids")),
                "decision_state": "Contributed to surfaced signal" if linked else "Candidate review queue",
                "linked_signal_ids": linked,
            }
            self.candidates.append(view)
            self.candidate_by_id[episode_id] = view

        self.candidates.sort(key=lambda item: item["priority_score"], reverse=True)
        for episode_id in self.evidence_by_episode:
            self.evidence_by_episode[episode_id].sort(
                key=lambda item: (item["representative"], item["date"]), reverse=True
            )

        for row in cluster_rows:
            self.clusters.append({
                "cluster_id": clean(row.get("cluster_id")),
                "category": clean(row.get("signal_category")),
                "topic": CATEGORY_LABELS.get(
                    clean(row.get("signal_category")),
                    clean(row.get("signal_category")).replace("_", " ").title(),
                ),
                "post_count": integer(row.get("unique_post_count")),
                "brands": split(row.get("brands")),
                "keywords": split(row.get("top_keywords")),
                "representative_record_ids": split(row.get("representative_record_ids")),
            })
        self.clusters.sort(key=lambda item: item["post_count"], reverse=True)

    def list_candidates(self, query: dict[str, list[str]]) -> list[dict[str, Any]]:
        rows = list(self.candidates)
        search = clean(query.get("q", [""])[0]).casefold()
        category = clean(query.get("category", [""])[0])
        status = clean(query.get("status", [""])[0])
        decision = clean(query.get("decision_state", [""])[0])
        if search:
            rows = [row for row in rows if search in json.dumps(row, ensure_ascii=False).casefold()]
        if category:
            rows = [row for row in rows if row["category"] == category]
        if status:
            rows = [row for row in rows if row["status"] == status]
        if decision:
            rows = [row for row in rows if row["decision_state"] == decision]
        sort_key = clean(query.get("sort", ["priority"])[0])
        if sort_key == "recent":
            rows.sort(key=lambda item: (item["end_date"], item["priority_score"]), reverse=True)
        elif sort_key == "growth":
            rows.sort(key=lambda item: item["growth_ratio"], reverse=True)
        elif sort_key == "confidence":
            rows.sort(key=lambda item: item["confidence_score"], reverse=True)
        else:
            rows.sort(key=lambda item: item["priority_score"], reverse=True)
        return rows

    def candidate_detail(self, episode_id: str) -> dict[str, Any] | None:
        candidate = self.candidate_by_id.get(episode_id)
        if not candidate:
            return None
        return {**candidate, "evidence": self.evidence_by_episode.get(episode_id, [])}

    def candidate_facets(self) -> dict[str, list[dict[str, Any]]]:
        def counts(key: str) -> list[dict[str, Any]]:
            values = Counter(clean(row.get(key)) for row in self.candidates)
            return [
                {"value": value, "count": count}
                for value, count in sorted(values.items()) if value
            ]
        return {
            "categories": counts("category"),
            "statuses": counts("status"),
            "decisions": counts("decision_state"),
        }

    def audit(self) -> dict[str, Any]:
        clustered = integer(self.metrics.get("overall", {}).get("clustered_mentions"))
        noise = integer(self.metrics.get("overall", {}).get("noise_mentions"))
        return {
            "pipeline_data_loaded": self.loaded,
            "pipeline_data_directory": str(self.data_dir) if self.data_dir else "",
            "candidate_episodes": len(self.candidates),
            "candidate_evidence_records": self.unique_candidate_records,
            "retained_candidate_records": self.retained_candidate_records,
            "curation_exclusions": len(self.exclusions),
            "clusters": len(self.clusters),
            "clustered_mentions": clustered,
            "noise_mentions": noise,
            "coverage": number(self.metrics.get("overall", {}).get("coverage")),
            "noise_rate": number(self.metrics.get("overall", {}).get("noise_rate")),
            "weighted_silhouette": number(
                self.metrics.get("overall", {}).get("weighted_within_category_silhouette")
            ),
            "clusters_by_category": dict(Counter(row["category"] for row in self.clusters)),
            "top_clusters": self.clusters,
            "exclusions": self.exclusions,
            "warnings": self.warnings,
        }
