"""The generated OpenAPI description and the admin-only Swagger UI."""

from dataclasses import replace


def test_closed_to_photographers_and_strangers(app, photographer):
    for path in ("/api/openapi.json", "/api/docs"):
        assert photographer.client.get(path).status_code == 403
        assert app.test_client().get(path).status_code == 401


def test_spec_describes_routes(admin):
    r = admin.get("/api/openapi.json")
    assert r.status_code == 200
    spec = r.json
    assert spec["openapi"] == "3.1.0"
    login = spec["paths"]["/api/auth/login"]["post"]
    assert login["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/LoginIn"
    }
    assert "LoginIn" in spec["components"]["schemas"]
    album = spec["paths"]["/api/me/albums/{album_id}"]["delete"]
    assert album["parameters"][0] == {
        "name": "album_id",
        "in": "path",
        "required": True,
        "schema": {"type": "string", "format": "uuid"},
    }
    assert "204" in album["responses"]
    assert album["security"] == [{"session": []}]
    assert spec["paths"]["/api/public/albums/{slug}"]["get"]["security"] == []
    expired = spec["paths"]["/api/library/expired"]["delete"]
    assert expired["security"] == [{"library_token": []}] and "401" in expired["responses"]
    assert "library_token" in spec["components"]["securitySchemes"]
    users = spec["paths"]["/api/admin/users"]["get"]
    assert "403" in users["responses"]
    assert "/api/docs" not in spec["paths"]


def test_every_route_is_documented(app, admin):
    paths = admin.get("/api/openapi.json").json["paths"]
    api_rules = {
        r.rule
        for r in app.url_map.iter_rules()
        if r.rule.startswith("/api/") and not r.endpoint.startswith("openapi.")
    }
    assert len(paths) == len({__import__("re").sub(r"<(?:\w+:)?(\w+)>", r"{\1}", rule) for rule in api_rules})


def test_swagger_page(admin):
    r = admin.get("/api/docs")
    assert r.status_code == 200
    assert "/api/openapi.json" in r.get_data(as_text=True)


def test_off_unless_enabled(app, admin, monkeypatch):
    monkeypatch.setitem(app.config, "CFG", replace(app.config["CFG"], swagger_api_enabled=False))
    for path in ("/api/openapi.json", "/api/docs"):
        assert admin.get(path).status_code == 404
        assert app.test_client().get(path).status_code == 404
