"""The API's collaborators, registered on the app at start-up (`create_app`) and reached from here.

One way in for the code that is not a route: tests swap them for fakes through `app.extensions`.
"""

from flask import current_app

from .integrations.ingest_area import IngestArea
from .integrations.sftpgo import SFTPGo
from .integrations.storage import Storage


def sftpgo() -> SFTPGo:
    return current_app.extensions["sftpgo"]


def ingest_area() -> IngestArea:
    return current_app.extensions["ingest_area"]


def storage() -> Storage:
    return current_app.extensions["storage"]
