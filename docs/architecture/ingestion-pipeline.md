# Ingestion pipeline

`python -m service_ops pipeline run-pipeline` reads the typed Parquet sample.
`python -m service_ops pipeline import-csv` reads a CSV export through a mapping file. Both check each
ticket, write valid tickets to `staging.ticket_ingest` and record the run in PostgreSQL. The dbt model
`stg_tickets` then picks the latest staged version of each ticket for the reports.

## How it handles problems

- **Audit record:** `audit.pipeline_runs` stores the batch, checksum, counts, outcome, error and the
  watermark before and after the run.
- **Watermark:** `audit.pipeline_watermarks` only moves forward inside the successful staging
  transaction. If the write fails, it rolls back and the run is recorded as failed.
- **Safe reruns:** `(batch_id, ticket_id)` identifies a staged record and a checksum detects changes.
  In the sample pipeline, a corrected ticket is picked up when its `updated_at` is newer than the
  watermark. A CSV file can hold older tickets that were never imported, so the import compares each
  ticket with its latest staged version instead of using the watermark.
- **Quarantine:** invalid records go to `audit.quarantine_records` with the rule, reason and original
  payload, while valid records continue. CSV rows that cannot be read store only their row number and
  ticket key, because the row can contain personal data. A deletion rule is still needed for real data.

## Timestamps

Source files store ISO-8601 text. `service_ops.ingestion.pipeline.parse_timestamp` accepts those
strings or datetimes, rejects values without a timezone and returns UTC datetimes.

CSV dates have no time zone, so the mapping file has to name one. Dates are converted to UTC.
