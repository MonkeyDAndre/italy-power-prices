# ADR 0003 — DuckDB querying Parquet files

- Status: Accepted
- Date: 2026-11-28

## Context
The dashboard needs fast filtered queries on tens of millions of rows (15-minute prices, load
and generation per zone since 2024). It must be deployable on a free hosting tier, rebuilt
from scratch with one command, and updated weekly by an automated job that commits the new data.
A database server would add cost, credentials and an operational burden for a single-user
portfolio project.

## Decision
Processed tables are stored as **Parquet files in the repository**, partitioned by UTC year
(`data/processed/<table>/<year>.parquet`), and queried in memory with **DuckDB**, which reads
Parquet directly. No database server is used.

- Parquet is columnar and compressed: the full processed set stays well below the GitHub
  limits (each yearly file is checked against a 20 MB pre-commit limit).
- Yearly partitions keep each file small, make diffs and weekly updates touch only the
  current year, and let DuckDB skip years that a query does not need.
- Timestamps are stored in UTC; local-time logic (Europe/Rome) is applied when querying.
- Raw and interim data (including all restricted-source values) stay out of the repository.

## Consequences
- Reproducible: the processed tables are a pure function of the raw files.
- The repository grows with each weekly commit of the current year's file; yearly partitions
  limit this, and the history can be compacted if it becomes a problem.
- No concurrent writers or transactions; acceptable because only the pipeline writes.
- If data volume outgrows the repository, the same Parquet layout can move to object storage
  without changing the queries.
