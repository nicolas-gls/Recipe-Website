from contextlib import contextmanager

from app import migrations


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class MigrationConnection:
    def __init__(self):
        self.applied = set()
        self.executed_sql = []

    def execute(self, query, parameters=None):
        statement = str(query)
        if "SELECT COUNT(*)" in statement:
            return ScalarResult(int(parameters["version"] in self.applied))
        if "INSERT INTO dbo.schema_migrations" in statement:
            self.applied.add(parameters["version"])
        return ScalarResult(0)

    def exec_driver_sql(self, sql):
        self.executed_sql.append(sql)


class MigrationEngine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def begin(self):
        yield self.connection


def test_migration_creates_table_idempotently_and_runs_once(monkeypatch, tmp_path):
    migration = tmp_path / "003_add_shopping_list_entries.sql"
    migration.write_text(
        (migrations.MIGRATIONS_DIR / migration.name).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    connection = MigrationConnection()
    monkeypatch.setattr(migrations, "MIGRATIONS_DIR", tmp_path)
    monkeypatch.setattr(migrations, "engine", MigrationEngine(connection))

    migrations.run_migrations()
    migrations.run_migrations()

    assert len(connection.executed_sql) == 1
    assert "CREATE TABLE dbo.shopping_list_entries" in connection.executed_sql[0]
    assert "UNIQUE (client_id, recipe_id)" in connection.executed_sql[0]
