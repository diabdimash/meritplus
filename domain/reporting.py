"""
Building a report's rows: the part with no network and no spreadsheet in it.

Every report anybody has asked for has the same skeleton. A spine -- one row
per riser, or per assessment, or per inspection. Something attached to it,
narrowed and then reduced to one record or to all of them. Sometimes a row
that becomes several, because a riser's remaining life is four lines and not
one number. Then columns.

    all risers inspected this year      risers ← inspections in 2026, exists
    major inspection this year          risers ← inspections Major 2026, exists
    latest confirmed assessment         risers ← assessments Confirmed, latest
    remaining life by line              risers ← assessments Major, latest,
                                        expanded over the lines
    every major assessment in 2026      assessments Major 2026, all

The spine keeps every row whether anything attached or not. That is not a
default somebody can change for convenience: two of the reports this was
written from say in as many words that the inventory stays visible, because
a joint with no confirmed assessment is the single most interesting row in
the report and dropping it turns the answer upside down.

What is not here: fetching, Excel, sheets, merged cells, colour. This takes
lists of already-read domain objects and returns lists of dicts. It can be
run against four objects in a test in a millisecond, which is the point --
the shape of a report is where the mistakes are, and they should not need a
rig and a network to find.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------- the fields


@dataclass(frozen=True)
class Field:
    """One thing a column can show, and how to get it."""

    key: str
    title: str
    #: Which object in a row it comes from: the spine, the attached record,
    #: or the part a row was expanded over.
    of: str
    read: Callable[[Any], Any]
    #: True where having it means a call per row rather than one per rig.
    costly: bool = False
    #: Which collection it belongs to, for the fields read off an attached
    #: record. A report attaching inspections must not be offered a well's
    #: columns: they would be chosen, come out empty on every row, and look
    #: like Merit holding nothing rather than the report asking wrongly.
    source: str = ''


def _get(name: str) -> Callable[[Any], Any]:
    """Read an attribute, through a dotted path, tolerating a missing link."""
    parts = name.split('.')

    def reader(obj):
        for part in parts:
            if obj is None:
                return None
            obj = getattr(obj, part, None)
        return obj
    return reader


def fields_of(of: str, *names: str, costly: bool = False,
              source: str = '') -> Tuple[Field, ...]:
    """
    Declare fields from `attribute` or `attribute as Title` strings.

    The titles are written out rather than derived from the attribute name,
    because `joint_number` wants to read "Joint Number" and
    `well_api_number` does not want to read "Well Api Number".
    """
    out = []
    for name in names:
        path, _, title = name.partition(' as ')
        path = path.strip()
        out.append(Field(
            key=f'{of}.{path}',
            title=title.strip() or path.replace('_', ' ').title(),
            of=of, read=_get(path), costly=costly, source=source))
    return tuple(out)


# ------------------------------------------------------------- the reducers

def _dated(records: Sequence, by: str):
    """Those carrying the date being sorted on, newest last."""
    reader = _get(by)
    held = [(reader(r), r) for r in records]
    return sorted(((when, r) for when, r in held if when is not None),
                  key=lambda pair: pair[0])


def reduce_latest(records: Sequence, by: str) -> List:
    """
    The newest one, or none.

    A record with no date on it cannot be the newest and is not silently
    treated as the oldest either -- it is left out of the ordering, and if
    every record lacks the date then nothing is newest and the row attaches
    nothing, which is the truthful answer.
    """
    ordered = _dated(records, by)
    return [ordered[-1][1]] if ordered else []


def reduce_first(records: Sequence, by: str) -> List:
    ordered = _dated(records, by)
    return [ordered[0][1]] if ordered else []


def reduce_all(records: Sequence, by: str = '') -> List:
    return list(records)


REDUCERS: Dict[str, Callable[..., List]] = {
    'latest': reduce_latest,
    'first': reduce_first,
    'all': reduce_all,
    # `exists` and `count` attach nothing and are read off the column
    # instead; see Row.matched and Row.matches.
    'exists': lambda records, by='': [],
    'count': lambda records, by='': [],
}


# ------------------------------------------------------------- the narrowing

@dataclass(frozen=True)
class Narrow:
    """
    One condition on an attached collection.

    `equals` compares case-insensitively on text, because Merit spells a
    type Major in one place and major in another, and a report that
    silently found nothing would read as a rig with no major inspections.
    """

    field: str
    equals: Any = None
    among: Optional[Tuple] = None
    after: Optional[datetime] = None
    before: Optional[datetime] = None
    #: Calendar year, which is how every one of these reports is asked for.
    year: Optional[int] = None
    #: Whether the field has anything in it at all.
    #:
    #: A line with seven years left and no anomaly recorded against it is
    #: assessed and sound, which a remaining-life report wants and an
    #: anomaly report does not. Asking for the parts carrying a life says
    #: that outright, where `recorded_anomalies` answers the other
    #: question and quietly drops them.
    present: Optional[bool] = None

    def holds(self, record) -> bool:
        value = _get(self.field)(record)
        if self.present is not None:
            has = value not in (None, '', [], ())
            if has is not self.present:
                return False
        if self.equals is not None and not _same(value, self.equals):
            return False
        if self.among is not None and not any(
                _same(value, one) for one in self.among):
            return False
        if self.year is not None:
            if not isinstance(value, datetime) or value.year != self.year:
                return False
        if self.after is not None:
            if not isinstance(value, datetime) or value < self.after:
                return False
        if self.before is not None:
            if not isinstance(value, datetime) or value > self.before:
                return False
        return True


def _same(value, wanted) -> bool:
    if isinstance(value, str) or isinstance(wanted, str):
        return str(value or '').strip().casefold() == \
            str(wanted or '').strip().casefold()
    return value == wanted


# ---------------------------------------------------------------- the report

@dataclass(frozen=True)
class Attach:
    """A collection hung off the spine, narrowed and then reduced."""

    source: str
    #: How a record finds its spine row. Both sides are read with a dotted
    #: path, so an assessment joins on `riser_id` and an inspection, which
    #: carries the whole riser, joins on `riser.id`.
    on: str
    to: str = 'id'
    where: Tuple[Narrow, ...] = ()
    reduce: str = 'latest'
    by: str = ''

    def narrowed(self, records: Sequence) -> List:
        return [r for r in records
                if all(rule.holds(r) for rule in self.where)]


@dataclass(frozen=True)
class Expand:
    """
    One row becoming several, over a list the attached record carries.

    The four lines of a riser, read off an assessment's anomalies. Merit
    records a remaining life per line and a report that showed one number
    per joint would be showing whichever line the writer happened to pick.
    """

    #: The attribute holding the list. Which list is the report's choice
    #: and a real one: an assessment's `anomalies` is every part Merit
    #: records against -- six, with two hydraulic lines -- and
    #: `recorded_anomalies` is the ones something was found on. A
    #: remaining-life report wants the second, or every joint grows two
    #: empty rows; an audit of what was looked at wants the first.
    over: str
    #: Which object carries the list: 'attached' or 'spine'. Left blank it
    #: is whichever the report has -- the attached record where something is
    #: attached, the spine where nothing is.
    #:
    #: Both are real. "Remaining life per joint" hangs the assessment off
    #: the riser and expands the attached one; "every major assessment this
    #: year" makes the assessment the spine and expands that. The same four
    #: lines either way.
    of: str = ''
    #: Which of them to keep. Same rules as an attached collection's.
    where: Tuple[Narrow, ...] = ()
    #: The order to put them in, by the value of `order_on`.
    #:
    #: The domain lists a riser's parts alphabetically, which is how their
    #: Merit keys sort and means nothing on a page: every one of these
    #: reports is written Main Tube first, because the main tube is the
    #: riser and the rest are lines hung off it. Anything unnamed keeps
    #: its place at the end, so adding a part to Merit does not drop it
    #: out of a report written before it existed.
    order: Tuple[str, ...] = ()
    order_on: str = ''

    def carried_by(self, report: 'Report') -> str:
        return self.of or ('attached' if report.attach else 'spine')

    def narrowed(self, parts: Sequence) -> List:
        kept = [p for p in parts
                if all(rule.holds(p) for rule in self.where)]
        if not self.order or not self.order_on:
            return kept
        reader = _get(self.order_on)
        wanted = {name.strip().casefold(): at
                  for at, name in enumerate(self.order)}

        def place(pair):
            at, part = pair
            said = str(reader(part) or '').strip().casefold()
            return (wanted.get(said, len(wanted)), at)
        return [part for _, part in sorted(enumerate(kept), key=place)]


@dataclass(frozen=True)
class Report:
    """What somebody asked for, in a form that can be saved and run again."""

    name: str
    spine: str
    columns: Tuple[str, ...]
    attach: Optional[Attach] = None
    expand: Optional[Expand] = None
    where: Tuple[Narrow, ...] = ()
    #: Every spine row, attached or not. See the module note: a joint with
    #: no confirmed assessment is the row somebody is looking for.
    keep_all: bool = True

    def narrowed(self, records: Sequence) -> List:
        return [r for r in records
                if all(rule.holds(r) for rule in self.where)]


# ------------------------------------------------------------------ the rows

@dataclass
class Row:
    """One line of the answer, before anybody decides what it looks like."""

    spine: Any
    attached: Any = None
    part: Any = None
    #: How many records matched before reducing. The `count` and `exists`
    #: reducers read this, and it is what a coverage grid counts.
    matches: int = 0

    @property
    def matched(self) -> bool:
        return self.matches > 0

    def of(self, which: str):
        return {'spine': self.spine, 'attached': self.attached,
                'part': self.part}.get(which)


def build(report: Report, spine: Sequence,
          attached: Optional[Dict[str, List]] = None) -> List[Row]:
    """
    The rows of a report, from objects somebody else has already read.

    `attached` is the attached collection grouped by the key it joins on,
    which the caller builds once rather than this scanning the whole list
    per spine row -- a hundred joints against four hundred assessments is
    forty thousand comparisons done the obvious way.
    """
    rows: List[Row] = []
    joined = attached or {}

    for one in report.narrowed(spine):
        found = []
        if report.attach:
            key = _get(report.attach.to)(one)
            found = report.attach.narrowed(joined.get(_key(key), []))
            kept = REDUCERS[report.attach.reduce](found, report.attach.by)
        else:
            kept = [None]

        if not kept:
            if not report.keep_all:
                continue
            kept = [None]

        for record in kept:
            rows += _expanded(report, one, record, len(found))
    return rows


def _expanded(report: Report, spine, attached, matches: int) -> List[Row]:
    if not report.expand:
        return [Row(spine=spine, attached=attached, matches=matches)]

    holder = attached if report.expand.carried_by(report) == 'attached' \
        else spine
    parts = report.expand.narrowed(_get(report.expand.over)(holder) or [])
    if not parts:
        # Nothing to expand over -- a joint with no assessment, or one whose
        # assessment recorded no lines. One row, so the joint still shows.
        return [Row(spine=spine, attached=attached, matches=matches)]
    return [Row(spine=spine, attached=attached, part=part, matches=matches)
            for part in parts]


def group(records: Sequence, on: str) -> Dict[str, List]:
    """An attached collection keyed by what it joins on."""
    reader = _get(on)
    out: Dict[str, List] = {}
    for record in records:
        out.setdefault(_key(reader(record)), []).append(record)
    return out


def _key(value) -> str:
    return str(value or '').strip()


# --------------------------------------------------------------- the columns

def cells(report: Report, rows: Sequence[Row],
          catalogue: Dict[str, Field]) -> List[Dict[str, Any]]:
    """
    Each row as {column title: value}, in the order the report asked for.

    A column naming a field this report cannot reach -- the attached record
    where nothing is attached -- comes out empty rather than raising. A
    report is run by somebody who wants the rows they can have.
    """
    out = []
    for row in rows:
        made: Dict[str, Any] = {}
        for key in report.columns:
            found = catalogue.get(key)
            if found is None:
                made[key] = None
                continue
            if key == 'match.count':
                made[found.title] = row.matches
            elif key == 'match.exists':
                made[found.title] = row.matched
            else:
                made[found.title] = found.read(row.of(found.of))
        out.append(made)
    return out


def titles(report: Report, catalogue: Dict[str, Field]) -> List[str]:
    return [catalogue[key].title if key in catalogue else key
            for key in report.columns]


def costs(report: Report, catalogue: Dict[str, Field]) -> List[str]:
    """
    Which chosen columns mean a call per record rather than one per rig.

    Asked before a run so somebody choosing remaining life on a hundred
    joints is told it is a hundred reads, rather than finding out by
    watching a progress bar for four minutes.
    """
    return [catalogue[key].title for key in report.columns
            if key in catalogue and catalogue[key].costly]
