# FlyRank A9 — record schema and normalization (Stage 4).

import re
from typing import Literal, Optional

from pydantic import BaseModel, field_validator

# \u00a3 is the £ sign, written as an escape so the file encoding can't break it.
PRICE_RE = re.compile(r"\u00a3\s*(\d+(?:\.\d{1,2})?)")
MORE_RE = re.compile(r"\s*\.\.\.more$")


class BookRecord(BaseModel):
    title: str
    product_url: str
    price_text: str
    price_gbp: float
    availability_text: str
    rating_text: Literal["One", "Two", "Three", "Four", "Five"]
    description: Optional[str] = None
    source_page: str
    fetched_at: str

    @field_validator("title", "availability_text")
    @classmethod
    def must_not_be_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("product_url", "source_page")
    @classmethod
    def must_be_https(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("must be an absolute https URL")
        return value

    @field_validator("price_gbp")
    @classmethod
    def must_be_positive(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("price must be positive")
        return value


def build_record(raw: dict) -> dict:
    """Normalize one raw record and validate it. Raises ValueError on failure."""
    match = PRICE_RE.search(raw.get("price_text") or "")
    if match is None:
        raise ValueError(f"no pound amount in price_text: {raw.get('price_text')!r}")

    description = raw.get("description")
    if description is not None:
        # Strip only the site's truncation marker. Never remove repeated text.
        description = MORE_RE.sub("", description) or None

    data = {
        **raw,
        "price_gbp": float(match.group(1)),
        "description": description,
    }
    return BookRecord(**data).model_dump()
