# MedAlert – Deployment Guide

This guide explains how to install and run MedAlert, configure its database, process new datasets and manage stored results.

## 1. Requirements

Before starting, make sure you have:

- Python 3.10 or later
- Docker Engine or Docker Desktop
- Docker Compose v2.24 or later
- An active internet connection for downloading dependencies and container images

Docker must be running and accessible from your account.

## 2. Starting the application

Extract the project and open a terminal in its root directory.

For Linux:

```bash
python3 setup_postgres.py start
```

Alternatively:

```bash
bash start-postgres.sh
```

For Windows:

```bash
py -3 setup_postgres.py start
```

You can also use `start-postgres.bat`.

The startup process checks the Docker installation, prepares the local configuration, creates the PostgreSQL database, initializes the schema and starts the application.

Once startup is complete, open:

http://127.0.0.1:8000

The application runs locally on your computer.

## 3. Processing a new dataset

Place the dataset inside the `inputs/` directory.

MedAlert supports CSV, TSV, XLSX, JSON and JSONL input formats.

Before processing, review `config.example.json` and configure the appropriate column mappings, dates, domains and categories.

To inspect a dataset without making an LLM API call, run:

```bash
python3 setup_postgres.py process posts.xlsx --inspect
```

Replace `posts.xlsx` with your input filename.

## 4. Configuring an LLM provider

MedAlert supports configurable provider integrations.

Open the generated `.env` file and configure the provider:

```text
MEDALERT_PROVIDER=gemini
MEDALERT_MODEL=YOUR_AVAILABLE_MODEL_ID
```

Place the corresponding API key in its designated file:

| Provider | Secret file |
|---|---|
| Gemini | `secrets/gemini_api_key.txt` |
| OpenAI | `secrets/openai_api_key.txt` |
| Anthropic | `secrets/anthropic_api_key.txt` |

Keep API keys private. Never commit the `.env` file or `secrets/` directory to GitHub.

Before processing data through an external provider, ensure that the data-sharing arrangements are appropriate and approved.

To start processing:

```bash
python3 setup_postgres.py process posts.xlsx --run-name study1 --approve-external-processing
```

Processing uses the configured pipeline and stores its results in PostgreSQL.

A changed input, configuration or provider should use a new run name.

## 5. Database management

MedAlert uses PostgreSQL to store datasets, processing runs, posts, classifications, clusters, episodes, signal evidence and analyst-review history.

Useful commands:

**Check the application:**

```bash
python3 setup_postgres.py check
```

**List available runs:**

```bash
python3 setup_postgres.py list
```

**View review history:**

```bash
docker compose run --rm web python db_manage.py history --run-id YOUR_RUN_ID
```

The dashboard retrieves completed results from PostgreSQL. Review changes are maintained as events, preserving previous review decisions.

## 6. Stopping and restarting

To stop the application:

```bash
python3 setup_postgres.py stop
```

To start it again:

```bash
python3 setup_postgres.py start
```

Stopping the application preserves its Docker volumes and stored database information.

Avoid using `docker compose down -v` unless you intentionally want to remove the stored volumes and their data.

## 7. Backups and restoration

To create a database backup:

```bash
python3 setup_postgres.py backup
```

Backups are stored in the `backups/` directory.

To restore a backup into a new database:

```bash
python3 setup_postgres.py restore backups/YOUR_BACKUP.dump
```

Follow the database name and configuration instructions printed by the restore command.

Keep backups in a secure location. Database backups do not automatically include source datasets, API keys, configuration files or model caches.

## 8. Using an existing PostgreSQL database

For installations using an externally provisioned PostgreSQL database, configure the connection through `DATABASE_URL`.

Example:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-db.txt
```

Set the database connection using an approved secret-management method:

```bash
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/DB?sslmode=require'
```

Initialize the application tables:

```bash
python db_manage.py init
```

Start the application:

```bash
python db_start.py
```

Do not enter real database credentials directly into public files or commit them to version control.

## 9. Testing and deployment considerations

The project includes automated tests covering database operations, importing, review persistence, data consistency and dashboard behaviour.

The development test report documents the checks performed and their results.

However, passing automated tests does not establish production readiness. Deployment with a live PostgreSQL server, container startup, database restoration and operating-system-specific configurations requires additional validation.

MedAlert is a research prototype and analyst decision-support tool. It has not been clinically validated or certified for production safety operations.

A production deployment would additionally require appropriate authentication, authorization, secure hosting, HTTPS, monitoring and access controls.
