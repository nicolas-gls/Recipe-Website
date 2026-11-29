from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Path

from app.shopping.models import (
    AddShoppingListEntryRequest,
    ErrorResponse,
    ShoppingListEntry,
    ShoppingListResponse,
    ShoppingListState,
    UpdateShoppingListEntryRequest,
)
from app.shopping.services import (
    CatalogRecipeNotFound,
    ShoppingListEntryAlreadyExists,
    ShoppingListEntryNotFound,
    add_shopping_entry,
    calculate_persisted_shopping_list,
    delete_shopping_entry,
    list_shopping_entries,
    update_shopping_entry,
)

router = APIRouter(prefix="/shopping-list", tags=["Shopping List"])


def _client_id(value: UUID | None) -> UUID:
    if value is None:
        raise HTTPException(status_code=422, detail="X-Client-ID header is required")
    return value


@router.get("", response_model=ShoppingListState)
def get_shopping_list(x_client_id: UUID | None = Header(None, alias="X-Client-ID")):  # noqa: B008
    return {"entries": list_shopping_entries(_client_id(x_client_id))}


@router.post(
    "/entries",
    response_model=ShoppingListEntry,
    status_code=201,
    responses={409: {"model": ErrorResponse, "description": "Recipe already selected."}},
)
def add_entry(
    payload: AddShoppingListEntryRequest,
    x_client_id: UUID | None = Header(None, alias="X-Client-ID"),  # noqa: B008
):
    try:
        return add_shopping_entry(
            _client_id(x_client_id), payload.recipe_id, payload.target_servings
        )
    except ShoppingListEntryAlreadyExists as error:
        raise HTTPException(
            status_code=409,
            detail=f"Recipe {payload.recipe_id} is already in this shopping list",
        ) from error


@router.patch(
    "/entries/{recipe_id}",
    response_model=ShoppingListEntry,
    responses={404: {"model": ErrorResponse, "description": "Entry not found."}},
)
def update_entry(
    payload: UpdateShoppingListEntryRequest,
    recipe_id: int = Path(gt=0),
    x_client_id: UUID | None = Header(None, alias="X-Client-ID"),  # noqa: B008
):
    try:
        return update_shopping_entry(
            _client_id(x_client_id), recipe_id, payload.target_servings
        )
    except ShoppingListEntryNotFound as error:
        raise HTTPException(
            status_code=404, detail=f"Recipe {recipe_id} is not in this shopping list"
        ) from error


@router.delete(
    "/entries/{recipe_id}",
    status_code=204,
    responses={404: {"model": ErrorResponse, "description": "Entry not found."}},
)
def delete_entry(
    recipe_id: int = Path(gt=0),
    x_client_id: UUID | None = Header(None, alias="X-Client-ID"),  # noqa: B008
):
    try:
        delete_shopping_entry(_client_id(x_client_id), recipe_id)
    except ShoppingListEntryNotFound as error:
        raise HTTPException(
            status_code=404, detail=f"Recipe {recipe_id} is not in this shopping list"
        ) from error


@router.post(
    "/calculate",
    response_model=ShoppingListResponse,
    responses={
        502: {"model": ErrorResponse, "description": "Catalog returned an invalid or unexpected response."},
        503: {"model": ErrorResponse, "description": "Catalog is unavailable."},
        504: {"model": ErrorResponse, "description": "Catalog request timed out."},
        404: {"model": ErrorResponse, "description": "Catalog recipe not found."},
    },
)
def calculate_saved_shopping_list(
    x_client_id: UUID | None = Header(None, alias="X-Client-ID"),  # noqa: B008
):
    try:
        return calculate_persisted_shopping_list(_client_id(x_client_id))
    except CatalogRecipeNotFound as error:
        raise HTTPException(
            status_code=404,
            detail=f"Recipe with ID {error.args[0]} was not found in Catalog",
        ) from error
