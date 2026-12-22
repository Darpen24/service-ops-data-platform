# Contributing

Read `DECISIONS.md` before proposing work. Keep each change small and focused on one thing, and use a conventional-commit message.

Before opening a pull request, run the relevant commands in `PROJECT_SETUP.md`, update documentation, describe data-model and security impact, and include rollback considerations. Never add `.env`, generated raw/processed data, credentials, or cloud connection strings.

Record material choices in `DECISIONS.md` and exact failures or blocked validation in `IMPLEMENTATION_LOG.md`. Never report a cloud run, deployment or test result that did not happen, and never run `terraform apply` or `terraform destroy` without explicit approval.
