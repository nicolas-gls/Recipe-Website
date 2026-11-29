import asyncio
import json
from contextlib import contextmanager
from io import BytesIO

import pytest
from app.catalog import routes, services
from app.catalog.models import RecipeIngredientUpdate, RecipeUpdate
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return list(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class FakeConnection:
    def __init__(self, recipes, ingredients, summaries):
        self.recipes = recipes
        self.ingredients = ingredients
        self.summaries = summaries

    def execute(self, query, _parameters=None):
        statement = str(query)
        if "SELECT DISTINCT" in statement:
            return FakeResult(self.summaries)
        if "FROM dbo.recipes" in statement and "WHERE" in statement:
            recipe_id = _parameters["recipe_id"]
            return FakeResult([self.recipes[recipe_id]] if recipe_id in self.recipes else [])
        if "FROM dbo.recipes" in statement:
            return FakeResult(self.summaries)
        return FakeResult(self.ingredients)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeEngine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def connect(self):
        yield self.connection


@pytest.fixture
def fake_catalog_engine(monkeypatch):
    summaries = [
        {
            "id": 1,
            "name": "Pasta Primavera",
            "description": "A quick pasta dish",
            "prep_time": 10,
            "cook_time": 20,
            "difficulty": "Easy",
            "servings": 2,
            "image_url": None,
        },
        {
            "id": 2,
            "name": "Soup",
            "description": "A warm soup",
            "prep_time": 15,
            "cook_time": 30,
            "difficulty": "Medium",
            "servings": 4,
            "image_url": "https://example.com/soup.jpg",
        },
    ]
    recipes = {
        1: {
            **summaries[0],
            "steps": json.dumps(["Boil pasta", "Add vegetables"]),
        }
    }
    ingredients = [
        {"id": 1, "name": "Flour", "category": "Pantry", "amount": 100, "unit": "g"},
        {"id": 2, "name": "Milk", "category": "Dairy", "amount": 0.5, "unit": "l"},
    ]
    connection = FakeConnection(recipes, ingredients, summaries)
    monkeypatch.setattr(services, "engine", FakeEngine(connection))


@pytest.mark.parametrize(
    ("amount", "default", "target", "expected"),
    [(1.25, 2, 3, 1.88), (7, 0, 4, 7), (7, 4, 0, 7)],
)
def test_scale_ingredient_amount(amount, default, target, expected):
    assert services.scale_ingredient_amount(amount, default, target) == expected


def test_list_recipes_returns_summaries_with_image_fallback(fake_catalog_engine):
    recipes = services.list_recipes("pasta")

    assert recipes[0].name == "Pasta Primavera"
    assert recipes[0].image_url.startswith("https://images.unsplash.com/")


def test_get_recipe_scales_ingredients_and_parses_steps(fake_catalog_engine):
    recipe = services.get_recipe_by_id(1, target_servings=4)

    assert recipe.name == "Pasta Primavera"
    assert recipe.servings == 4
    assert recipe.steps == ["Boil pasta", "Add vegetables"]
    assert [(item.name, item.amount, item.unit) for item in recipe.ingredients] == [
        ("Flour", 200, "g"),
        ("Milk", 1, "l"),
    ]


def test_get_recipe_returns_none_for_missing_recipe(fake_catalog_engine):
    assert services.get_recipe_by_id(999) is None


def test_missing_recipe_route_returns_404(monkeypatch):
    monkeypatch.setattr(routes, "get_recipe_by_id", lambda **_kwargs: None)

    with pytest.raises(HTTPException) as error:
        routes.get_recipe(999)

    assert error.value.status_code == 404
    assert error.value.detail == "Recipe with ID 999 not found"


def test_missing_recipe_edit_returns_404(monkeypatch):
    monkeypatch.setattr(routes, "update_recipe", lambda *_args: None)

    with pytest.raises(HTTPException) as error:
        routes.edit_recipe(999, RecipeUpdate(name="Valid name", ingredients=[], steps=["Cook it"]))

    assert error.value.status_code == 404


def test_recipe_edit_route_writes_a_valid_payload(monkeypatch):
    payload = RecipeUpdate(
        name="Updated recipe",
        ingredients=[],
        steps=["First step", "Second step"],
    )
    expected = object()
    captured = {}

    def update(recipe_id, name, ingredients, steps):
        captured.update(recipe_id=recipe_id, name=name, ingredients=ingredients, steps=steps)
        return expected

    monkeypatch.setattr(routes, "update_recipe", update)

    assert routes.edit_recipe(7, payload) is expected
    assert captured["name"] == "Updated recipe"
    assert captured["steps"] == ["First step", "Second step"]


class FakeUploadConnection:
    def __init__(self):
        self.updated_image_url = None

    def execute(self, query, parameters=None):
        statement = str(query)
        if statement.lstrip().startswith("SELECT"):
            return FakeResult([{"id": 7}])
        self.updated_image_url = parameters["image_url"]
        return FakeResult([])

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeUploadEngine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


def test_recipe_image_upload_writes_file_and_database(monkeypatch, tmp_path):
    connection = FakeUploadConnection()
    monkeypatch.setattr(routes, "engine", FakeUploadEngine(connection))
    monkeypatch.setattr(routes, "STATIC_DIR", tmp_path)
    upload = UploadFile(
        filename="replacement.png",
        file=BytesIO(b"\x89PNG\r\n\x1a\nvalid-png"),
        headers=Headers({"content-type": "image/png"}),
    )

    result = asyncio.run(routes.upload_recipe_image(7, upload))

    assert result["image_url"] == "/static/uploads/recipe_7.png"
    assert connection.updated_image_url == result["image_url"]
    assert (tmp_path / "uploads" / "recipe_7.png").read_bytes().startswith(b"\x89PNG")


class FakeWriteConnection:
    def __init__(self):
        self.executed = []

    def execute(self, query, parameters=None):
        statement = str(query)
        self.executed.append((statement, parameters))
        if "SELECT id FROM dbo.recipes" in statement:
            return FakeResult([{"id": 1}])
        if "SELECT id FROM dbo.ingredients" in statement:
            return FakeResult([{"id": parameters["ingredient_id"]}])
        return FakeResult([])

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeWriteEngine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def begin(self):
        yield self.connection


def test_update_recipe_writes_name_and_replaces_ingredients(monkeypatch):
    connection = FakeWriteConnection()
    monkeypatch.setattr(services, "engine", FakeWriteEngine(connection))
    expected = object()
    monkeypatch.setattr(services, "get_recipe_by_id", lambda _recipe_id: expected)

    result = services.update_recipe(
        1,
        "  Updated Pasta  ",
        [RecipeIngredientUpdate(ingredient_id=2, amount=250, unit=" g ")],
        ["  Boil water  ", "Add pasta"],
    )

    assert result is expected
    statements = [statement for statement, _ in connection.executed]
    assert any("UPDATE dbo.recipes" in statement for statement in statements)
    assert any("DELETE FROM dbo.recipe_ingredients" in statement for statement in statements)
    insert = next(parameters for statement, parameters in connection.executed if "INSERT INTO" in statement)
    assert insert["ingredient_id"] == 2
    assert insert["unit"] == "g"
    update = next(parameters for statement, parameters in connection.executed if "UPDATE dbo.recipes" in statement)
    assert update["steps"] == '["Boil water", "Add pasta"]'


def test_recipe_update_rejects_whitespace_name():
    with pytest.raises(ValueError):
        RecipeUpdate(name="   ", ingredients=[], steps=["Cook it"])


def test_recipe_update_rejects_blank_instruction_step():
    with pytest.raises(ValueError, match="blank steps"):
        RecipeUpdate(name="Pasta", ingredients=[], steps=["Boil water", "   "])


def test_recipe_update_rejects_duplicate_ingredients():
    connection = FakeWriteConnection()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(services, "engine", FakeWriteEngine(connection))
    with pytest.raises(ValueError, match="only be added once"):
        services.update_recipe(
            1,
            "Pasta",
            [
                RecipeIngredientUpdate(ingredient_id=1, amount=1, unit="g"),
                RecipeIngredientUpdate(ingredient_id=1, amount=2, unit="g"),
            ],
            ["Cook it"],
        )
    monkeypatch.undo()


def test_image_signatures_are_restricted_to_supported_formats():
    assert routes.ALLOWED_IMAGES["image/jpeg"][1](b"\xff\xd8\xffdata")
    assert routes.ALLOWED_IMAGES["image/png"][1](b"\x89PNG\r\n\x1a\ndata")
    assert routes.ALLOWED_IMAGES["image/webp"][1](b"RIFFxxxxWEBPdata")
    assert not routes.ALLOWED_IMAGES["image/png"][1](b"not-an-image")


def test_image_upload_rejects_mismatched_content_type():
    with pytest.raises(HTTPException) as error:
        routes.validate_image_content("image/png", b"not-an-image")

    assert error.value.status_code == 415


def test_image_upload_rejects_non_image_content_type():
    with pytest.raises(HTTPException) as error:
        routes.validate_image_content("text/plain", b"hello")

    assert error.value.status_code == 415


def test_ingredient_search_route_uses_service_results(monkeypatch):
    monkeypatch.setattr(
        routes,
        "list_ingredients",
        lambda search_query: [{"id": 1, "name": search_query, "category": "Pantry"}],
    )

    result = routes.get_ingredients("flour")

    assert result[0]["name"] == "flour"
