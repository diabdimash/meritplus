"""
When something happened, out of whatever Merit wrote it as.

Merit writes a moment four ways, and which one depends on the endpoint:
epoch seconds (inspections, certificates, assessments), epoch
milliseconds (some of the older endpoints), the same numbers as strings,
and ISO strings, sometimes ending in ``Z`` or carrying an offset.

This app read them in about a dozen places, each written for whichever
spelling its author had met, and they disagreed. Some divided milliseconds
down and some handed them straight to `fromtimestamp`, which fails and
reads as no date. Some turned an ISO string ending in ``Z`` into a
timezone-aware datetime, which cannot be compared with the naive ones
everything else holds -- a sort or a "before the cut-off" check over a mix
of the two raises -- and which openpyxl refuses to write. So there is one
reading, and it is this one.

What comes out is always naive local time, because that is what
`datetime.fromtimestamp` gives for an epoch and so what every date in the
app already was: an aware moment is converted to local time first and then
has its zone dropped, so it still names the instant it was written for.

Nothing in this module touches the network or the filesystem.
"""

from datetime import date, datetime, timezone
from typing import Iterable, Mapping, Optional

#: Above this an epoch number is in milliseconds. Ten thousand million
#: seconds is the year 2286, so no seconds value Merit sends gets near it,
#: and the smallest milliseconds value that falls under it is early 1970.
MILLISECONDS_FROM = 1e10


def moment(value) -> Optional[datetime]:
    """
    A naive local datetime for what Merit sent, or None where it is not one.

    Takes epoch seconds or milliseconds as numbers or numeric strings, ISO
    strings with or without a zone, and datetimes and dates as they are.
    Nought and negative epochs are None: Merit sends nought for a date
    nobody set, and 1 January 1970 printed on a certificate is a wrong
    answer where a blank is an honest one.
    """
    if value is None or isinstance(value, bool):
        # A bool is an int to Python, and True is not the first second of
        # 1970.
        return None
    if isinstance(value, datetime):
        return _naive(value)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, (int, float)):
        return _from_epoch(value)
    if isinstance(value, str):
        return _from_text(value)
    return None


def first_moment(source: Optional[Mapping],
                 names: Iterable[str]) -> Optional[datetime]:
    """
    The first of `names` on `source` that reads as a moment.

    For records that carry their date under one of several keys depending
    on the deployment. A key that is present but unreadable is passed over
    rather than ending the search, so a blank `date` does not hide a good
    `dateCreated` behind it.
    """
    if not isinstance(source, Mapping):
        return None
    for name in names:
        found = moment(source.get(name))
        if found is not None:
            return found
    return None


def _from_epoch(number: float) -> Optional[datetime]:
    if number != number or number <= 0:          # NaN is not equal to itself
        return None
    try:
        return datetime.fromtimestamp(
            number / 1000 if number > MILLISECONDS_FROM else number)
    except (ValueError, OSError, OverflowError):
        return None


def _from_text(text: str) -> Optional[datetime]:
    text = text.strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        pass
    else:
        return _from_epoch(number)
    if text[-1:] in ('Z', 'z'):
        # Python reads a trailing Z itself from 3.11; spelled out so that
        # this does not depend on which Python it runs under.
        text = text[:-1] + '+00:00'
    try:
        return _naive(datetime.fromisoformat(text))
    except ValueError:
        return None


def _naive(when: datetime) -> datetime:
    """Local wall-clock time with no zone attached, naming the same instant."""
    if when.tzinfo is None:
        return when
    try:
        return when.astimezone().replace(tzinfo=None)
    except (OSError, OverflowError, ValueError):
        # Windows cannot say what the local offset was before 1970. The
        # instant in UTC is still the right instant, and nothing Merit
        # holds is that old.
        return when.astimezone(timezone.utc).replace(tzinfo=None)
