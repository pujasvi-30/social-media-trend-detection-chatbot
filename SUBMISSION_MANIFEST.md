# MedAlert company submission manifest

## Included

- Application source code and browser dashboard
- Dockerfile and Docker Compose configuration
- PostgreSQL schema and precomputed `insulin-original-v3` database seed
- Original 9,788-row source workbook (`inputs/Insulin Data for Hackathon.xlsx`)
- Configurable processing pipeline for CSV, TSV, XLSX, JSON and JSONL inputs
- Gemini, OpenAI and Anthropic provider adapters
- Dependency lists, methodology, model-governance notes and startup instructions
- Synthetic demo fallback and empty API-key examples

## Intentionally excluded

- API keys and generated database passwords
- Machine-specific `.env` and `setup-state.json`
- Docker volumes, model caches and local backups
- Office lock files, Python caches, logs and duplicate development archives
- Timing experiments, intermediate training files and superseded tool ZIPs

## Expected bundled result

After first startup, `/api/summary` should report PostgreSQL storage, run ID
`insulin-original-v3`, 9,788 source records, 14 candidate episodes, 168 semantic
clusters and three surfaced signals (one emerging and two watchlist).

The source-record total is analysis metadata. The database stores the evidence
records used by the dashboard, while the complete source workbook remains in
`inputs/` for authorized inspection or reprocessing.

## Integrity hashes (SHA-256)

- `inputs/Insulin Data for Hackathon.xlsx`:
  `bde6e9f95989a19ba87ecfc5796c8525027c40db3ec9e289dee2159f48ce8de9`
- `database/initial_data.sql`:
  `45a787f15ad3ac459d7b0c93d4290b6bf1c0b0b6eaf6240c1f87ba3433cf940e`
