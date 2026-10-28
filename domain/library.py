"""
A document in Merit's library: a certificate, a data book, a disposition.

Merit answers for them in two places, and they do not say the same things:

    searchLibrary   every document on a rig. The row carries no riser, no
                    site and no account -- checked against every row of the
                    captured fixture -- so which rig a document is on is
                    known only from which rig was asked about, and which
                    joint it belongs to is not known at all.
    getRiser        one riser, with `attachment`: the one document Merit
                    holds against it as current -- its certificate. The only
                    place a document is tied to a joint, and a read per
                    joint.

So a report over documents is one row per document per rig, and a riser
report carries a riser's certificate as a linked record, read riser by
riser.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

from domain import catalog


def _moment(value) -> Optional[datetime]:
    """An epoch in seconds or milliseconds, as Merit sends either."""
    if not isinstance(value, (int, float)) or isinstance(value, bool) \
            or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


@dataclass(frozen=True)
class LibraryDocument:
    """One document, as either of Merit's answers gives it."""

    id: str
    title: str = ''
    number: str = ''
    type_code: Optional[int] = None
    issued_by: str = ''
    issued: Optional[datetime] = None
    expires: Optional[datetime] = None
    created: Optional[datetime] = None
    revision: str = ''
    filename: str = ''
    size: int = 0
    #: Known from the rig the library was asked about, never from the row.
    rig: str = ''
    #: Known only for a riser's certificate, read off the riser.
    riser_id: str = ''

    @classmethod
    def from_merit(cls, row: Optional[Dict], rig: str = '',
                   riser_id: str = '') -> Optional['LibraryDocument']:
        if not isinstance(row, dict) or not row.get('id'):
            return None
        code = row.get('documentType')
        try:
            code = int(code) if code not in (None, '') else None
        except (TypeError, ValueError):
            code = None
        return cls(
            id=str(row['id']),
            title=str(row.get('certificateTitle') or '').strip(),
            number=str(row.get('certificateNumber') or '').strip(),
            type_code=code,
            issued_by=str(row.get('certificateIssuedBy') or '').strip(),
            issued=_moment(row.get('certificateIssueDate')),
            expires=_moment(row.get('certificateExpirationDate')),
            created=_moment(row.get('createdDate')),
            revision=str(row.get('revision') or '').strip(),
            filename=str(row.get('originalFilename') or '').strip(),
            size=int(row.get('sizeInBytes') or 0),
            rig=rig,
            riser_id=riser_id,
        )

    @property
    def type_name(self) -> str:
        """Merton Riser Certificate, Riser Data Book, ... from the catalogue."""
        return catalog.document_type_name(self.type_code)

    @property
    def size_kb(self) -> Optional[float]:
        return round(self.size / 1024, 1) if self.size else None

    @property
    def in_date(self) -> Optional[bool]:
        """Whether it has not expired yet; None where it never expires."""
        if self.expires is None:
            return None
        return self.expires >= datetime.now()
