# MedAlert — company submission package

This release extends MedAlert Portable with PostgreSQL storage for datasets,
runs, normalized posts, classifications, clusters, episodes, signal evidence,
audit records and analyst-review history. The dashboard reads completed results
from the database. JSON/CSV files are now pipeline intermediates and optional
portable exports, not the dashboard's authoritative storage in PostgreSQL mode.

This package includes the original 9,788-row insulin dataset and a PostgreSQL
initialization file containing the completed `insulin-original-v3` analysis:
14 candidate episodes and three surfaced signals. The dashboard opens this
precomputed run without making an LLM API call.

MedAlert remains a research prototype and analyst decision-support tool. It is
not a clinically validated or enterprise-certified safety system. Reprocessing
new datasets uses the configurable portable pipeline included here and may not
reproduce the exact historical insulin results.

## 1. Start on your Ubuntu computer

Prerequisites: Python 3.10+ for the launcher, Docker Engine/Desktop running,
and **Docker Compose v2.24+**. Docker must be usable by your account. The launcher
does not change operating-system permissions or install Docker for you.
Python/PyTorch/PostgreSQL dependencies are installed inside containers.

Extract the ZIP into a new folder. Open a terminal in the extracted
`MedAlert_Company_Submission` folder:

```bash
python3 setup_postgres.py start
```

Or use:

```bash
bash start-postgres.sh
```

This command:

1. Checks Docker and Compose are available.
2. Generates a random database password and a unique Compose project name.
3. Creates local `inputs/`, `imports/`, `backups/`, `secrets/` and configuration.
4. Downloads PostgreSQL 17 and builds the dashboard image.
5. Waits for the database health check.
6. Initializes version 1 of the database schema.
7. Loads the bundled completed insulin analysis on a new database volume.
8. Starts the dashboard and checks its health.

Open **http://127.0.0.1:8000** on the same computer. No API key is needed for
viewing the bundled results. Initial image downloads
require internet; no promise is made about installation time on your network.

Windows: install/start Docker Desktop with Linux containers and Python, then
double-click `start-postgres.bat` or run `py -3 setup_postgres.py start`.
macOS: Docker Desktop plus `python3 setup_postgres.py start`.

The original source workbook is included at
`inputs/Insulin Data for Hackathon.xlsx`. The database initialization file at
`database/initial_data.sql` contains the records needed by the dashboard's
completed analysis view. This ZIP does not include PostgreSQL binaries; Docker downloads the official
image. Corporate proxies may need IT configuration for Docker registries, PyPI,
model downloads and the selected LLM API. The app and worker run as a non-root
container user; the PostgreSQL service uses the official image's startup.

## 2. Move existing MedAlert results into PostgreSQL (no LLM reprocessing)

Copy your **prepared results folder** into `imports/`, for example:

```text
MedAlert_Company_Submission/
  imports/
    insulin-results/
      knowledge.json
      candidate_signals.csv
      episode_evidence.csv
      cluster_summary.csv
      clustering_metrics.json
      project_metadata.json
      curation_exclusions.csv
      final_signal_evidence.csv     (optional)
      reviews.json                   (optional)
      normalized_records.json        (optional Portable output)
      classifications.json           (optional Portable output)
```

Then run:

```bash
python3 setup_postgres.py import insulin-results --run-id insulin-original
```

`knowledge.json`, `candidate_signals.csv`, `episode_evidence.csv` and
`cluster_summary.csv` are required. Inconsistent IDs/foreign-key links cause
publication to fail; partially imported results are not served. Repeating an
identical import is safe and does not duplicate results or reviews. A different
package under an already completed run ID is rejected: use a new run ID.

An existing `reviews.json` is migrated once into review events. It holds only
current decisions, so earlier overwritten history cannot be reconstructed.
If normalized original posts/classifications are absent, only supplied evidence
and results can be imported; missing original text is explicitly marked. The
original company workbook is bundled in `inputs/` for this authorized
submission. Do not redistribute it outside the approved company team.

After import the web service restarts and selects the latest completed non-demo
run unless `MEDALERT_RUN_ID` is pinned in `.env`. To choose an older run, list runs,
edit `MEDALERT_RUN_ID` in `.env`, and run `start` again:

```bash
python3 setup_postgres.py list
python3 setup_postgres.py check
```

## 3. Process a new raw social-media dataset

Put the source file inside `inputs/`. Review/edit `config.example.json`: set
column mappings, dates, domain and category definitions. Existing CSV/TSV/XLSX/
JSON/JSONL support and the multilingual pipeline are retained. See
`PORTABLE_README.md` for ingestion details and `METHODOLOGY.md` for scoring limits.

Inspect first, without an LLM call:

```bash
python3 setup_postgres.py process posts.xlsx --inspect
```

This first worker command builds the larger pipeline image, including PyTorch,
sentence-transformers, pandas and scikit-learn. Viewing the bundled completed
analysis does not need those larger pipeline packages.

Edit the generated `.env` (hidden on Linux; Ctrl+H in the file manager). Set:

```text
MEDALERT_PROVIDER=gemini
MEDALERT_MODEL=YOUR_AVAILABLE_MODEL_ID
```

Place the corresponding developer API key as the only content of the matching
file. Leave unused files empty:

| Provider setting | Secret file |
| --- | --- |
| `gemini` | `secrets/gemini_api_key.txt` |
| `openai` | `secrets/openai_api_key.txt` |
| `anthropic` | `secrets/anthropic_api_key.txt` |

The adapters are unchanged from the Portable release; account/model access and
live API compatibility still require your validation. Do not distribute the
generated `secrets/` folder or put keys into source files. The launcher gives
the secrets directory host mode 0700 on Unix; files are readable inside only
the containers granted those mounts. Windows users must protect the folder with
Windows file permissions. Mounted secrets are not encrypted host files.

Only after company approval for sending minimized post text to that provider:

```bash
python3 setup_postgres.py process posts.xlsx --run-name study1 --approve-external-processing
```

The pipeline stages normalized posts and the run in PostgreSQL; classification
checkpoints also go to PostgreSQL. After successful clustering/scoring, all result
tables are published atomically. Intermediate files remain in the persistent
worker volume, allowing resumption and export. API errors stop the run; rerun
the same command to reuse checkpoints. Raise `max_api_calls` deliberately for
larger runs. Changed input/config/provider needs a new `--run-name`.

The API receives minimized post text, product names and the configured task;
basic redaction is not complete de-identification. No fine-tuning is performed.
The first real embedding run downloads a model unless IT supplies a local path.
The dashboard does not scrape social platforms or accept browser uploads; new
files are supplied through `inputs/` and the command above.

To permit external LLM chat as well, set `MEDALERT_ENABLE_CHAT=true` in `.env`
and rerun `start`. Otherwise the guided/deterministic analyst remains available
and does not send retrieved evidence externally.

## 4. What PostgreSQL now stores

| Table | Role |
| --- | --- |
| `ma_schema_versions` | Schema version gate; fresh initialization is repeatable |
| `ma_datasets` | Dataset identities and names |
| `ma_runs` | Configuration, run state, completion time and snapshot metadata |
| `ma_posts` | Canonical normalized text, dates, source, language and engagement |
| `ma_labels` | Classification results linked to posts |
| `medalert_classifications` | Resumable LLM cache, created when classification is used |
| `ma_clusters` | Semantic cluster records |
| `ma_episodes` | Temporal candidates, category, status and priority |
| `ma_evidence` | Episode-to-post links with evidence metadata |
| `ma_signals` | Surfaced candidates and score details |
| `ma_signal_evidence` | Signal-to-post links |
| `ma_audits` | Normalization, exclusion and successful batch audit entries |
| `ma_review_targets` | Valid reviewable items scoped to a run |
| `ma_review_events` | Append-only review changes with actor label and timestamp |

IDs, joins, status and selected searchable fields are relational columns;
flexible structured metadata uses PostgreSQL JSONB. Composite foreign keys
prevent evidence/reviews from silently crossing runs. Published runs are immutable
through the importer; repeated identical imports preserve existing review history.

The dashboard loads one immutable run from SQL into memory and filters it there.
Reviews refresh from SQL on data requests. This removes file dependence, but it
is **not** yet SQL pagination/full-text search for millions of posts. Concurrent
reviews are appended as events rather than replacing a shared JSON file. The
latest event wins for the current decision; all earlier events remain queryable.
Actor labels are local configuration, not verified login identities.

Full review history is available at `/api/review-history` on the local app, or:

```bash
docker compose run --rm web python db_manage.py history --run-id insulin-original
```

## 5. Stop, back up and restore

```bash
python3 setup_postgres.py stop
python3 setup_postgres.py start
python3 setup_postgres.py backup
```

`stop` preserves all Docker volumes. `backup` creates a PostgreSQL custom-format
dump in `backups/`. It includes published data, run records, checkpoints and
review events in the selected database. It does not include source spreadsheets,
API secrets, configuration, model caches or incomplete worker files: preserve
those separately when needed. Copy completed backups to secure off-computer storage.

Restore a trusted backup into a **new database**, leaving the current one intact:

```bash
python3 setup_postgres.py restore backups/YOUR_BACKUP.dump
```

The command prints the new database name. Set `MEDALERT_DATABASE` to that name
in `.env`, then run `start`. A failed restore is not selected automatically.
Do not use `docker compose down -v` unless you intend to delete stored data.
Do not regenerate a database password over an existing volume; restore the
matching `secrets/`, `.env` and `setup-state.json` configuration instead.

## 6. Direct use with an existing company PostgreSQL database

IT can provision a dedicated PostgreSQL database and supply `DATABASE_URL`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-db.txt
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/DB?sslmode=require'
python db_manage.py init
python db_manage.py import /path/to/prepared/results --run-id insulin-original
export MEDALERT_RUN_ID=insulin-original
python db_start.py
```

Use your approved secret mechanism rather than entering a real password into
shell history. `db_manage.py init` creates only the `ma_*` application tables
and the schema version entry; it does not drop databases or existing records.
New schema versions need explicit future migrations; this package contains
version 1 only and rejects unrecognized versions. The older optional checkpoint
table is compatible and is not dropped.

## Verification and deployment boundaries

55 automated tests passed in this environment, including database import,
idempotency, row counts, rollback on broken links, run isolation, review persistence,
legacy-review migration and dashboard loading without source files. Database
runtime tests used SQLite with foreign keys enabled; PostgreSQL table definitions
were compiled and checked. Python compilation, JavaScript syntax and YAML parsing
also passed. See `POSTGRES_TEST_REPORT.md`.

**Docker and a live PostgreSQL server were unavailable here.** Container startup,
PostgreSQL locking/JSONB execution, pg_dump/restore and OS-specific installation
have not been exercised end-to-end. The supplied health/check commands verify
the actual installation on your computer; the tests are not a claim of deployment
certification. No company data was sent to an API during development.

The app binds only host localhost, and PostgreSQL has no published host port.
Each computer can run an independent installation without a shared LAN. Copies
do not synchronize with each other. A shared company service still needs IT
hosting, HTTPS, SSO, authorization, tenancy separation and monitoring. The local
Compose database role owns the database for easy setup; production should split
migration/runtime privileges and restrict access. Review history is append-only
through application code, not tamper-proof against a database administrator.

Official references:
[Compose startup health checks](https://docs.docker.com/compose/how-tos/startup-order/),
[Compose secret mounts](https://docs.docker.com/compose/how-tos/use-secrets/),
[PostgreSQL backups](https://www.postgresql.org/docs/17/app-pgdump.html).
