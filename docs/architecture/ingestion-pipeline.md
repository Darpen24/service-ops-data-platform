# Ingestion pipeline

`python -m service_ops pipeline run-pipeline` reads the typed Parquet sample, checks each ticket and
writes valid tickets to `staging.ticket_ingest`. Every run is recorded in PostgreSQL.

## How it handles problems

- **Audit record:** `audit.pipeline_runs` stores the batch, checksum, counts, outcome, error and the
  watermark before and after the run.
- **Watermark:** `audit.pipeline_watermarks` only moves forward inside the successful staging
  transaction. If the write fails, it rolls back and the run is recorded as failed.
- **Safe reruns:** `(batch_id, ticket_id)` identifies a staged record and a checksum detects changes.
  A corrected ticket is picked up when its `updated_at` is newer than the watermark.
- **Quarantine:** invalid records go to `audit.quarantine_records` with the rule, reason and original
  payload, while valid records continue. The payload is kept in full because the data is synthetic.
  Real tickets would need a masking and deletion rule here.

## Timestamps

Source files store ISO-8601 text. `service_ops.ingestion.pipeline.parse_timestamp` accepts those
strings or datetimes, rejects values without a timezone and returns UTC datetimes.

## Current limitation

The dbt reports read from the `raw` schema, not from `staging.ticket_ingest`, so tickets staged by
this pipeline do not reach the reports yet.
