# MedAlert Portable — start here

This is a runnable local research prototype built on **MedAlert_Corrected_Tool**,
the newer of the two supplied archives. It adds a configurable raw-data pipeline
and OpenAI, Anthropic and Gemini adapters to the existing analyst dashboard.

**Not production-certified, not clinically validated, and not a reproduction of
the unavailable original final scoring pipeline.** Read `METHODOLOGY.md` before
presenting results. Original documentation is retained for provenance only in
`ORIGINAL_README.md`, `RELEASE_NOTES.md`, and `MODEL_GOVERNANCE.md`; this README
supersedes their startup, provider and pipeline claims.

## What was missing from your existing ZIPs?

Both ZIPs were display/review applications reading precomputed CSV/JSON outputs.
Neither contained the final raw-data-to-scored-results pipeline. The Corrected
release also removed an obsolete `train_model.py` that implemented a different
method. The raw Excel workbook alone could not populate their dashboard.

This version supplies that missing pipeline. It does **not** train or fine-tune
an LLM: it uses an existing model for classification and a pretrained local
embedding model for clustering.

## Quick start: see the demo without any API key

Use Python **3.11 or 3.12** on Windows, macOS or Linux. These are intended targets;
only Linux/Python 3.12 was exercised during creation. A modern CPU is enough;
8 GB RAM is a sensible starting point, not a tested minimum. Large datasets
need more RAM. The full installation downloads PyTorch and other dependencies.

Linux/macOS:

```bash
cd MedAlert_Portable
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-pipeline.txt
python launch.py --data runs/demo
```

Windows PowerShell:

```powershell
cd MedAlert_Portable
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-pipeline.txt
.venv\Scripts\python.exe launch.py --data runs/demo
```

Open **http://127.0.0.1:8000** in that computer's browser. The included demo uses
six clearly synthetic posts, not company findings. To regenerate it:

```bash
python pipeline.py examples/synthetic.json --demo --out runs/demo
```

For displaying already prepared results alone, the dashboard and REST adapters
use Python's standard library; pipeline dependencies are not needed. The demo
can therefore be opened with just `python launch.py --data runs/demo`.

## Process a new dataset

### 1. Inspect without sending anything outside the computer

```bash
python pipeline.py "path/to/posts.xlsx" --inspect
```

Supported inputs: CSV, TSV, XLSX, JSON array of records, JSON object containing
a `records` array, JSONL and NDJSON. Nested JSON objects are flattened to dotted
column names. Arbitrary platform-specific nested arrays need an export adapter.
PDF, images, video and audio are not parsed: supply captions/transcripts as text.
UTF-8 is expected for text files; convert other encodings first.

### 2. Confirm mappings and the domain

Common columns such as `body`, `Mention Content`, `created_at`, `Site Name` and
`platform` are recognized. Unrecognized or ambiguous fields require a mapping:

```bash
python configure.py "path/to/posts.xlsx" --output my-config.json
```

This asks which columns represent text, title, transcript, date, platform,
language, engagement, product and source ID. Enter accepts a proposed mapping;
`-` disables an optional field. It does not call an API. You can also copy and
edit `config.example.json` manually:

```json
"columns": {
  "text": "Post Description",
  "title": null,
  "date": "Post Date",
  "source": "Network",
  "engagement": "Total Interactions"
},
"date_format": "%d/%m/%Y"
```

Use `date_format` for ambiguous numeric dates, or they remain unknown. Numeric
Unix timestamps must first be converted to ISO timestamps. An XLSX workbook
defaults to its first sheet; set `sheet` to a name for another one. For JSON,
set `records_key` if the top-level record array has a different name.

Edit the domain and category descriptions for the intended drug class or
industry. The default categories are medicine-focused; a new industry is not
automatically covered by changing the filename. `include_terms`, `exclude_terms`
and `router_keywords` are empty by default to avoid an English-only gate losing
multilingual signals. If enabled, they are literal substring gates and require
language-specific terms and a recall audit of rejected posts.

Reinspect with the chosen config:

```bash
python pipeline.py "path/to/posts.xlsx" --config my-config.json --inspect
```

### 3. Select a provider and an available model

An API key belongs to one provider; it cannot be passed to another provider.
Use developer API credentials, not a ChatGPT/Claude website login. Model IDs
are intentionally not hardcoded: choose one your account can access that
supports text generation and the adapter's JSON request format.

| Provider | MEDALERT_PROVIDER | Key environment variable |
| --- | --- | --- |
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Anthropic Claude | `anthropic` | `ANTHROPIC_API_KEY` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` |

Linux/macOS, for example:

```bash
export MEDALERT_PROVIDER="openai"
export MEDALERT_MODEL="YOUR_AVAILABLE_MODEL_ID"
read -s -p "OpenAI API key: " OPENAI_API_KEY
export OPENAI_API_KEY
```

Windows PowerShell, for example:

```powershell
$env:MEDALERT_PROVIDER = "anthropic"
$env:MEDALERT_MODEL = "YOUR_AVAILABLE_MODEL_ID"
$credential = Read-Host "Anthropic API key" -AsSecureString
$env:ANTHROPIC_API_KEY = [System.Net.NetworkCredential]::new('', $credential).Password
```

For Gemini choose `gemini` and set `GEMINI_API_KEY` in the same way. Keys are
kept in the process environment and are never written to configuration snapshots
or browser JavaScript. Do not put secrets in the ZIP. Use the organisation's
approved secret manager for company operation.

Direct OpenAI Responses, Anthropic Messages and Gemini generateContent are
implemented. Azure OpenAI, Vertex AI, AWS Bedrock, OAuth-only gateways and
arbitrary OpenAI-compatible endpoints need their own adapters. A generic key
cannot imply universal API compatibility. Billing and model permissions remain
the account owner's responsibility.

### 4. Approve external processing and run

Only proceed after your organisation authorizes the provider and dataset use.
The API receives redacted post text, product names, generated record IDs, domain
and category definitions. It does not receive the whole spreadsheet or author
columns. Basic redaction removes URLs, handles and email addresses, **not all
personal data**. Names, locations or health details may remain in free text.
Inspect and de-identify the source appropriately before approving transmission.

```bash
python pipeline.py "path/to/posts.xlsx" --config my-config.json --out runs/study1 --approve-external-processing
```

`batch_size`, `requests_per_minute` and `max_api_calls` constrain each invocation.
The last is a batch-call cap, not a currency budget; transient retries can add
physical requests. Default: 5 posts/batch, 10 batches/minute, 50 batches/run.
Raise the cap deliberately for a large run. After a quota/cap interruption,
rerun the **same command**: validated classifications are reused from checkpoints.
Invalid model output is never silently classified as irrelevant.

A failed or incomplete run cannot be opened by `launch.py`. Changed dataset,
provider, model or configuration requires a new output directory. Stop a process
with Ctrl+C. After an abrupt crash, remove that run's `running.lock` only after
confirming the original process has stopped. Do not run two writers in one folder.

The first real analysis downloads the local multilingual embedding model from
its model repository. Later runs can use the cached model. Company firewalls may
need to permit model downloads or IT can supply a local approved model path in
`embedding_model`. Inference still needs internet access to the selected API.

### 5. Open the results

```bash
python launch.py --data runs/study1
```

This enables deterministic, evidence-grounded exploration without external calls.
To explicitly allow the configured provider to receive retrieved evidence for chat:

```bash
python launch.py --data runs/study1 --enable-llm-chat
```

Switching the provider for chat does not reclassify the dataset. Switching the
classification provider requires a new run, so outputs are not silently mixed.
For your existing final results, pass their original data folder instead; no
reprocessing is required. Do not run the old count-specific release command on
a different dataset expecting exactly 168 clusters or 14 candidates.

## Pipeline and saved outputs

File -> explicit/automatic mapping -> normalization and stable IDs -> exact
duplicate map -> optional scope/router gates -> validated LLM classification
with checkpoints -> local multilingual embeddings -> HDBSCAN within primary
category/product -> time episodes -> heuristic scoring -> dashboard and review.

| Output | Purpose |
| --- | --- |
| `normalized_records.json` | Local original text and input-row/source-ID lineage; sensitive |
| `normalization_issues.json` | Empty text, duplicate map, date and router exclusions |
| `checkpoints.sqlite3` | Default resumable classification database |
| `classifications.json` | Validated provider classifications, not human truth labels |
| `api_audit.jsonl` | Provider/model, batch record IDs and latency; no secrets |
| `config.snapshot.json`, `run.json` | Configuration, isolation signature, state and elapsed time |
| `candidate_signals.csv`, `episode_evidence.csv` | Candidate scores and traceable evidence |
| `cluster_summary.csv`, `clustering_metrics.json` | Discovery inventory and counts |
| `curation_exclusions.csv` | Algorithmic exclusions, despite retained legacy filename |
| `knowledge.json` | Compatible dashboard snapshot |
| `reviews.json` | Per-dataset current analyst decisions |

All recent candidate episodes are surfaced for review in this portable version;
none is claimed to have passed the original manual curation stage. Raw input is
not overwritten. Scores and results depend on input coverage and configuration.

## PostgreSQL: what is actually implemented

The classification checkpoint store uses SQLite locally, with an optional
SQLAlchemy/PostgreSQL backend. Set a connection string for a database your
organisation has provisioned and authorized:

```bash
export DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"
```

The app creates `medalert_classifications` in that database. The default SQLite
database does not require installing a database server. Checkpoint records hold
classification summaries and must be protected as potentially sensitive data.

**This is not a full PostgreSQL conversion:** dashboard snapshots and analyst
reviews remain per-run files. PostgreSQL checkpointing alone does not create
multi-user access, review history, authentication or data governance. A company
deployment should migrate datasets, runs, posts, labels, episodes and append-only
reviews into appropriately access-controlled tables, with migrations and backups.

## Docker option (configuration supplied; container not tested here)

Docker Engine/Desktop must already be installed and permitted by IT. From this
folder, with input files in `inputs/` and provider variables configured:

```bash
docker compose build
docker compose run --rm medalert python pipeline.py examples/synthetic.json --demo --out runs/current
docker compose up
```

For a real file replace the second command with:

```bash
docker compose run --rm medalert python pipeline.py inputs/posts.xlsx --out runs/current --approve-external-processing
```

The Docker configuration mounts `config.example.json`; edit it first. Output and
model caches are persistent volumes/folders. The dashboard is exposed only on
the host's `127.0.0.1:8000`, even though it binds `0.0.0.0` inside the container.
No cloud service or public link is created. For browser chat enablement override
the launch command with `--enable-llm-chat` after data approval.

## Does it need the same LAN?

**No, for independent installations.** Extract the ZIP and run it separately on
each computer. Each computer opens its own localhost page; your computer can be
off. Copy the desired processed run folder if both installations should review
the same snapshot. Their review changes do not synchronize automatically.

**A shared online tool is different.** It needs a company-approved hosted backend,
HTTPS, SSO, role-based access, tenancy isolation, a job queue, shared storage,
backups, audit trails and monitoring. This package is local-only; do not expose
its built-in Python HTTP server to the public internet. No LAN workaround, tunnel,
open firewall port or cloud deployment has been created.

## Tests and known verification limits

```bash
python -m unittest discover -s tests -v
node --check static/app.js
```

Verified in this environment: Linux/Python 3.12; original dashboard regression
and HTTP tests; five ingestion formats; mapping; exact dedup; ambiguous dates;
unknown engagement; label validation; mocked provider extraction/request formats;
SQLite resume; no-date and insufficient-baseline handling; synthetic end-to-end
TF-IDF/HDBSCAN run. See `TEST_REPORT.md` for final counts.

Not verified here: paid/live API calls, real multilingual embedding model download
and quality, PostgreSQL server connectivity, Docker execution, Windows/macOS
installation, large-scale performance, company compliance, detection accuracy.
Your supplied workbook was inspected locally only; it was not sent to any API.
No real company data or API credentials are included in this new ZIP.

Official API references used for adapters:
[OpenAI text generation](https://developers.openai.com/api/docs/guides/text),
[Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create),
[Gemini generateContent](https://ai.google.dev/api/generate-content).
