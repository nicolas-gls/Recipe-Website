from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RecipeSelection(BaseModel):
    recipe_id: int = Field(gt=0)
    target_servings: int = Field(gt=0)


class ShoppingListEntry(BaseModel):
    id: int
    client_id: UUID
    recipe_id: int
    target_servings: int
    created_at: datetime
    updated_at: datetime


class ShoppingListState(BaseModel):
    entries: list[ShoppingListEntry]


class AddShoppingListEntryRequest(BaseModel):
    recipe_id: int = Field(gt=0)
    target_servings: int = Field(gt=0)


class UpdateShoppingListEntryRequest(BaseModel):
    target_servings: int = Field(gt=0)


class ShoppingItem(BaseModel):
    ingredient_id: int
    ingredient_name: str
    category: str | None = None
    total_amount: float
    unit: str
    suggested_product_name: str | None = None
    packages_needed: int = 1
    estimated_price: float = 0.0


class ShoppingListRequest(BaseModel):
    recipes: list[RecipeSelection]


class ShoppingListResponse(BaseModel):
    items: list[ShoppingItem]
    total_estimated_cost: float


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: str
    db: str
    version: str
