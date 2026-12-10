# Daily legislative data sync

The daily workflow reads committees, docket events, sponsors, bills, legislators and roll-call votes from the General Court SQL Server, loads them into an ephemeral PostgreSQL service, validates the results, and publishes source-owned columns to Cloudflare D1. Testimony has a separate diagnostic and is not refreshed by this workflow. The three additional tables are `d1_committees`, `d1_docket`, and `d1_sponsors`; they are source data and do not by themselves add website features.

The workflow runs at 09:17 UTC daily (4:17 a.m. Eastern Standard Time or 5:17 a.m. Eastern Daylight Time). GitHub Actions can delay scheduled runs. The `CLOUDFLARE_API_TOKEN` repository secret needs access to the Cloudflare account's D1 databases. The Cloudflare account ID is configured in the workflow.

Use GitHub Actions > Daily General Court legislative sync > Run workflow to start a manual run after the workflow is present on the default branch. Job logs show source counts, each D1 batch, and final table counts. Check GitHub Actions notification settings to receive failure notices.

The publisher validates source keys and executes the generated SQL in an isolated SQLite database before writing to D1. It updates only fields owned by the General Court, preserving bill testimony counts and locally maintained legislator fields such as slugs, scores and flags. It does not delete records missing from the source. Source data starts in 2025. Processing is batched; if a run fails after publishing begins, the production database can temporarily contain a mixture of old and new data. Rerun the workflow to resume safely using idempotent upserts.

The test workflow publishes to `nhdb-sync-staging`; it never publishes to `nhdb`. The staging database is separate from the production database and can remain available for future tests.
