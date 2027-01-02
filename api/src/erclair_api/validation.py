from flask import request
from pydantic import BaseModel, ValidationError

from .errors import ApiError

# What would make a header or a mail service read several addresses, or a name, in one.
_NOT_IN_EMAIL = frozenset(',;:<>()[]\\"')


def is_email(value: str) -> bool:
    """One plausible address: something before the only `@`, a dot inside the domain, no whitespace nor separator."""
    local, _, domain = value.partition("@")
    return (
        bool(local)
        and "." in domain
        and all(domain.split("."))  # `x.test.` is `x.test`: one mailbox must not pass for two
        and "@" not in domain
        and not any(c.isspace() or not c.isprintable() or c in _NOT_IN_EMAIL for c in value)
    )


def parse[T: BaseModel](model: type[T]) -> T:
    try:
        return model.model_validate(request.get_json(silent=True) or {})
    except ValidationError as e:
        first = e.errors()[0]
        field = str(first["loc"][0]) if first["loc"] else None
        msg = first["msg"].removeprefix("Value error, ")
        raise ApiError(400, "invalid_input", msg, field=field) from e
