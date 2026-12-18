# PostgreSQL edition verification

Base: MedAlert Portable, derived from the supplied Corrected prototype.
55 tests passed on Linux / Python 3.12. This report supersedes the inherited
TEST_REPORT.md for the database integration; its analytical limitations remain.

12 new database tests cover:

- Repeatable schema initialization.
- Compilation of every table to PostgreSQL DDL, including JSONB and foreign keys.
- Importing six normalized posts, six labels, one episode and four evidence links.
- Repeating imports without duplicate rows/events.
- Reading completed results after moving source files away.
- Appending reviews and retaining them across engine reconnects.
- Keeping review decisions isolated between runs sharing the same item IDs.
- Rejecting changed results under a completed run ID.
- Rolling back a broken publication when its cluster foreign key is missing.
- Rejecting unknown review targets.
- Loading the actual dashboard repository from the database without knowledge-file reads.
- Migrating existing current reviews exactly once.
- Running the synthetic pipeline and publishing its posts/results through the database path.

Some tests cover more than one assertion/behavior. The 43 inherited ingestion,
checkpoint, provider-mock, dashboard and HTTP tests also pass.

Database execution used SQLite with foreign keys enabled. These tests validate
application behavior but do not reproduce PostgreSQL concurrency or network
semantics. No live Docker daemon, PostgreSQL server, pg_dump/restore or paid LLM
API was exercised. The actual PostgreSQL installation must pass the supplied
health check and setup_postgres.py check before use. Source syntax/YAML checks
are not a substitute for a container build.
