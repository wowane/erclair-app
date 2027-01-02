from functools import wraps

from erclair_api.auth.sessions import access_of, admin_required, library_token_required, login_required


def view():
    return "ok"


def passthrough(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)

    return wrapper


def test_an_unguarded_view_lets_anyone_in():
    assert access_of(view) is None
    assert access_of(passthrough(view)) is None


def test_each_guard_says_who_it_lets_in():
    assert access_of(login_required(view)) == "user"
    assert access_of(admin_required(view)) == "admin"
    assert access_of(library_token_required(view)) == "token"
    assert access_of(view) is None  # guarding a view leaves the view itself alone


def test_the_level_survives_stacked_decorators():
    assert access_of(passthrough(login_required(view))) == "user"
    assert access_of(passthrough(admin_required(view))) == "admin"
    assert access_of(login_required(admin_required(view))) == "admin"
