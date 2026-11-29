from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from sqlalchemy import text

from app.catalog.models import (
    ErrorResponse,
    ImageUpdateResponse,
    IngredientOption,
    RecipeDetail,
    RecipeSummary,
    RecipeUpdate,
)
from app.catalog.services import (
    get_recipe_by_id,
    list_ingredients,
    list_recipes,
    update_recipe,
)
from app.database import engine
from app.main_paths import STATIC_DIR

router = APIRouter(prefix="/recipes", tags=["Catalog"])
ingredient_router = APIRouter(prefix="/ingredients", tags=["Catalog"])

ALLOWED_IMAGES = {
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/webp": (".webp", lambda data: data[:4] == b"RIFF" and data[8:12] == b"WEBP"),
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def validate_image_content(content_type: str | None, content: bytes) -> tuple[str, bytes]:
    image_type = ALLOWED_IMAGES.get(content_type or "")
    if not image_type:
        raise HTTPException(
            status_code=415,
            detail="Only JPEG, PNG, and WebP images are supported",
        )
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 5 MB or smaller")
    extension, signature_check = image_type
    if not signature_check(content):
        raise HTTPException(
            status_code=415,
            detail="Uploaded file content does not match its image type",
        )
    return extension, content


@router.get("", response_model=list[RecipeSummary])
def get_recipes(q: str | None = Query(None, description="Search recipes by name")):
    return list_recipes(search_query=q)


@router.get(
    "/{recipe_id}",
    response_model=RecipeDetail,
    responses={404: {"model": ErrorResponse, "description": "Recipe not found."}},
)
def get_recipe(
    recipe_id: int,
    servings: int | None = Query(None, description="Target serving size"),
):
    recipe = get_recipe_by_id(recipe_id=recipe_id, target_servings=servings)
    if not recipe:
        raise HTTPException(
            status_code=404, detail=f"Recipe with ID {recipe_id} not found"
        )
    return recipe


@ingredient_router.get("", response_model=list[IngredientOption])
def get_ingredients(q: str | None = Query(None, description="Search ingredients by name or category")):
    return list_ingredients(search_query=q)


@router.put(
    "/{recipe_id}",
    response_model=RecipeDetail,
    responses={404: {"model": ErrorResponse, "description": "Recipe not found."}},
)
def edit_recipe(recipe_id: int, payload: RecipeUpdate):
    try:
        recipe = update_recipe(recipe_id, payload.name, payload.ingredients, payload.steps)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if not recipe:
        raise HTTPException(status_code=404, detail=f"Recipe with ID {recipe_id} not found")
    return recipe


@router.post("/{recipe_id}/image", response_model=ImageUpdateResponse)
async def upload_recipe_image(recipe_id: int, image: UploadFile = File(...)):  # noqa: B008
    with engine.connect() as connection:
        exists = connection.execute(
            text("SELECT id FROM dbo.recipes WHERE id = :recipe_id"),
            {"recipe_id": recipe_id},
        ).mappings().first()
    if not exists:
        raise HTTPException(status_code=404, detail=f"Recipe with ID {recipe_id} not found")

    content = await image.read(MAX_IMAGE_BYTES + 1)
    extension, content = validate_image_content(image.content_type, content)

    uploads_dir = Path(STATIC_DIR) / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    target = uploads_dir / f"recipe_{recipe_id}{extension}"
    target.write_bytes(content)

    image_url = f"/static/uploads/recipe_{recipe_id}{extension}"
    try:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE dbo.recipes SET image_url = :image_url WHERE id = :recipe_id"),
                {"image_url": image_url, "recipe_id": recipe_id},
            )
    except Exception:
        target.unlink(missing_ok=True)
        raise

    for old_file in uploads_dir.glob(f"recipe_{recipe_id}.*"):
        if old_file != target:
            old_file.unlink(missing_ok=True)
    return {"image_url": image_url}
