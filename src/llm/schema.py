"""Input and output contracts. Written down before any model call (Stage 1)."""
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Category(str, Enum):
    poetry = "poetry"
    fiction = "fiction"
    mystery_thriller = "mystery_thriller"
    romance = "romance"
    scifi_fantasy = "scifi_fantasy"
    childrens = "childrens"
    young_adult = "young_adult"
    comics = "comics"
    food_drink = "food_drink"
    history = "history"
    music = "music"
    self_help = "self_help"
    nonfiction = "nonfiction"
    other = "other"


class Audience(str, Enum):
    children = "children"
    young_adult = "young_adult"
    adult = "adult"
    all_ages = "all_ages"


class QualityFlag(str, Enum):
    empty_description = "empty_description"
    truncated_description = "truncated_description"
    repeated_text = "repeated_text"


class Source(str, Enum):
    model = "model"
    stub = "stub"
    fallback = "fallback"


class EnrichRequest(BaseModel):
    """What a caller may send. Anything else is a 400 before we spend a model call."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=4000)


class ModelAnswer(BaseModel):
    """What the model must return. Validated strictly: extra fields are a failure, not ignored."""
    model_config = ConfigDict(extra="forbid")

    category: Category
    audience: Audience
    summary: str = Field(min_length=1, max_length=200)
    confidence: float = Field(ge=0.0, le=1.0)


class EnrichResponse(ModelAnswer):
    """What our API returns: the validated model answer plus fields our own code computed."""
    quality_flags: list[QualityFlag]
    prompt_version: str
    source: Source
    repaired: bool = False
