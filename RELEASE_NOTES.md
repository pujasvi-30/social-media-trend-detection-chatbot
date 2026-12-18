# MedAlert final prototype release

## Correctness release — 4 September 2026

- Reworked `evaluate_reviews.py` for the current `episode_id` candidate schema.
- Prevented partially reviewed candidates from being silently counted as false
  positives in precision-at-k; conventional precision-at-k is now reported only
  after the complete available top-k set has a final decision.
- Added effective-k, review-coverage, confirmed-count and precision-among-decided
  metrics for transparent partial-review reporting.
- Ignored malformed curation exclusions with blank record IDs or reasons and
  emitted an audit warning instead of inflating the exclusion count.
- Added the explicit `last_post_date` API field and used it for recent sorting;
  retained `week` temporarily for compatibility with older clients.
- Added HTTP 411 handling for POST requests without `Content-Length` and strict
  integer validation for that header.
- Removed the redundant token-length condition.
- Removed obsolete experimental `train_model.py`, whose weekly prototype and
  scoring formula are not part of the final MedAlert pipeline.
- Expanded the regression suite from 26 to 30 tests.

## Release scope

This package is the presentation-ready local prototype for the current MedAlert pipeline. It displays the high-priority surfaced layer, the complete candidate review queue, semantic-cluster and curation audits, supporting evidence, analyst review capture, deterministic guided exploration, and optional grounded Gemini answers.

## Correctness fixes in this release

- Replaced word-overlap-only product routing with a dataset-derived product/device index.
- Product questions can no longer silently substitute an unrelated top-priority signal.
- Candidate-only products remain candidates and are not presented as surfaced or validated signals.
- Multi-word product names use the most specific match.
- Direct product questions prioritize title and primary-product matches over episodes where the product appears only as a secondary comparison.
- Conservative single-word typo matching supports errors such as `tujeo` for `Toujeo`.
- Gemini receives only entity-compatible retrieved context.
- Gemini responses with unknown IDs, no citations, an empty answer, or products outside the retrieved context are rejected and replaced by the deterministic grounded response.
- Gemini quota, availability, parsing, and validation failures preserve correct entity routing.
- Gemini client lifetime is managed explicitly to prevent premature HTTP-client closure.
- Gemini citation IDs are normalized case-insensitively, and omitted citation arrays are populated from the already checked retrieval context.
- Unnecessary automatic-function-calling configuration was removed from non-tool chat requests.
- Gemini fallback causes are printed in the server terminal and validation failures are described accurately in the UI.
- Zero surfaced signals is accepted as a valid result for future datasets.
- Candidate-detail and review-export endpoints now respect data-readiness checks.
- Static-file path traversal is blocked using resolved path containment.
- Concurrent review writes are serialized and saved atomically.
- Candidate grammar and frontend filtering cleanup were applied.

## Verification performed

- 26 automated unit and HTTP integration tests.
- Python compilation checks for backend, data loader, release checker, and tests.
- JavaScript syntax validation.
- Startup and data-discovery checks.
- Entity-routing regression checks across every product/device in the loaded fixture.
- ZIP integrity verification before delivery.

The included fixture is deliberately small and is used only for repeatable software tests. Run `release_check.py` against the company pipeline directory to verify the real 9,788-post run and its expected 168 clusters, 14 candidate episodes, 60 unique candidate evidence records, 20 retained evidence records, and 3 surfaced signals.

## Intended status

This is a robust hackathon/company-review prototype. Production deployment still requires organizational authentication, role-based authorization, managed secrets, HTTPS, persistent multi-user storage such as PostgreSQL, monitoring, backups, and company-approved governance. These deployment controls do not need to be completed for the local demonstration.
