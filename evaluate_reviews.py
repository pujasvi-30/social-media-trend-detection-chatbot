#!/usr/bin/env python3
"""Calculate honest human-review metrics for ranked candidate episodes."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from pipeline_data import candidate_data_directories


ROOT = Path(__file__).resolve().parent
DECIDED_STATUSES = {"Confirmed signal", "Not a signal"}


def candidate_id(row: dict[str, Any]) -> str:
    """Support the current episode_id schema and older signal_id exports."""
    return str(row.get("episode_id") or row.get("signal_id") or "").strip()


def calculate_metrics(
    candidates: list[dict[str, Any]], reviews: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    ranked_ids = [candidate_id(row) for row in candidates]
    if any(not item_id for item_id in ranked_ids):
        raise ValueError("candidate_signals.csv contains a row without episode_id")
    if len(ranked_ids) != len(set(ranked_ids)):
        raise ValueError("candidate_signals.csv contains duplicate episode IDs")

    rank = {item_id: index + 1 for index, item_id in enumerate(ranked_ids)}
    reviewed = [(item_id, value) for item_id, value in reviews.items() if item_id in rank]
    confirmed = [item for item in reviewed if item[1].get("status") == "Confirmed signal"]
    watch = [item for item in reviewed if item[1].get("status") == "Watch"]
    rejected = [item for item in reviewed if item[1].get("status") == "Not a signal"]

    result: dict[str, Any] = {
        "candidate_episodes": len(candidates),
        "reviewed": len(reviewed),
        "confirmed": len(confirmed),
        "watch": len(watch),
        "rejected": len(rejected),
        "review_coverage": len(reviewed) / len(candidates) if candidates else 0,
        "precision_among_decided": (
            len(confirmed) / (len(confirmed) + len(rejected))
            if confirmed or rejected
            else None
        ),
    }

    for requested_k in (10, 25, 50):
        effective_k = min(requested_k, len(candidates))
        top_reviewed = [item for item in reviewed if rank[item[0]] <= effective_k]
        top_decided = [
            item for item in top_reviewed if item[1].get("status") in DECIDED_STATUSES
        ]
        top_confirmed = [
            item for item in top_decided if item[1].get("status") == "Confirmed signal"
        ]
        result[f"effective_k_at_{requested_k}"] = effective_k
        result[f"reviewed_at_{requested_k}"] = len(top_reviewed)
        result[f"decided_at_{requested_k}"] = len(top_decided)
        result[f"confirmed_at_{requested_k}"] = len(top_confirmed)
        result[f"review_coverage_at_{requested_k}"] = (
            len(top_reviewed) / effective_k if effective_k else 0
        )
        result[f"precision_among_decided_at_{requested_k}"] = (
            len(top_confirmed) / len(top_decided) if top_decided else None
        )
        # Conventional precision@k requires complete final judgements for the
        # available top-k set. Do not count unreviewed/Watch items as negatives.
        result[f"precision_at_{requested_k}"] = (
            len(top_confirmed) / effective_k
            if effective_k and len(top_decided) == effective_k
            else None
        )
    return result


def main() -> None:
    candidates_path = next(
        (
            directory / "candidate_signals.csv"
            for directory in candidate_data_directories(ROOT, None)
            if (directory / "candidate_signals.csv").is_file()
        ),
        None,
    )
    if candidates_path is None:
        raise FileNotFoundError(
            "candidate_signals.csv was not found; set MEDALERT_PIPELINE_DATA "
            "to the pipeline data directory"
        )
    reviews_path = ROOT / "data" / "reviews.json"
    with candidates_path.open(newline="", encoding="utf-8-sig") as handle:
        candidates = list(csv.DictReader(handle))
    reviews = (
        json.loads(reviews_path.read_text(encoding="utf-8"))
        if reviews_path.exists()
        else {}
    )
    if not isinstance(reviews, dict):
        raise ValueError("reviews.json must contain an object keyed by episode ID")
    print(json.dumps(calculate_metrics(candidates, reviews), indent=2))


if __name__ == "__main__":
    main()
