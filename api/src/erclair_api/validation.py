from flask import request
from pydantic import BaseModel, ValidationError

from .errors import ApiError


def is_email(value: str) -> bool:
    """A plausible address: something before the `@`, a dot in the domain, no whitespace."""
    local, _, domain = value.rpartition("@")
    return bool(local) and "." in domain and not any(c.isspace() for c in value)


def parse[T: BaseModel](model: type[T]) -> T:
    try:
        return model.model_validate(request.get_json(silent=True) or {})
    except ValidationError as e:
        first = e.errors()[0]
        field = str(first["loc"][0]) if first["loc"] else None
        msg = first["msg"].removeprefix("Value error, ")
        raise ApiError(400, "invalid_input", msg, field=field) from e
