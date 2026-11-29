import json

from sqlalchemy import text

from app.catalog.models import (
    IngredientDetail,
    IngredientOption,
    RecipeDetail,
    RecipeIngredientUpdate,
    RecipeSummary,
)
from app.database import engine


def scale_ingredient_amount(
    base_amount: float, default_servings: int, target_servings: int
) -> float:
    """Scales ingredient quantity proportionally based on target servings."""
    if default_servings <= 0 or target_servings <= 0:
        return base_amount

    scale_factor = target_servings / default_servings
    return round(base_amount * scale_factor, 2)


def list_recipes(search_query: str | None = None) -> list[RecipeSummary]:
    """Retrieves recipes, filtering by recipe title or ingredient name."""

    with engine.connect() as connection:
        if search_query:
            query = text("""
                SELECT DISTINCT
                    r.id,
                    r.name,
                    r.description,
                    r.prep_time,
                    r.cook_time,
                    r.difficulty,
                    r.servings,
                    r.image_url
                FROM dbo.recipes r
                LEFT JOIN dbo.recipe_ingredients ri
                    ON r.id = ri.recipe_id
                LEFT JOIN dbo.ingredients i
                    ON ri.ingredient_id = i.id
                WHERE r.name LIKE :term
                   OR i.name LIKE :term
            """)

            term = f"%{search_query.strip()}%"
            rows = connection.execute(query, {"term": term}).mappings().all()

        else:
            query = text("""
                SELECT
                    id,
                    name,
                    description,
                    prep_time,
                    cook_time,
                    difficulty,
                    servings,
                    image_url
                FROM dbo.recipes
            """)

            rows = connection.execute(query).mappings().all()

    return [
        RecipeSummary(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            prep_time=row["prep_time"],
            cook_time=row["cook_time"],
            difficulty=row["difficulty"],
            servings=row["servings"],
            image_url=row["image_url"]
            or "https://images.unsplash.com/photo-1495521821757-a1efb6729352?auto=format&fit=crop&w=600&q=80",
        )
        for row in rows
    ]


def get_recipe_by_id(
    recipe_id: int, target_servings: int | None = None
) -> RecipeDetail | None:
    """Retrieves a recipe with ingredients scaled to the requested servings."""

    with engine.connect() as connection:
        recipe_query = text("""
            SELECT
                id,
                name,
                description,
                prep_time,
                cook_time,
                difficulty,
                servings,
                steps,
                image_url
            FROM dbo.recipes
            WHERE id = :recipe_id
        """)

        recipe_row = (
            connection.execute(recipe_query, {"recipe_id": recipe_id})
            .mappings()
            .first()
        )

        if not recipe_row:
            return None

        ingredients_query = text("""
            SELECT
                i.id,
                i.name,
                i.category,
                ri.amount,
                ri.unit
            FROM dbo.recipe_ingredients ri
            JOIN dbo.ingredients i
                ON ri.ingredient_id = i.id
            WHERE ri.recipe_id = :recipe_id
        """)

        ing_rows = (
            connection.execute(ingredients_query, {"recipe_id": recipe_id})
            .mappings()
            .all()
        )

    default_servings = recipe_row["servings"]

    effective_servings = (
        target_servings if target_servings and target_servings > 0 else default_servings
    )

    ingredients = []

    for ing in ing_rows:
        scaled_qty = scale_ingredient_amount(
            ing["amount"],
            default_servings,
            effective_servings,
        )

        ingredients.append(
            IngredientDetail(
                id=ing["id"],
                name=ing["name"],
                category=ing["category"],
                amount=scaled_qty,
                unit=ing["unit"],
            )
        )

    steps_list = json.loads(recipe_row["steps"]) if recipe_row["steps"] else []

    return RecipeDetail(
        id=recipe_row["id"],
        name=recipe_row["name"],
        description=recipe_row["description"],
        prep_time=recipe_row["prep_time"],
        cook_time=recipe_row["cook_time"],
        difficulty=recipe_row["difficulty"],
        servings=effective_servings,
        steps=steps_list,
        ingredients=ingredients,
        image_url=recipe_row["image_url"]
        or "https://images.unsplash.com/photo-1495521821757-a1efb6729352?auto=format&fit=crop&w=600&q=80",
    )


def list_ingredients(search_query: str | None = None) -> list[IngredientOption]:
    """Retrieve ingredient options, optionally filtered like the recipe search."""
    with engine.connect() as connection:
        query = text("""
            SELECT id, name, category
            FROM dbo.ingredients
            WHERE (:term = '' OR name LIKE :like_term OR category LIKE :like_term)
            ORDER BY name
        """)
        term = (search_query or "").strip()
        rows = connection.execute(
            query, {"term": term, "like_term": f"%{term}%"}
        ).mappings().all()

    return [IngredientOption(**row) for row in rows]


def update_recipe(
    recipe_id: int,
    name: str,
    ingredients: list[RecipeIngredientUpdate],
    steps: list[str],
) -> RecipeDetail | None:
    """Atomically update a recipe and replace its ingredient relationships."""
    with engine.begin() as connection:
        exists = connection.execute(
            text("SELECT id FROM dbo.recipes WHERE id = :recipe_id"),
            {"recipe_id": recipe_id},
        ).mappings().first()
        if not exists:
            return None

        ingredient_ids = [item.ingredient_id for item in ingredients]
        if len(ingredient_ids) != len(set(ingredient_ids)):
            raise ValueError("An ingredient can only be added once")

        for ingredient_id in ingredient_ids:
            ingredient = connection.execute(
                text("SELECT id FROM dbo.ingredients WHERE id = :ingredient_id"),
                {"ingredient_id": ingredient_id},
            ).mappings().first()
            if not ingredient:
                raise ValueError(f"Ingredient with ID {ingredient_id} not found")

        connection.execute(
            text("UPDATE dbo.recipes SET name = :name, steps = :steps WHERE id = :recipe_id"),
            {
                "name": name.strip(),
                "steps": json.dumps([step.strip() for step in steps]),
                "recipe_id": recipe_id,
            },
        )
        connection.execute(
            text("DELETE FROM dbo.recipe_ingredients WHERE recipe_id = :recipe_id"),
            {"recipe_id": recipe_id},
        )
        for item in ingredients:
            connection.execute(
                text("""
                    INSERT INTO dbo.recipe_ingredients (recipe_id, ingredient_id, amount, unit)
                    VALUES (:recipe_id, :ingredient_id, :amount, :unit)
                """),
                {
                    "recipe_id": recipe_id,
                    "ingredient_id": item.ingredient_id,
                    "amount": item.amount,
                    "unit": item.unit,
                },
            )

    return get_recipe_by_id(recipe_id)
