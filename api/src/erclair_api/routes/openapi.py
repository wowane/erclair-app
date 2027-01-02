"""OpenAPI 3.1 description of the API, generated from the routes themselves.

Nothing is written by hand: paths, methods, path parameters come from Flask's URL map, the summary from
each view's docstring, the access level from its guard (auth/sessions.py), and request bodies from the
pydantic model a view passes to `parse(...)`. Served (admin only) at /api/openapi.json and /api/docs.
"""

import inspect
import re

from flask import Flask
from pydantic import BaseModel

from ..auth import sessions
from ..instance import system
from . import schemas

_CONVERTERS = {"uuid": {"type": "string", "format": "uuid"}, "int": {"type": "integer"}}
_PARSE = re.compile(r"\bparse\((\w+)\)")
_QUERY = re.compile(r"request\.args\.get\(\s*\"(\w+)\"")
_STATUS = re.compile(r"""return [^\n]*?,\s*(20\d)\s*$""", re.MULTILINE)
_RULE_PARAM = re.compile(r"<(?:(\w+):)?(\w+)>")
_ACCESS_ERRORS = {
    "user": {"401": "unauthenticated"},
    "admin": {"401": "unauthenticated", "403": "forbidden"},
    "token": {"401": "unauthenticated"},
}
_SCHEMES = {"user": "session", "admin": "session", "token": "library_token"}


def _models(source: str) -> list[type[BaseModel]]:
    found = (getattr(schemas, name, None) for name in _PARSE.findall(source))
    return [m for m in found if isinstance(m, type) and issubclass(m, BaseModel)]


def _operation(app: Flask, endpoint: str, components: dict) -> dict:
    view = app.view_functions[endpoint]
    source = inspect.getsource(inspect.unwrap(view))
    doc = inspect.getdoc(inspect.unwrap(view)) or ""
    access = sessions.access_of(view)
    op: dict = {
        "operationId": endpoint.replace(".", "_"),
        "tags": [endpoint.split(".")[0]],
        "summary": doc.split("\n\n")[0].replace("\n", " ")
        or endpoint.split(".")[-1].replace("_", " ").capitalize(),
        "security": [{_SCHEMES[access]: []}] if access else [],
    }
    if len(doc.split("\n\n")) > 1:
        op["description"] = doc.split("\n\n", 1)[1].replace("\n", " ")
    query = [
        {"name": n, "in": "query", "required": False, "schema": {"type": "string"}}
        for n in dict.fromkeys(_QUERY.findall(source))
    ]
    if query:
        op["parameters"] = query
    models = _models(source)
    if models:
        for model in models:
            schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
            components.update(schema.pop("$defs", {}))
            components[model.__name__] = schema
        refs = [{"$ref": f"#/components/schemas/{m.__name__}"} for m in models]
        op["requestBody"] = {
            "required": True,
            "content": {"application/json": {"schema": refs[0] if len(refs) == 1 else {"oneOf": refs}}},
        }
    status = (_STATUS.findall(source) or ["200"])[0]
    ok = {"description": "No content." if status == "204" else "Success."}
    if status != "204":
        ok["content"] = {"application/json": {"schema": {"type": "object"}}}
    op["responses"] = {status: ok}
    errors = {"400": "invalid_input"} if models else {}
    errors |= _ACCESS_ERRORS.get(access or "", {})
    for code in errors:
        op["responses"][code] = {"$ref": "#/components/responses/Error"}
    return op


def build_spec(app: Flask) -> dict:
    components: dict = {}
    paths: dict = {}
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if rule.endpoint == "static" or not rule.rule.startswith("/api/"):
            continue
        if rule.endpoint.startswith("openapi."):
            continue
        path = _RULE_PARAM.sub(lambda m: "{" + m.group(2) + "}", rule.rule)
        item = paths.setdefault(path, {})
        params = [
            {
                "name": m.group(2),
                "in": "path",
                "required": True,
                "schema": _CONVERTERS.get(m.group(1) or "", {"type": "string"}),
            }
            for m in _RULE_PARAM.finditer(rule.rule)
        ]
        for method in sorted((rule.methods or set()) - {"HEAD", "OPTIONS"}):
            op = _operation(app, rule.endpoint, components)
            if params:
                op["parameters"] = params + op.get("parameters", [])
            if len([m for m in (rule.methods or set()) if m not in ("HEAD", "OPTIONS")]) > 1:
                op["operationId"] += f"_{method.lower()}"
            item[method.lower()] = op
    components_all = {
        "schemas": components
        | {
            "Error": {
                "type": "object",
                "required": ["error", "message"],
                "properties": {
                    "error": {"type": "string", "description": "Stable error code."},
                    "message": {"type": "string", "description": "English fallback message."},
                    "field": {"type": "string", "description": "The offending field, for invalid input."},
                },
            }
        },
        "responses": {
            "Error": {
                "description": "Error.",
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
            }
        },
        "securitySchemes": {
            "session": {
                "type": "apiKey",
                "in": "cookie",
                "name": sessions.COOKIE,
                "description": "Session cookie set by POST /api/auth/login. Writes must be application/json.",
            },
            "library_token": {
                "type": "http",
                "scheme": "bearer",
                "description": "API_LIBRARY_EXPIRED_TOKEN, for the scheduled job that deletes expired photos.",
            },
        },
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "erclair API",
            "version": system.app_version(),
            "description": "Cookie-session REST API behind the web app's /api/* rewrite.",
        },
        "paths": paths,
        "components": components_all,
    }
