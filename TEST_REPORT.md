# Verification report — 5 September 2026

Base: supplied MedAlert_Corrected_Tool, chosen because it contains the newer
correctness fixes and removes the obsolete alternate training script.

- 43 automated tests passed on Linux/Python 3.12, pandas 2.2.3,
  scikit-learn 1.8.0 and SQLAlchemy 2.0.52.
- Original dashboard, HTTP endpoints, data loading, citation checks, review
  evaluation and entity-specific retrieval regression coverage retained.
- The old test that automatically attached citations to an uncited LLM answer
  was changed deliberately: uncited answers are now rejected, not retroactively cited.
- Five input formats exercised using generated fixtures: CSV, TSV, XLSX, JSON,
  JSONL. TSV and NDJSON share their respective parser paths with CSV/JSONL.
- New tests cover mappings, unknown engagement, invalid/ambiguous dates, exact
  duplicates, preservation of dose/negation differences, basic redaction, provider
  request/extraction shapes, invalid label rejection and truncated responses.
- SQLite checkpoint test confirms a repeat classification uses zero new API calls
  under mocked transport; no live external request was used.
- Synthetic end-to-end run: 6 input rows, 1 HDBSCAN cluster, 1 watchlist candidate,
  4 supporting records and 2 clustering exclusions. No claim of detection accuracy.
- Generated knowledge package loads successfully in the existing dashboard backend
  with no pipeline warnings. JavaScript syntax and Python compilation pass.
- Supplied company XLSX inspected locally: 9,788 source rows; 7,647 unique nonempty
  normalized texts, all dated, with 2,141 exact duplicate rows collapsed. This
  is full-file deduplication before routing, so do not compare it directly to
  the older routed candidate pool's counts. No company post was sent to an API.
- Docker Compose parses successfully. Docker is not available in this runtime,
  so no image build or container smoke test was performed.

Not tested: live OpenAI/Anthropic/Gemini model compatibility and quotas; real
sentence-transformer model download/inference; PostgreSQL server; Windows/macOS;
browser visual QA; large dataset throughput; classification/cluster accuracy;
organisational security, privacy or clinical validation.

This package is suitable for a controlled pilot and further evaluation, not a
claim of production readiness. Requirements use version ranges rather than a
fully resolved cross-platform lockfile; reproduce and pin dependencies during
the company's deployment qualification.
