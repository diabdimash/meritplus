"""
What a row needs before a certificate can be written from it.

A joint with no number and no dates produces a document with blanks where the
three things that identify it and date it should be, and that document goes
to a customer.
"""

from datetime import datetime
from typing import Dict, List

from features.cos import reader

#: What a certificate cannot be written without. A joint with no number and no
#: dates produces a document with blanks where the three things that identify
#: it and date it should be, and that document goes to a customer.
REQUIRED = (('certNum', 'certificate number'),
            ('SerialNum', 'serial number'),
            ('IssueDate', 'last inspection date'),
            ('NextInspectDate', 'next inspection date'))

#: Columns holding a date, which is edited as text and stored as a date.
#: Of the required ones, the two that have to read as a date and not merely
#: be filled in. A cell holding "TBC" is filled in. It printed on the
#: certificate as TBC and was filed in Merit as the day the button was
#: pressed, because the only check was that the cell was not empty.
DATE_COLUMNS = ('IssueDate', 'NextInspectDate')


def _missing_for(entry: Dict) -> List[str]:
    """
    What this row still needs before a certificate can be written from it.

    A date is checked for being a date, not for being typed in. Presence alone
    let "TBC" through the gate, on to the document as the words TBC, and into
    Merit as today: the document and the record then disagreed, and neither
    said anything was wrong.
    """
    short = []
    for name, what in REQUIRED:
        value = entry.get(name)
        if not _has(value):
            short.append(what)
        elif name in DATE_COLUMNS and _as_date(value) is None:
            short.append(f'{what} that reads as a date (10-Aug-26)')
    return short


def _has(value) -> bool:
    return value not in (None, '') and str(value).strip().lower() not in ('', 'nan')


def _as_date(value):
    """
    A row's date, whether it is already one or was typed as text.

    None when it is neither. This used to fall back to the current date, which
    meant a cell nobody could read was filed against the customer's joint as
    today rather than refused, and quietly.
    """
    if isinstance(value, datetime):
        return value
    return reader.parse_date(value)
