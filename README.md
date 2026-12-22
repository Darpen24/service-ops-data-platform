# Service Operations Data Platform

[![quality](https://github.com/Darpen24/service-ops-data-platform/actions/workflows/quality.yml/badge.svg)](https://github.com/Darpen24/service-ops-data-platform/actions/workflows/quality.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A reference implementation of ticket and SLA reporting for IT service teams. It loads service desk tickets into PostgreSQL, checks them and builds reporting tables that answer questions such as:

- How often do we miss our SLA, by priority and by team?
- How long do tickets take to resolve?
- Which problems keep coming back?
- How does ticket volume change from day to day?

Everything needed for the local version is open source and runs on your own machine or server.

**Status:** runs end to end on a made-up sample of 25 tickets. It has not been deployed for a client. See [known gaps](#known-gaps).

## Architecture

```mermaid
flowchart LR
    S[Synthetic ticket files] --> L[Sample loader]
    L --> R[(PostgreSQL raw)]
    R --> D[dbt models and tests]
    D --> M[Reporting tables]
    S --> P[Audited pipeline]
    P --> T[(PostgreSQL staging)]
    P --> Q[(Quarantine and run log)]
```

The audited pipeline and the reports are two separate paths today. Joining them is the next change.

## What works today

| Part | Status |
| --- | --- |
| Synthetic ticket generator (JSON, CSV, Parquet) | Works, tested |
| PostgreSQL schema, sample loader and 20 analysis queries | Works, tested |
| Pipeline with run log, watermark and quarantine | Works, tested |
| dbt models, tests and reporting tables | Works, built in CI |
| CI: tests, linting, types, SQL checks, dbt build, secret scan | Works |
| Snowflake, Databricks and Terraform files | Design only, never run in a cloud account |
| Dashboard | Not built |
| Scheduling and alerts | Not built |

## Known gaps

- **SLA breaches are undercounted.** Open tickets that are already past their deadline are not counted as breached.
- **New tickets do not reach the reports.** The pipeline writes to `staging`, while the reports read from `raw`.
- **Sample data only.** There is no import from Jira Service Management or another help desk yet.
- **Local setup only.** Secret management, backups, access roles and personal data deletion rules are not included.

## Requirements

- Python 3.12
- Docker with Docker Compose v2, for PostgreSQL
- PowerShell 7+ on Windows, or Bash and `make` on macOS and Linux

## Setup

Windows PowerShell:

```powershell
./scripts/setup.ps1
```

Bash:

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,dbt]"
cp .env.example .env
```

The password in `.env.example` is for local use only. Change it before sharing or deploying. See [PROJECT_SETUP.md](PROJECT_SETUP.md) for troubleshooting.

## Load the sample data and build the reports

In Bash, with the virtual environment active:

```bash
set -a; . ./.env; set +a
docker compose up -d --wait
python -m service_ops database initialise
python -m service_ops database load-sample
cp dbt/service_ops/profiles.yml.example dbt/service_ops/profiles.yml
dbt build --project-dir dbt/service_ops --profiles-dir dbt/service_ops
```

The reporting tables are created in the `dbt_analytics` schema. The main ones are `mart_sla_analysis`, `mart_team_performance`, `mart_category_recurrence` and `mart_service_operations_daily`.

To run the audited pipeline and see its run history:

```bash
python -m service_ops pipeline run-pipeline
python -m service_ops pipeline show-status
```

To generate a larger set of made-up tickets:

```bash
python -m service_ops generate --count 1000 --seed 42 --output-directory data/raw/generated
```

## Development

| Task | PowerShell | Bash / Make |
| --- | --- | --- |
| All checks, no database needed | `./scripts/check.ps1` | `make check` |
| Tests | `./scripts/check.ps1` | `make test` |
| Start PostgreSQL | `docker compose up -d --wait` | `make up` |
| Stop PostgreSQL | `docker compose down` | `make down` |

Database tests are skipped unless `POSTGRES_HOST` is set.

## Documentation

- [PostgreSQL design](docs/architecture/phase-02-postgresql.md)
- [Ingestion pipeline](docs/architecture/ingestion-pipeline.md)
- [Optional cloud adapters](docs/architecture/cloud-adapters.md)
- [Source data dictionary](docs/data_dictionary/phase-01-source-data.md)
- [Design decisions](DECISIONS.md)
- [Implementation log](IMPLEMENTATION_LOG.md)

## Related repositories

- [incident-triage-agent](https://github.com/Darpen24/incident-triage-agent): sorts tickets and drafts replies from runbooks
- [runbook-rag](https://github.com/Darpen24/runbook-rag): answers questions from runbooks and cites its sources

See [contributing](CONTRIBUTING.md) and [security](SECURITY.md). Licensed under [MIT](LICENSE).
