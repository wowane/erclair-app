"""How many e-mails visitors can make the instance send: nobody fills a mailbox, nor the bill of the mail service.

Four messages leave without the admin asking: the sign-up link, the confirmation of a new address, the
password-reset link and the sign-in code. Each request goes through `reserve`, which counts over sliding windows:
- per mailbox it is for, and per account it is about (an account can change mailbox between two messages);
- per visitor (`client`: see security/proxies.client_group), when their address is known;
- for all that goes to an address nobody has confirmed yet, sign-ups and new addresses (`API_SIGNUP_DAILY_EMAILS`),
  then for the four together (`API_MAIL_DAILY_LIMIT`).
What the admin sends (invitations, test message) is not counted.

Counts live in Postgres and are taken one at a time (an advisory lock held until the caller's transaction ends):
they hold across processes, replicas and restarts. A message counts when it is asked for, delivered or not.
Rows are dropped after a day and name nobody: mailboxes, accounts and addresses are keyed hashes.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from flask import current_app
from sqlalchemy import delete, func, select

from ..db.models import MailRequest
from ..instance import settings
from ..observability import metrics

log = logging.getLogger("erclair_api.mail")

Kind = Literal["signup", "email_change", "reset", "code"]
UNCONFIRMED: tuple[Kind, ...] = ("signup", "email_change")  # may write to somebody who asked for nothing
# What refused a message: who it is for, whose it is, who asks, the day's unconfirmed addresses, the day's e-mails.
Limit = Literal["mailbox", "account", "client", "signups", "total"]
Window = tuple[int, timedelta]  # at most this many messages in this long

HOUR, DAY = timedelta(hours=1), timedelta(days=1)
_LOCK = 0x6572_6D61_696C  # any number no other advisory lock of this database uses


@dataclass(frozen=True)
class Rules:
    mailbox: tuple[Window, ...] = ()
    account: tuple[Window, ...] = ()
    client: tuple[Window, ...] = ()


RULES: dict[Kind, Rules] = {
    "signup": Rules(mailbox=((1, timedelta(minutes=10)), (3, DAY)), client=((5, HOUR), (10, DAY))),
    "email_change": Rules(mailbox=((1, timedelta(minutes=10)), (3, DAY)), account=((5, DAY),)),
    # Aliases of one mailbox may be several accounts of the same person: it takes more than one account.
    "reset": Rules(mailbox=((20, DAY),), account=((10, DAY),)),  # and a pace, in auth/password_resets.py
    "code": Rules(mailbox=((20, DAY),), account=((10, DAY),)),
}


def mailbox(email: str) -> str:
    """The mailbox behind an address, so that its aliases share one count: `name+tag@` is `name@`, and Gmail
    ignores dots. For counting only: the message goes to the address as typed."""
    local, _, domain = email.strip().lower().partition("@")
    local = local.split("+")[0] or local
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def _hash(what: str, value: str) -> str:
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"mail limits:{what}:{value}".encode(), hashlib.sha256).hexdigest()


def _over(db, windows: tuple[Window, ...], now: datetime, *conditions) -> bool:
    for most, within in windows:
        recent = select(func.count()).where(MailRequest.at > now - within, *conditions)
        if (db.scalar(recent) or 0) >= most:
            return True
    return False


def purge(db) -> None:
    """Only the last day counts: nothing older is kept."""
    db.execute(delete(MailRequest).where(MailRequest.at <= datetime.now(UTC) - DAY))


def reserve(
    db, kind: Kind, *, to: str, account: str | None = None, client: str | None = None
) -> Limit | None:
    """Count one more message of this kind, inside the caller's transaction: None when it may be sent, else what
    refused it. `to` is the address it is for, `account` the id of the account it is about, `client` the visitor
    asking."""
    values = settings.values("signup_daily_emails", "mail_daily_limit")
    signups, total = int(values["signup_daily_emails"]), int(values["mail_daily_limit"])
    rules = RULES[kind]
    box = _hash("mailbox", mailbox(to))
    account = _hash("account", account) if account else None
    client = _hash("client", client) if client else None

    db.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    purge(db)
    now = datetime.now(UTC)
    same_kind, sent = MailRequest.kind == kind, MailRequest.sent.is_(True)
    refused: Limit | None = None
    if client and _over(db, rules.client, now, same_kind, MailRequest.client == client):
        refused = "client"
    elif kind in UNCONFIRMED and _over(db, ((signups, DAY),), now, MailRequest.kind.in_(UNCONFIRMED), sent):
        refused = "signups"
    elif total and _over(db, ((total, DAY),), now, sent):
        refused = "total"
    elif account and _over(db, rules.account, now, same_kind, sent, MailRequest.account == account):
        refused = "account"
    elif _over(db, rules.mailbox, now, same_kind, sent, MailRequest.mailbox == box):
        refused = "mailbox"
    # A mailbox asked for too often is dropped without a word: the visitor asking is counted all the same.
    if refused is None or (refused == "mailbox" and client):
        db.add(
            MailRequest(at=now, kind=kind, mailbox=box, account=account, client=client, sent=refused is None)
        )
        db.flush()
    if refused:
        metrics.MAIL_LIMITED.labels(kind, refused).inc()
        if refused in ("signups", "total"):
            log.warning("%s e-mail not sent: the daily limit is reached (%s)", kind, refused)
    return refused


def sent_today(db) -> dict[str, int]:
    """E-mails counted over the last 24 hours: to unconfirmed addresses (sign-ups and changes), and all of them."""
    recent = select(MailRequest.kind, func.count().label("n")).where(
        MailRequest.at > datetime.now(UTC) - DAY, MailRequest.sent.is_(True)
    )
    counts: dict[str, int] = {row.kind: row.n for row in db.execute(recent.group_by(MailRequest.kind))}
    return {"signups": sum(counts.get(kind, 0) for kind in UNCONFIRMED), "total": sum(counts.values())}
