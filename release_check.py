#!/usr/bin/env python3
"""Validate a MedAlert deployment against the pipeline files it actually loads."""

from __future__ import annotations

import argparse
import math
import sys

import app


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def validate_score_tree(
    value: object, path: str, errors: list[str], signal_id: str
) -> None:
    """Validate numeric score leaves while allowing nested component maps."""
    if isinstance(value, dict):
        for component, component_value in value.items():
            validate_score_tree(
                component_value,
                f"{path}.{component}" if path else str(component),
                errors,
                signal_id,
            )
        return
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        fail(errors, f"{signal_id} has non-numeric score at {path}: {value!r}")
        return
    if not math.isfinite(numeric) or not 0 <= numeric <= 1:
        fail(errors, f"{signal_id} has invalid score at {path}: {value!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MedAlert release/data checks")
    parser.add_argument("--expected-source-records", type=int)
    parser.add_argument("--expected-clusters", type=int)
    parser.add_argument("--expected-candidates", type=int)
    parser.add_argument("--expected-candidate-records", type=int)
    parser.add_argument("--expected-evidence-records", type=int)
    parser.add_argument("--expected-signals", type=int)
    args = parser.parse_args()

    repo = app.REPO
    errors: list[str] = []
    if repo.load_error:
        fail(errors, f"Data loading failed: {repo.load_error}")
    if not repo.pipeline.loaded:
        fail(errors, "Candidate pipeline data is not loaded")
    if repo.summary.get("source_records", 0) <= 0:
        fail(errors, "Source-record count is unavailable; add project_metadata.json or a source dataset")
    if repo.pipeline.data_dir:
        for filename in (
            "candidate_signals.csv",
            "episode_evidence.csv",
            "cluster_summary.csv",
            "clustering_metrics.json",
            "curation_exclusions.csv",
        ):
            if not (repo.pipeline.data_dir / filename).is_file():
                fail(errors, f"Required pipeline output is missing: {filename}")

    expected = {
        "source_records": args.expected_source_records,
        "semantic_clusters": args.expected_clusters,
        "candidate_episodes": args.expected_candidates,
        "candidate_evidence_records": args.expected_candidate_records,
        "evidence_records": args.expected_evidence_records,
        "surfaced_signals": args.expected_signals,
    }
    for key, wanted in expected.items():
        actual = repo.summary.get(key)
        if wanted is not None and actual != wanted:
            fail(errors, f"{key}: expected {wanted}, loaded {actual}")

    signal_ids = set(repo.raw_by_id)
    candidate_ids = set(repo.pipeline.candidate_by_id)
    if len(signal_ids) != len(repo.signals):
        fail(errors, "Surfaced signal IDs are missing or duplicated")
    if len(candidate_ids) != len(repo.pipeline.candidates):
        fail(errors, "Candidate episode IDs are missing or duplicated")

    for signal in repo.knowledge.get("signals", []):
        signal_id = signal.get("signal_id", "<missing>")
        if not signal.get("evidence"):
            fail(errors, f"{signal_id} has no grounding evidence")
        for score_name, value in signal.get("scores", {}).items():
            validate_score_tree(value, score_name, errors, signal_id)

    for candidate in repo.pipeline.candidates:
        episode_id = candidate["episode_id"]
        evidence = repo.pipeline.evidence_by_episode.get(episode_id, [])
        if not evidence:
            fail(errors, f"{episode_id} has no evidence rows")
        record_ids = [row["record_id"] for row in evidence]
        if len(record_ids) != len(set(record_ids)):
            fail(errors, f"{episode_id} contains duplicate evidence record IDs")
        unknown_links = set(candidate.get("linked_signal_ids", [])) - signal_ids
        if unknown_links:
            fail(errors, f"{episode_id} links to unknown signals: {sorted(unknown_links)}")

    # Systemic product/entity regression: every returned result must explicitly
    # carry the entity in its product/brand metadata. This prevents recurrence
    # of the Toujeo-to-Lantus substitution for any product in a future dataset.
    for entity in sorted(repo.entity_names):
        signals, _ = repo.retrieve(entity)
        candidates, _ = repo.retrieve_candidates(entity)
        if not signals and not candidates:
            fail(errors, f"Entity {repo.entity_names[entity]!r} cannot retrieve any result")
        for signal in signals:
            if entity not in repo._signal_entity_keys(signal):
                fail(errors, f"Entity {entity!r} incorrectly retrieved {signal['signal_id']}")
        for candidate in candidates:
            if entity not in repo._candidate_entity_keys(candidate):
                fail(errors, f"Entity {entity!r} incorrectly retrieved {candidate['episode_id']}")

    print("MEDALERT RELEASE CHECK")
    print("=" * 72)
    for key in expected:
        print(f"{key:30} {repo.summary.get(key, 0):>8}")
    print(f"{'indexed products/devices':30} {len(repo.entity_names):>8}")
    print(f"{'pipeline warnings':30} {len(repo.pipeline.warnings):>8}")
    if repo.pipeline.warnings:
        for warning in repo.pipeline.warnings:
            print(f"WARNING: {warning}")
    if errors:
        print("\nFAILED")
        for message in errors:
            print(f"- {message}")
        raise SystemExit(1)
    print("\nPASSED: data, evidence links, scores, IDs and entity routing are consistent.")


if __name__ == "__main__":
    main()
