# Migration failure and recovery evidence

Captured: 2026-11-28

This is a safe local reproduction of the migration recovery procedure. It used
a disposable SQL Server database and the committed Catalog migrations. No Azure
database was modified, and no credentials or cloud account identifiers are
included.

## Procedure

1. Applied `001_init.sql` and `002_add_is_active.sql` to a fresh database.
2. Confirmed the baseline contained 50 recipes and both migrations were
   recorded.
3. Ran an intentionally failing migration named `003_bad_migration.sql`.
   It attempted to add a column inside a transaction and then raised a
   deliberate SQL error.
4. Verified that the transaction rolled back, the failed version was not
   recorded, and the original data remained intact.
5. Applied a corrected forward migration named
   `003_add_recovery_probe.sql` and recorded it in `schema_migrations`.
6. Verified that the corrected migration succeeded and preserved all rows.
7. Removed the disposable SQL Server container after the test.

## Results

### Before the failed migration

- `recipes` row count: 50
- Recorded migrations: `001_init.sql`, `002_add_is_active.sql`

### After the failed migration

- SQL command exited with code `1`.
- `recipes` row count: 50
- `recovery_probe` column count: 0
- `003_bad_migration.sql` recorded count: 0
- Recorded migrations remained `001_init.sql`, `002_add_is_active.sql`

This proves that the failed transactional migration did not leave a partial
schema change and did not add a migration-history record.

### After the corrected forward migration

- `recipes` row count: 50
- Rows with `recovery_probe=1`: 50
- `003_add_recovery_probe.sql` recorded count: 1
- Recorded migrations became `001_init.sql`, `002_add_is_active.sql`,
  `003_add_recovery_probe.sql`

The demonstration confirms the recovery rule documented in ADR-7: do not edit
or rerun a partially applied migration as a repair. Correct the issue in a new
forward migration, redeploy, and verify both the data and migration history.

This test did not restore an Azure backup or point-in-time copy because no live
Azure data was corrupted. Those remain the documented recovery actions for
production data or schema corruption.
