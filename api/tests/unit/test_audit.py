import logging

from fakes import make_config
from flask import Flask

from erclair_api.observability import audit
from erclair_api.security.proxies import parse_networks


def test_client_ip_reads_the_forwarded_header_of_the_current_request():
    environ = {"REMOTE_ADDR": "10.0.0.9"}
    headers = {"X-Forwarded-For": "203.0.113.7"}
    with Flask("t").test_request_context(headers=headers, environ_base=environ):
        assert audit.client_ip(parse_networks("10.0.0.9")) == "203.0.113.7"
        assert audit.client_ip(()) == "10.0.0.9"


def test_csv_cells_cannot_run_as_formulas():
    assert audit._cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert audit._cell("@x") == "'@x"
    assert audit._cell(None) == "" and audit._cell({"a": 1}) == '{"a":1}' and audit._cell("ok") == "ok"


def test_stdout_can_be_turned_off_and_ignores_the_log_level():
    audit.init_app(make_config(audit_stdout=False))
    assert all(isinstance(h, logging.NullHandler) for h in audit.trail.handlers)
    audit.init_app(make_config(audit_stdout=True))
    assert audit.trail.level == logging.INFO and not audit.trail.propagate
    assert any(isinstance(h, logging.StreamHandler) for h in audit.trail.handlers)


def test_actions_are_unique_and_namespaced():
    assert len(set(audit.ACTIONS)) == len(audit.ACTIONS)
    assert all("." in a and a == a.lower() and len(a) <= 48 for a in audit.ACTIONS)
