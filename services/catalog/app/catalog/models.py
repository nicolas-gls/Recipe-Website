
from pydantic import BaseModel, Field, field_validator


class IngredientDetail(BaseModel):
    id: int
    name: str
    category: str | None = None
    amount: float
    unit: str


class RecipeSummary(BaseModel):
    id: int
    name: str
    description: str | None = None
    prep_time: int
    cook_time: int
    difficulty: str
    servings: int
    image_url: str | None = None


class RecipeDetail(RecipeSummary):
    steps: list[str]
    ingredients: list[IngredientDetail]


class IngredientOption(BaseModel):
    id: int
    name: str
    category: str | None = None


class RecipeIngredientUpdate(BaseModel):
    ingredient_id: int = Field(gt=0)
    amount: float = Field(gt=0)
    unit: str = Field(min_length=1, max_length=100)

    @field_validator("unit")
    @classmethod
    def unit_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ingredient unit must not be blank")
        return value


class RecipeUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    ingredients: list[RecipeIngredientUpdate]
    steps: list[str] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Recipe name must not be blank")
        return value

    @field_validator("steps")
    @classmethod
    def steps_must_not_be_blank(cls, value: list[str]) -> list[str]:
        cleaned_steps = [step.strip() for step in value]
        if any(not step for step in cleaned_steps):
            raise ValueError("Recipe instructions must not contain blank steps")
        return cleaned_steps


class ImageUpdateResponse(BaseModel):
    image_url: str


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: str
    db: str
    version: str
