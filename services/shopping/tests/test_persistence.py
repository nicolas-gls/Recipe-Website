from contextlib import contextmanager
from datetime import datetime
from uuid import UUID

import pytest
from app.shopping import routes, services
from app.shopping.models import (
    AddShoppingListEntryRequest,
    ShoppingListEntry,
    UpdateShoppingListEntryRequest,
)

CLIENT_ID = UUID("11111111-1111-1111-1111-111111111111")
NOW = datetime(2026, 11, 29, 12, 0, 0)


class Result:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return list(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class PersistenceConnection:
    def __init__(self, rows):
        self.rows = rows
        self.fail_on_update = False

    def execute(self, query, parameters=None):
        statement = str(query)
        parameters = parameters or {}
        matches = [
            row for row in self.rows
            if str(row["client_id"]) == str(parameters.get("client_id"))
            and row["recipe_id"] == parameters.get("recipe_id")
        ]
        if statement.lstrip().startswith("SELECT"):
            if "recipe_id = :recipe_id" not in statement:
                matches = [
                    row for row in self.rows
                    if str(row["client_id"]) == str(parameters["client_id"])
                ]
            return Result(matches)
        if statement.lstrip().startswith("INSERT"):
            self.rows.append({
                "id": max([row["id"] for row in self.rows] or [0]) + 1,
                "client_id": parameters["client_id"],
                "recipe_id": parameters["recipe_id"],
                "target_servings": parameters["target_servings"],
                "created_at": NOW,
                "updated_at": NOW,
            })
        elif statement.lstrip().startswith("UPDATE"):
            if self.fail_on_update:
                raise RuntimeError("simulated write failure")
            matches[0]["target_servings"] = parameters["target_servings"]
            matches[0]["updated_at"] = NOW
        elif statement.lstrip().startswith("DELETE"):
            self.rows[:] = [row for row in self.rows if row not in matches]
        return Result([])

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class PersistenceEngine:
    def __init__(self, rows):
        self.rows = rows
        self.connection = PersistenceConnection(rows)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        snapshot = [row.copy() for row in self.rows]
        try:
            yield self.connection
        except Exception:
            self.rows[:] = snapshot
            raise


def test_add_update_read_and_delete_entry(monkeypatch):
    rows = []
    monkeypatch.setattr(services, "engine", PersistenceEngine(rows))

    added = services.add_shopping_entry(CLIENT_ID, 7, 4)
    assert added.recipe_id == 7
    assert services.list_shopping_entries(CLIENT_ID)[0].target_servings == 4

    updated = services.update_shopping_entry(CLIENT_ID, 7, 6)
    assert updated.target_servings == 6

    services.delete_shopping_entry(CLIENT_ID, 7)
    assert services.list_shopping_entries(CLIENT_ID) == []


def test_duplicate_entry_is_rejected(monkeypatch):
    rows = []
    monkeypatch.setattr(services, "engine", PersistenceEngine(rows))
    services.add_shopping_entry(CLIENT_ID, 7, 4)

    with pytest.raises(services.ShoppingListEntryAlreadyExists):
        services.add_shopping_entry(CLIENT_ID, 7, 5)


def test_missing_update_and_delete_are_rejected(monkeypatch):
    monkeypatch.setattr(services, "engine", PersistenceEngine([]))

    with pytest.raises(services.ShoppingListEntryNotFound):
        services.update_shopping_entry(CLIENT_ID, 99, 2)
    with pytest.raises(services.ShoppingListEntryNotFound):
        services.delete_shopping_entry(CLIENT_ID, 99)


def test_write_failure_rolls_back(monkeypatch):
    rows = [{
        "id": 1,
        "client_id": str(CLIENT_ID),
        "recipe_id": 7,
        "target_servings": 4,
        "created_at": NOW,
        "updated_at": NOW,
    }]
    engine = PersistenceEngine(rows)
    engine.connection.fail_on_update = True
    monkeypatch.setattr(services, "engine", engine)

    with pytest.raises(RuntimeError):
        services.update_shopping_entry(CLIENT_ID, 7, 9)

    assert rows[0]["target_servings"] == 4


def test_persisted_calculation_uses_database_entries(monkeypatch):
    entry = ShoppingListEntry(
        id=1,
        client_id=CLIENT_ID,
        recipe_id=7,
        target_servings=3,
        created_at=NOW,
        updated_at=NOW,
    )
    monkeypatch.setattr(services, "list_shopping_entries", lambda _client_id: [entry])
    captured = {}

    def calculate(selections):
        captured["selections"] = selections
        return {"items": [], "total_estimated_cost": 0}

    monkeypatch.setattr(services, "calculate_shopping_list", calculate)
    services.calculate_persisted_shopping_list(CLIENT_ID)

    assert captured["selections"][0].recipe_id == 7
    assert captured["selections"][0].target_servings == 3


def test_request_models_reject_non_positive_values():
    with pytest.raises(ValueError):
        AddShoppingListEntryRequest(recipe_id=0, target_servings=1)
    with pytest.raises(ValueError):
        UpdateShoppingListEntryRequest(target_servings=0)


def test_route_maps_duplicate_and_missing_entry_errors(monkeypatch):
    monkeypatch.setattr(
        routes,
        "add_shopping_entry",
        lambda *_args: (_ for _ in ()).throw(services.ShoppingListEntryAlreadyExists()),
    )
    with pytest.raises(routes.HTTPException) as duplicate:
        routes.add_entry(
            AddShoppingListEntryRequest(recipe_id=7, target_servings=2), CLIENT_ID
        )
    assert duplicate.value.status_code == 409

    monkeypatch.setattr(
        routes,
        "update_shopping_entry",
        lambda *_args: (_ for _ in ()).throw(services.ShoppingListEntryNotFound()),
    )
    with pytest.raises(routes.HTTPException) as missing:
        routes.update_entry(
            UpdateShoppingListEntryRequest(target_servings=3), 7, CLIENT_ID
        )
    assert missing.value.status_code == 404


def test_route_reports_unknown_catalog_recipe(monkeypatch):
    monkeypatch.setattr(
        routes,
        "calculate_persisted_shopping_list",
        lambda *_args: (_ for _ in ()).throw(services.CatalogRecipeNotFound(999)),
    )

    with pytest.raises(routes.HTTPException) as error:
        routes.calculate_saved_shopping_list(CLIENT_ID)

    assert error.value.status_code == 404
