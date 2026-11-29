import json
import math
import socket
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import CATALOG_URL
from app.database import engine
from app.shopping.models import (
    RecipeSelection,
    ShoppingItem,
    ShoppingListEntry,
    ShoppingListResponse,
)


class ShoppingListEntryAlreadyExists(Exception):
    """Raised when a client already has the selected recipe."""


class ShoppingListEntryNotFound(Exception):
    """Raised when a client entry does not exist."""


class CatalogRecipeNotFound(Exception):
    """Raised when Catalog cannot find a requested recipe."""


def _entry_from_row(row) -> ShoppingListEntry:
    return ShoppingListEntry(
        id=row["id"],
        client_id=row["client_id"],
        recipe_id=row["recipe_id"],
        target_servings=row["target_servings"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_shopping_entries(client_id: UUID) -> list[ShoppingListEntry]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("""
                SELECT id, client_id, recipe_id, target_servings, created_at, updated_at
                FROM dbo.shopping_list_entries
                WHERE client_id = :client_id
                ORDER BY created_at, id
            """),
            {"client_id": str(client_id)},
        ).mappings().all()
    return [_entry_from_row(row) for row in rows]


def add_shopping_entry(
    client_id: UUID, recipe_id: int, target_servings: int
) -> ShoppingListEntry:
    with engine.begin() as connection:
        existing = connection.execute(
            text("""
                SELECT id FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        ).mappings().first()
        if existing:
            raise ShoppingListEntryAlreadyExists

        try:
            connection.execute(
                text("""
                    INSERT INTO dbo.shopping_list_entries (client_id, recipe_id, target_servings)
                    VALUES (:client_id, :recipe_id, :target_servings)
                """),
                {
                    "client_id": str(client_id),
                    "recipe_id": recipe_id,
                    "target_servings": target_servings,
                },
            )
        except IntegrityError as error:
            raise ShoppingListEntryAlreadyExists from error
        row = connection.execute(
            text("""
                SELECT TOP 1 id, client_id, recipe_id, target_servings, created_at, updated_at
                FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
                ORDER BY id DESC
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        ).mappings().first()
    return _entry_from_row(row)


def update_shopping_entry(
    client_id: UUID, recipe_id: int, target_servings: int
) -> ShoppingListEntry:
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                SELECT id, client_id, recipe_id, target_servings, created_at, updated_at
                FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        ).mappings().first()
        if not row:
            raise ShoppingListEntryNotFound

        connection.execute(
            text("""
                UPDATE dbo.shopping_list_entries
                SET target_servings = :target_servings,
                    updated_at = SYSUTCDATETIME()
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {
                "client_id": str(client_id),
                "recipe_id": recipe_id,
                "target_servings": target_servings,
            },
        )
        updated = connection.execute(
            text("""
                SELECT id, client_id, recipe_id, target_servings, created_at, updated_at
                FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        ).mappings().first()
    return _entry_from_row(updated)


def delete_shopping_entry(client_id: UUID, recipe_id: int) -> None:
    with engine.begin() as connection:
        existing = connection.execute(
            text("""
                SELECT id FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        ).mappings().first()
        if not existing:
            raise ShoppingListEntryNotFound
        connection.execute(
            text("""
                DELETE FROM dbo.shopping_list_entries
                WHERE client_id = :client_id AND recipe_id = :recipe_id
            """),
            {"client_id": str(client_id), "recipe_id": recipe_id},
        )


def calculate_persisted_shopping_list(client_id: UUID) -> ShoppingListResponse:
    entries = list_shopping_entries(client_id)
    selections = [
        RecipeSelection(recipe_id=entry.recipe_id, target_servings=entry.target_servings)
        for entry in entries
    ]
    return calculate_shopping_list(selections)


def normalize_unit_and_amount(amount: float, unit: str) -> tuple[float, str]:
    """Normalize units to standard base units."""

    u = unit.lower().strip()

    if u in ["kg", "kilogram", "kilograms"]:
        return amount * 1000.0, "g"

    if u in ["l", "liter", "liters"]:
        return amount * 1000.0, "ml"

    return amount, u


def get_recipe_from_catalog(
    recipe_id: int,
    target_servings: int,
) -> dict[str, Any] | None:
    """Retrieve a recipe from the Catalog service over HTTP."""

    if not CATALOG_URL:
        raise HTTPException(
            status_code=503,
            detail="Catalog service URL is not configured.",
        )

    url = (
        f"{CATALOG_URL.rstrip('/')}/recipes/" f"{recipe_id}?servings={target_servings}"
    )

    parsed_url = urlsplit(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise HTTPException(
            status_code=503,
            detail="Catalog service URL must use HTTP or HTTPS.",
        )

    try:
        with urlopen(url, timeout=5) as response:  # nosec B310: scheme is restricted above.
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        if error.code == 404:
            return None

        raise HTTPException(
            status_code=502,
            detail="Catalog service returned an error.",
        ) from error

    except TimeoutError as error:
        raise HTTPException(
            status_code=504,
            detail="Catalog service request timed out.",
        ) from error

    except URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise HTTPException(
                status_code=504,
                detail="Catalog service request timed out.",
            ) from error

        raise HTTPException(
            status_code=503,
            detail="Catalog service is currently unavailable.",
        ) from error

    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=502,
            detail="Catalog service returned an invalid response.",
        ) from error


def calculate_shopping_list(
    selections: list[RecipeSelection],
) -> ShoppingListResponse:
    """Aggregate recipe ingredients and calculate estimated product costs."""

    if not selections:
        return ShoppingListResponse(
            items=[],
            total_estimated_cost=0.0,
        )

    aggregated: dict[int, dict[str, Any]] = {}

    # Obtain recipe information from Catalog through HTTP.
    for selection in selections:
        if selection.target_servings <= 0:
            continue

        recipe = get_recipe_from_catalog(
            selection.recipe_id,
            selection.target_servings,
        )

        if recipe is None:
            raise CatalogRecipeNotFound(selection.recipe_id)

        for ingredient in recipe["ingredients"]:
            ingredient_id = ingredient["id"]

            norm_amount, norm_unit = normalize_unit_and_amount(
                ingredient["amount"],
                ingredient["unit"],
            )

            if ingredient_id in aggregated:
                aggregated[ingredient_id]["total_amount"] += norm_amount
            else:
                aggregated[ingredient_id] = {
                    "id": ingredient_id,
                    "name": ingredient["name"],
                    "category": ingredient.get("category"),
                    "total_amount": norm_amount,
                    "unit": norm_unit,
                }

    # Only access Shopping's own database.
    items: list[ShoppingItem] = []
    total_cost = 0.0

    with engine.connect() as connection:

        for ingredient_id, data in aggregated.items():
            total_amount = round(data["total_amount"], 2)
            unit = data["unit"]

            query = text("""
                SELECT
                    product_name,
                    price,
                    package_size,
                    package_unit
                FROM dbo.supermarket_products
                WHERE ingredient_id = :ingredient_id
                ORDER BY price ASC
            """)

            products = (
                connection.execute(
                    query,
                    {"ingredient_id": ingredient_id},
                )
                .mappings()
                .all()
            )

            product_name = None
            packages_needed = 1
            estimated_price = 0.0

            if products:
                product = products[0]

                product_name = product["product_name"]
                package_size = product["package_size"]
                package_unit = product["package_unit"]
                price = product["price"]

                if package_size and package_size > 0:
                    normalized_package_size, _ = normalize_unit_and_amount(
                        package_size,
                        package_unit if package_unit else unit,
                    )

                    packages_needed = max(
                        1,
                        math.ceil(total_amount / normalized_package_size),
                    )

                    estimated_price = round(
                        packages_needed * price,
                        2,
                    )
                else:
                    estimated_price = round(price, 2)

            total_cost += estimated_price

            items.append(
                ShoppingItem(
                    ingredient_id=ingredient_id,
                    ingredient_name=data["name"],
                    category=data["category"],
                    total_amount=total_amount,
                    unit=unit,
                    suggested_product_name=product_name,
                    packages_needed=packages_needed,
                    estimated_price=estimated_price,
                )
            )

    items.sort(
        key=lambda item: (
            item.category or "",
            item.ingredient_name,
        )
    )

    return ShoppingListResponse(
        items=items,
        total_estimated_cost=round(total_cost, 2),
    )
