# Optional cloud adapters

PostgreSQL is the version that runs. The Snowflake, Databricks and Terraform files are designs that
have not been run against a cloud account, because no credentials were available.

## Snowflake

`snowflake/sql/` defines a small database, schemas, roles, a warehouse that suspends after 60
seconds, a Parquet file format and stage, a stream and a suspended task. Credentials are read from
environment variables only.

## Databricks and Delta Lake

`service_ops.lakehouse.contracts` holds plain Python Bronze, Silver and Gold rules that are covered
by the test suite. The notebook and job file show how those rules would map to Spark and Delta
tables:

- Bronze adds batch and source metadata.
- Silver standardises tickets, quarantines invalid ones and keeps the latest record.
- Gold calculates SLA figures by priority.

Delta `MERGE` would support safe incremental writes. Schema changes through `mergeSchema` should be
a deliberate choice, and table history allows earlier versions to be inspected.

## Terraform

`infrastructure/` has Snowflake and Databricks modules and an opt-in `dev` environment. `fmt`,
`init -backend=false` and `validate` run in CI. `plan`, `apply` and `destroy` have never been run.
See [the infrastructure README](../../infrastructure/README.md).
