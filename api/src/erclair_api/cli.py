"""`flask` commands, run on every API start (see the Dockerfile and the Makefile)."""

import click
import requests
from flask import Flask, current_app
from flask.cli import with_appcontext
from sqlalchemy import select

from .accounts import housekeeping
from .accounts.users import sync_admin
from .db import session_scope
from .db.models import User
from .integrations.sftpgo import SFTPGoError
from .observability import audit


def init_app(app: Flask) -> None:
    app.cli.add_command(seed)


def prepare_ftp_server() -> None:
    """The service account, then the FTP accounts in their folders. SFTPGo may not be up yet: never block the start
    (the service account is also made on first use)."""
    server = current_app.extensions["sftpgo"]
    with session_scope() as db:
        user_ids = {str(user_id) for user_id in db.scalars(select(User.id))}
    try:
        server.ensure_service_account()
        changed = server.sync_folders(user_ids)
    except (SFTPGoError, requests.RequestException) as e:
        click.echo(f"Could not set up the FTP server's accounts: {e}", err=True)
        return
    if changed:
        click.echo(f"Pointed {len(changed)} FTP account(s) at the ingest area")


def check_library() -> None:
    """The bucket is the infrastructure's: say when it cannot be used, without blocking the start."""
    state = current_app.extensions["storage"].check()
    if state != "ok":
        bucket = current_app.config["CFG"].s3_library_bucket
        click.echo(f"Warning: S3 library bucket {bucket} is {state.replace('_', ' ')}", err=True)


@click.command("seed")
@with_appcontext
def seed():
    """Idempotent bootstrap: FTP accounts, audit retention, expired sign-ups, then the admin aligned with API_ADMIN_*."""
    cfg = current_app.config["CFG"]
    check_library()
    prepare_ftp_server()
    if purged := audit.purge(cfg.audit_retention_days):
        click.echo(f"Purged {purged} audit events older than {cfg.audit_retention_days} days")
    housekeeping.purge_expired()
    if not cfg.admin_login or not cfg.admin_password:
        click.echo("API_ADMIN_LOGIN/API_ADMIN_PASSWORD not set, skipping admin")
        return
    try:
        click.echo(sync_admin(cfg.admin_login, cfg.admin_password, cfg.admin_email))
    except ValueError as e:
        raise click.ClickException(f"API_ADMIN_*: {e}") from e
