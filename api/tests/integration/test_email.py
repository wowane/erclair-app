"""A photographer can change their e-mail address, and nothing else about how they sign in."""


def put(client, email):
    return client.put("/api/me/email", json={"email": email})


def test_change_email(photographer):
    r = put(photographer.client, " New@Example.FR ")
    assert r.status_code == 200 and r.json["user"]["email"] == "new@example.fr"
    assert r.json["user"]["login"] == photographer.login
    assert photographer.client.get("/api/auth/me").json["user"]["email"] == "new@example.fr"


def test_email_can_be_removed(photographer):
    assert put(photographer.client, "").json["user"]["email"] is None


def test_email_must_be_valid_and_free(photographer, make_photographer):
    other = make_photographer()
    r = put(photographer.client, other.email)
    assert (r.status_code, r.json["error"], r.json["field"]) == (409, "email_taken", "email")
    r = put(photographer.client, "nope")
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", "email")
    assert put(photographer.client, photographer.email).status_code == 200  # unchanged is fine


def test_login_cannot_be_changed(photographer):
    put(photographer.client, "x@example.fr")
    r = photographer.client.put("/api/me/email", json={"email": "x@example.fr", "login": "other"})
    assert photographer.client.get("/api/auth/me").json["user"]["login"] == photographer.login
    assert r.status_code == 200


def test_admin_email_is_managed_by_the_deployment(admin):
    r = put(admin, "x@example.fr")
    assert (r.status_code, r.json["error"]) == (400, "managed_by_deployment")


def test_email_requires_a_session(app):
    assert put(app.test_client(), "x@example.fr").status_code == 401
