# Azure migration evidence

Captured: 2026-11-28

This evidence contains no connection strings, passwords, subscription IDs, tenant IDs, tokens, or storage keys. The checks were executed through the running service containers, which already had their database connection secrets injected by Container Apps.

## Deployment and startup

The checked revision was derived from commit `8c7fd6364511`. Both public health endpoints returned HTTP 200 during verification.

### Catalog startup logs

```text
{"TimeStamp": "2026-11-28T17:16:23.292838+00:00", "Log": "F INFO:     Waiting for application startup."}
{"TimeStamp": "2026-11-28T17:16:23.3808472+00:00", "Log": "F 2026-11-28 17:16:23,380 INFO app.database - Catalog database connection established."}
{"TimeStamp": "2026-11-28T17:16:23.3895368+00:00", "Log": "F Catalog migration already applied: 001_init.sql"}
{"TimeStamp": "2026-11-28T17:16:23.3915448+00:00", "Log": "F Catalog migration already applied: 002_add_is_active.sql"}
{"TimeStamp": "2026-11-28T17:16:23.3990104+00:00", "Log": "F INFO:     Application startup complete."}
```

### Shopping startup logs

```text
{"TimeStamp": "2026-11-28T17:16:54.6743943+00:00", "Log": "F INFO:     Waiting for application startup."}
{"TimeStamp": "2026-11-28T17:16:54.77027+00:00", "Log": "F 2026-11-28 17:16:54,769 INFO app.database - Shopping database connection established."}
{"TimeStamp": "2026-11-28T17:16:54.7784312+00:00", "Log": "F Shopping migration already applied: 001_init.sql"}
{"TimeStamp": "2026-11-28T17:16:54.7811293+00:00", "Log": "F Shopping migration already applied: 002_add_is_active.sql"}
{"TimeStamp": "2026-11-28T17:16:54.7874029+00:00", "Log": "F INFO:     Application startup complete."}
```

The log lines show database connection establishment, both migration versions being recognized as already applied on startup, and application startup completion. This also demonstrates that a subsequent startup does not reapply either migration.

## Database evidence

The following read-only queries were run inside the corresponding service container. Only row counts, migration versions/timestamps, and one non-sensitive sample row were returned.

### Catalog database

Migration history:

| version               | applied_at (UTC)            |
| --------------------- | --------------------------- |
| 001_init.sql          | 2026-11-24T22:01:54.2918090 |
| 002_add_is_active.sql | 2026-11-24T22:01:54.3150530 |

Current row counts: `recipes=50`, `ingredients=146`, `recipe_ingredients=348`.

Preserved sample row: recipe `id=1`, name `Classic Spaghetti Bolognese`, `is_active=True`.

### Shopping database

Migration history:

| version               | applied_at (UTC)            |
| --------------------- | --------------------------- |
| 001_init.sql          | 2026-11-24T22:12:04.6397148 |
| 002_add_is_active.sql | 2026-11-24T22:12:04.6584010 |

Current row count: `supermarket_products=147`.

Preserved sample row: product `id=1`, name `Whole Milk`, `is_active=True`.

### Local state before migration 002

| Database | Row counts                                          | Sample row                               | `is_active` column | Recorded migrations |
| -------- | --------------------------------------------------- | ---------------------------------------- | ------------------ | ------------------- |
| Catalog  | recipes=50; ingredients=146; recipe_ingredients=348 | recipe id=1, Classic Spaghetti Bolognese | absent             | 001_init.sql        |
| Shopping | supermarket_products=147                            | product id=1, Whole Milk                 | absent             | 001_init.sql        |

Migration `002_add_is_active.sql` was then applied and recorded in `schema_migrations`. The recorded before snapshot matches the row counts and representative IDs/names returned by the live Azure databases after deployment.

### Live Azure state after migration 002

| Database | Row counts                                          | Sample row                               | `is_active` value | Recorded migrations                 |
| -------- | --------------------------------------------------- | ---------------------------------------- | ----------------- | ----------------------------------- |
| Catalog  | recipes=50; ingredients=146; recipe_ingredients=348 | recipe id=1, Classic Spaghetti Bolognese | True              | 001_init.sql, 002_add_is_active.sql |
| Shopping | supermarket_products=147                            | product id=1, Whole Milk                 | True              | 001_init.sql, 002_add_is_active.sql |

This comparison supports the conclusion that the live Azure migration preserved the seeded rows and added the `is_active` column with its default value. The Azure startup logs and `schema_migrations` results above provide the live deployment evidence, and the recorded comparison shows that the seeded rows were preserved.

## Final deployment evidence for Shopping migration 003

The final `main` deployment was verified on 2026-11-29. The deployed Shopping
service reported the final commit version through its health endpoint:

```text
{"status":"ok","db":"ok","version":"4b504202cc3490fb90cb398f64d498c9b0490984"}
```

The live Shopping startup log showed that the new persistence migration had
already been applied:

```text
Shopping database connection established.
Shopping migration already applied: 001_init.sql
Shopping migration already applied: 002_add_is_active.sql
Shopping migration already applied: 003_add_shopping_list_entries.sql
Application startup complete.
```

This confirms that migration 003 ran successfully and was recorded by the
Shopping migration runner before the service became available.

The table was then verified through the deployed API using a temporary,
non-sensitive client UUID. The initial state was empty:

```text
{"entries":[]}
```

Adding a recipe created a persisted row:

```text
{"id":7,"client_id":"11111111-1111-1111-1111-111111111111","recipe_id":1,"target_servings":2}
```

Reading the list returned the same persisted entry. A duplicate add was
rejected with HTTP 409:

```text
{"detail":"Recipe 1 is already in this shopping list"}
```

Updating the entry changed `target_servings` from 2 to 4 while preserving the
same entry. Deleting the entry returned HTTP 204, and the final read returned:

```text
{"entries":[]}
```

These checks prove that the table created by migration 003 supports the
required persisted add, read, update, duplicate-rejection, and delete paths.
The calculation endpoint was not used as evidence for table creation because
that request depends on the separately deployed Catalog service and returned a
temporary dependency timeout during this verification. The persistence checks
completed successfully and the temporary entry was removed.

The final CD run that deployed this revision is documented at:

https://github.com/nicolas-gls/Recipe-Website/actions/runs/46286573096

The deployed commit is:

https://github.com/nicolas-gls/Recipe-Website/commit/4b504202cc3490fb90cb398f64d498c9b0490984
