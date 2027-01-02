"""Request validation: pydantic schemas and the stable error body the web UI localizes."""

import pytest
from flask import Flask

from erclair_api.errors import ApiError
from erclair_api.routes.schemas import AlbumIn, CreateUserIn, LoginIn, PasswordChangeIn
from erclair_api.validation import is_email, parse


@pytest.fixture
def request_with():
    app = Flask(__name__)
    return lambda body: app.test_request_context(json=body)


def test_api_error_body_is_stable():
    assert ApiError(400, "invalid_input", "Bad.", field="email").to_dict() == {
        "error": "invalid_input",
        "message": "Bad.",
        "field": "email",
    }
    assert ApiError(404, "not_found", "Gone.").to_dict() == {"error": "not_found", "message": "Gone."}


def test_parse_returns_the_model(request_with):
    with request_with({"login": "a", "password": "x"}):
        assert parse(LoginIn) == LoginIn(login="a", password="x")


@pytest.mark.parametrize(
    "model, body, field, message",
    [
        (
            CreateUserIn,
            {"name": "Léa", "login": "lea", "email": "lea@nowhere"},
            "email",
            "Invalid email address.",
        ),
        (CreateUserIn, {"name": "L", "login": "lea"}, "name", None),
        (PasswordChangeIn, {"current_password": "x", "new_password": "short"}, "new_password", None),
        (AlbumIn, {"name": "  a  "}, "name", "At least 2 characters."),
        (LoginIn, None, "login", None),  # no body at all
    ],
)
def test_parse_maps_the_first_error_to_a_field(request_with, model, body, field, message):
    with request_with(body), pytest.raises(ApiError) as e:
        parse(model)
    assert (e.value.status, e.value.code, e.value.field) == (400, "invalid_input", field)
    if message:
        assert e.value.message == message  # "Value error, " prefix stripped


def test_schemas_normalize_input():
    user = CreateUserIn(name="Léa Dupont", login="lea", email="  lea@x.fr ")
    assert user.email == "lea@x.fr"
    assert AlbumIn(name="  Mariage  ").name == "Mariage"


def test_an_email_is_one_address():
    for good in ("a@b.fr", "first.last+tag@mail.example.com", "o'neil@x.test", "léa@éclair.fr"):
        assert is_email(good), good
    for bad in (
        "",
        "a",
        "@b.fr",
        "a@b",
        "a@.b",
        "a@x.test.",
        "a@.x.test",
        "a@x..test",
        "a@b@c.fr",
        "a b@c.fr",
        "a@c.fr\n",
        "a\0@c.fr",
        "a@c.fr,b@c.fr",
        "a@c.fr;b@c.fr",
        "A<a@c.fr>",
        '"a"@c.fr',
    ):
        assert not is_email(bad), bad
