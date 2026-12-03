"""Validation of external payloads into adapter models.

Unknown fields are ignored; missing or mistyped critical fields raise ContractError. Error
messages name the offending fields but never echo values (they may hold personal data).
"""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from marketplace.domain.errors import ContractError

ModelT = TypeVar("ModelT", bound=BaseModel)


class LenientModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


def parse_model(model: type[ModelT], payload: Any, *, what: str, system: str) -> ModelT:
    try:
        return model.model_validate(payload)
    except ValidationError as error:
        fields = ", ".join(
            sorted({".".join(str(p) for p in e["loc"]) or "<root>" for e in error.errors()})
        )
        raise ContractError(
            f"unexpected {what} response (fields: {fields})", system=system
        ) from None
