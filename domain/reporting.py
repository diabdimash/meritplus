"""
Building a report's rows: the part with no network and no spreadsheet in it.

Every report anybody has asked for has the same skeleton. A spine -- one row
per riser, or per assessment, or per inspection. Something attached to it,
narrowed and then reduced to one record or to all of them. Sometimes a row
that becomes several, because a riser's remaining life is four lines and not
one number. Then columns.

    all risers inspected this year      risers ← inspections this year, exists
    major inspection this year          risers ← inspections Major, this year
    latest confirmed assessment         risers ← assessments Confirmed, latest
    remaining life by line              risers ← assessments, latest,
                                        expanded over the lines
    every major assessment this year    assessments Major this year, all

The spine keeps every row whether anything attached or not. That is not a
default somebody can change for convenience: two of the reports this was
written from say in as many words that the inventory stays visible, because
a joint with no confirmed assessment is the single most interesting row in
the report and dropping it turns the answer upside down.

A run is three steps, not one, because Merit is two-tiered. A search row
carries a record's decision -- its date, status and type -- and not what is
inside it: the per-line remaining life and the welds are on the detail, a
call per record. So rows are PICKED from the search rows, the records that
survived are then read whole where the report needs it, and only then are
rows EXPANDED over the lines. Expanding first, which the first version did,
split every joint over a list that was always empty.

What is not here: fetching, Excel, sheets, merged cells, colour. This takes
lists of already-read domain objects and returns lists of dicts. It can be
run against four objects in a test in a millisecond, which is the point --
the shape of a report is where the mistakes are, and they should not need a
rig and a network to find.
"""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------- the fields

#: What kind of value a field holds, which decides how a condition on it is
#: asked: a choice from Merit's own list, a date, a number, text, yes or no.
CHOICE, DATE, NUMBER, TEXT, FLAG = 'choice', 'date', 'number', 'text', 'flag'


@dataclass(frozen=True)
class Field:
    """One thing a column can show, and how to get it."""

    key: str
    title: str
    #: Which object in a row it comes from: the spine, the attached record,
    #: or the part a row was expanded over. Left blank it is worked out from
    #: `source` and the report -- an assessment's assessor is on the spine of
    #: one report and the attached record of another, and is the same field.
    of: str = ''
    read: Callable[[Any], Any] = lambda _: None
    #: True where having it means a call per record rather than one per rig.
    costly: bool = False
    #: Which collection it belongs to. A report attaching inspections must
    #: not be offered a well's columns: they would be chosen, come out empty
    #: on every row, and look like Merit holding nothing rather than the
    #: report asking wrongly.
    source: str = ''
    kind: str = TEXT
    #: For a CHOICE: the Merit catalogue its values come from, so a
    #: condition offers Merit's own list rather than a box to type into.
    catalog: str = ''
    #: For a CHOICE whose values are not a catalogue -- the lines of a
    #: riser, which are this app's own list -- the values themselves.
    choices: Tuple[str, ...] = ()
    #: The attribute it is read from, for a condition to name. Blank where
    #: the field is not a plain attribute and so cannot be narrowed on.
    path: str = ''
    #: Not read off a record but counted: 'exists' or 'count' of how many
    #: records of `source` matched a row. "Was this joint inspected this
    #: year" is a column of these.
    counts: str = ''
    #: What it is, in a sentence, for whoever hovers over it.
    about: str = ''
    #: The heading it sits under in the column chooser: "Seal dimensions".
    group: str = ''
    #: One column that becomes as many as the run finds. `read` gives a
    #: {label: value} for a record, and every label met across the rows is
    #: a column of its own -- "everything recorded on a part", which is no
    #: fixed list: a choke line carries seal depths and zones a riser's
    #: hardware has never heard of.
    spread: bool = False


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


def _all(name: str) -> Callable[[Any], Optional[List]]:
    """
    Every value a dotted path reaches where it passes through a list, or
    None where it passes through none -- so a plain path reads as before.
    """
    parts = name.split('.')

    def reader(obj):
        held, through = [obj], False
        for part in parts:
            step = []
            for one in held:
                if isinstance(one, (list, tuple)):
                    through = True
                    step.extend(getattr(x, part, None) for x in one
                                if x is not None)
                elif one is not None:
                    step.append(getattr(one, part, None))
            held = step
        # A list at the very end is a value of its own, not one to look
        # through: "it has anomalies" is about the list.
        return held if through else None
    return reader


def fields_of(of: str, *names: str, costly: bool = False,
              source: str = '') -> Tuple[Field, ...]:
    """
    Declare plain text fields from `attribute` or `attribute as Title`.

    Kept for the simple case. domain/report_fields.py declares most fields
    one at a time, because most of them have a kind and a catalogue to say.
    """
    out = []
    for name in names:
        path, _, title = name.partition(' as ')
        path = path.strip()
        out.append(Field(
            key=f'{of}.{path}',
            title=title.strip() or path.replace('_', ' ').title(),
            of=of, read=_get(path), costly=costly, source=source,
            path=path))
    return tuple(out)


def pretty(value) -> str:
    """
    A catalogue name as a person writes it.

    Merit's catalogues shout -- MAJOR, CONFIRMED, ADHOC -- and a spreadsheet
    that does the same reads as an error log. Mixed-case names are already
    written to be read and are left alone.
    """
    text = str(value or '').strip()
    if not text or not (text.isupper() or text.islower()):
        return text
    if text.casefold() in ('adhoc', 'ad hoc'):
        return 'Ad hoc'
    return text.capitalize()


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
    """Every one, oldest first where they carry the date."""
    if not by:
        return list(records)
    dated = [r for _, r in _dated(records, by)]
    undated = [r for r in records if _get(by)(r) is None]
    return dated + undated


REDUCERS: Dict[str, Callable[..., List]] = {
    'latest': reduce_latest,
    'first': reduce_first,
    'all': reduce_all,
    # `exists` and `count` attach nothing and are read off the column
    # instead; see Row.matched and Row.matches.
    'exists': lambda records, by='': [],
    'count': lambda records, by='': [],
}

#: The reducers that hand a record to the row. The other two only count, so
#: nothing downstream -- a column off the record, a split over its lines --
#: has anything to read.
KEEPS_RECORD = ('latest', 'first', 'all')

#: The lists inside a record a row can be split over, and a condition can
#: reach into: "a line's remaining life", "a weld's life".
PART_LISTS = ('anomalies', 'recorded_anomalies', 'welds', 'parts')


# ------------------------------------------------------------- the narrowing

#: A year of 0 is whichever year it is when the report runs, so a report
#: called "this year" keeps being about this year.
THIS_YEAR = 0


@dataclass(frozen=True)
class Narrow:
    """
    One condition.

    Text is compared case-insensitively, because Merit spells a type MAJOR
    in its catalogue, Major in one response and major in another, and a
    report that silently found nothing would read as a rig with no major
    inspections.
    """

    field: str
    equals: Any = None
    #: Any of these. What a condition on a choice from Merit's list holds.
    among: Optional[Tuple] = None
    after: Optional[datetime] = None
    before: Optional[datetime] = None
    #: Calendar year, which is how most of these reports are asked for.
    #: THIS_YEAR (0) is resolved when it runs.
    year: Optional[int] = None
    #: Whether the field has anything in it at all.
    present: Optional[bool] = None
    #: The opposite of what the rest of the condition says: "is not".
    negate: bool = False
    at_least: Optional[float] = None
    at_most: Optional[float] = None
    contains: Optional[str] = None
    #: The last this many days, counted back from when it runs. Twelve months
    #: is 365, and a report asking for it keeps meaning the last year.
    within_days: Optional[int] = None

    def holds(self, record, now: Optional[datetime] = None) -> bool:
        """
        Whether the record passes. A path through a list -- an assessment's
        `anomalies.remaining_life` -- asks about any of them: "a line has a
        remaining life" holds for a major, which recorded one on every line,
        and not for an annual, which recorded none.
        """
        now = now or datetime.now()
        values = _all(self.field)(record)
        if values is None:
            matched = self._matches(_get(self.field)(record), now)
        else:
            matched = any(self._matches(one, now) for one in values)
        return not matched if self.negate else matched

    def _matches(self, value, now: datetime) -> bool:
        if self.present is not None:
            has = value not in (None, '', [], ())
            if has is not self.present:
                return False
        if self.equals is not None and not _same(value, self.equals):
            return False
        if self.among is not None and not any(
                _same(value, one) for one in self.among):
            return False
        if self.contains is not None and \
                self.contains.strip().casefold() not in \
                str(value or '').casefold():
            return False
        if any(x is not None for x in (self.at_least, self.at_most)):
            number = _as_number(value)
            if number is None:
                return False
            if self.at_least is not None and number < self.at_least:
                return False
            if self.at_most is not None and number > self.at_most:
                return False
        if self.year is not None:
            wanted = now.year if self.year == THIS_YEAR else self.year
            if not isinstance(value, (datetime, date)) or value.year != wanted:
                return False
        if self.within_days is not None:
            if not isinstance(value, datetime) or \
                    value < now - timedelta(days=self.within_days):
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


def _as_number(value) -> Optional[float]:
    """
    The value as a number, or None. "nan" and "inf" are not numbers here,
    though Python reads them as floats: every comparison with NaN is false,
    so a remaining life of "nan" passed "at least 5" and "at most 5" both.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def all_hold(rules: Sequence[Narrow], record,
             now: Optional[datetime] = None) -> bool:
    """
    Whether a record passes every condition, the conditions on one list of
    its parts asked of one part together.

    "A part's end is Box end and its grade is at least 4" is a box-end part
    graded 4 or worse. Asked one condition at a time of any part, a box-end
    part graded 1 beside a pin-end part graded 4 would pass it, and a grade
    would be read off an end nobody asked about. A line's name and its
    remaining life are the same: one line has to have both. A condition
    with "not" is asked of that part too -- "a part whose grade is not 5".
    """
    from dataclasses import replace
    together: Dict[str, List[Narrow]] = {}
    for rule in rules:
        head, dot, _ = rule.field.partition('.')
        if dot and head in PART_LISTS:
            together.setdefault(head, []).append(rule)
        elif not rule.holds(record, now):
            return False
    for head, asked in together.items():
        inner = [replace(rule, field=rule.field.partition('.')[2])
                 for rule in asked]
        parts = _get(head)(record) or ()
        if not any(all(rule.holds(part, now) for rule in inner)
                   for part in parts if part is not None):
            return False
    return True


# ---------------------------------------------------------------- the report

@dataclass(frozen=True)
class Attach:
    """
    A collection linked to the rows, narrowed and then reduced.

    A report may link several -- a riser's latest assessment and whether it
    was inspected this year sit side by side on one row -- but only one of
    each kind, so a column such as Assessor always means the one linked
    assessment and never "which of the two".
    """

    source: str
    #: How a record finds its spine row. Both sides are read with a dotted
    #: path, so an assessment joins on `riser_id` and an inspection, which
    #: carries the whole riser, joins on `riser.id`.
    on: str
    to: str = 'id'
    where: Tuple[Narrow, ...] = ()
    reduce: str = 'latest'
    by: str = ''
    #: Leave out a row with none of these. Off by default, and for a reason
    #: the module note gives: the joint with no confirmed assessment is the
    #: row somebody is looking for.
    required: bool = False
    #: Where the rows are split into this record's parts -- a riser's lines,
    #: from its assessment -- whether each part may come from a record of
    #: its own. Off, the row takes one record and every part from it, and a
    #: condition on a part is about any of them. On, each part takes the
    #: latest record in which *it* passes the conditions on parts: a line
    #: re-measured on its own since the major is read from the
    #: re-measurement, the others from the major.
    per_part: bool = False

    def narrowed(self, records: Sequence) -> List:
        return [r for r in records
                if all_hold(self.record_rules, r)]

    @property
    def record_rules(self) -> Tuple['Narrow', ...]:
        """
        The conditions on the linked record as a whole. Without per_part
        that is all of them, a condition on a part asking about any part.
        """
        if not self.per_part:
            return self.where
        return tuple(r for r in self.where
                     if r.field.split('.')[0] not in PART_LISTS)

    @property
    def line_rules(self) -> Tuple['Narrow', ...]:
        """
        The conditions on the line each row is, read without the prefix.

        With per_part, the conditions on parts are checked part by part,
        against the row's own part -- "a line's remaining life is not
        blank" then picks, for each line, the latest record in which that
        line has one. Without it there are none: those conditions are on
        the record, about any of its parts.
        """
        from dataclasses import replace
        if not self.per_part:
            return ()
        return tuple(replace(r, field=r.field.split('.', 1)[1])
                     for r in self.where
                     if r.field.split('.')[0] in PART_LISTS)

    @property
    def keeps_record(self) -> bool:
        return self.reduce in KEEPS_RECORD

    @property
    def multiplies(self) -> bool:
        """Whether this link can give a row more than one row."""
        return self.reduce == 'all'


#: The lists only an assessment's detail carries. A split over one of these
#: needs the record read whole before it can split anything.
DETAIL_LISTS = ('anomalies', 'recorded_anomalies', 'welds', 'parts')

#: Which collection carries the lists a row can be split over.
SPLITS_FROM = {
    'anomalies': 'assessments',
    'recorded_anomalies': 'assessments',
    'welds': 'assessments',
    # An inspection's parts -- Box end > Choke Line -- on its detail.
    'parts': 'inspections',
}


class _Blank:
    """A part nothing was recorded against: its name, and nothing else."""

    def __init__(self, **said):
        self.__dict__.update(said)

    def __getattr__(self, name):
        return None


@dataclass(frozen=True)
class Expand:
    """
    One row becoming several, over a list a record in the row carries.

    The four lines of a riser, read off an assessment's anomalies. Merit
    records a remaining life per line and a report that showed one number
    per joint would be showing whichever line the writer happened to pick.
    """

    #: The attribute holding the list. Which list is the report's choice
    #: and a real one: an assessment's `anomalies` is every part Merit
    #: records against -- six, with two hydraulic lines -- and
    #: `recorded_anomalies` is the ones something was found on. A
    #: remaining-life report wants the first, narrowed to lines carrying a
    #: life; an anomaly report wants the second.
    over: str
    #: Which object carries the list: 'spine', or 'link.<source>'. Left
    #: blank it is worked out: the rows themselves if they are what carries
    #: the list, else the linked record that does.
    of: str = ''
    #: Which of them to keep. Same rules as a linked collection's.
    where: Tuple[Narrow, ...] = ()
    #: The order to put them in, by the value of `order_on`. The domain lists
    #: a riser's parts alphabetically, which is how their Merit keys sort and
    #: means nothing on a page: these reports are written main tube first.
    #: Anything unnamed keeps its place at the end.
    order: Tuple[str, ...] = ()
    order_on: str = ''

    def carried_by(self, report: 'Report') -> str:
        if self.of and self.of != 'attached':
            return self.of
        carrier = SPLITS_FROM.get(self.over, '')
        if not carrier or report.spine == carrier:
            return 'spine'
        return f'link.{carrier}'

    def blanks(self) -> List:
        """
        A part for each name in `order`, carrying its name and nothing
        else -- the lines of a joint nothing was recorded against.
        """
        if not self.order or not self.order_on:
            return []
        return [_Blank(**{self.order_on: name}) for name in self.order]

    def keeps(self, part) -> bool:
        return all(rule.holds(part) for rule in self.where)

    def name_of(self, part) -> str:
        """Which part this is -- the line's name -- for telling them apart."""
        said = _get(self.order_on or 'part')(part)
        if said in (None, ''):
            return f'#{id(part)}'
        return str(said).strip().casefold()

    def narrowed(self, parts: Sequence) -> List:
        return self.ordered([p for p in parts if self.keeps(p)])

    def ordered(self, kept: Sequence) -> List:
        kept = list(kept)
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
    #: What is linked to each row, at most one of each kind, in the order
    #: the sentence reads them.
    links: Tuple[Attach, ...] = ()
    expand: Optional[Expand] = None
    where: Tuple[Narrow, ...] = ()
    #: Risers only: read the whole fleet, scrapped and not-in-programme
    #: joints with it. Merit's own search leaves those two out, which is
    #: right for "what is on the rig" and wrong for "what did we scrap".
    whole_fleet: bool = False
    #: Which saved report this is, whatever it is called. Given once, when
    #: it is first kept, and never changed: a rename is the same report, and
    #: a run started before one is still that report's run. Not part of
    #: what the report asks, so two reports asking the same thing are equal.
    id: str = field(default='', compare=False)

    def narrowed(self, records: Sequence) -> List:
        return [r for r in records
                if all_hold(self.where, r)]

    def link(self, source: str) -> Optional[Attach]:
        return next((one for one in self.links if one.source == source), None)

    def with_link(self, made: Attach) -> 'Report':
        """This report with `made` in place of its link of the same kind."""
        from dataclasses import replace
        if self.link(made.source) is None:
            return replace(self, links=self.links + (made,))
        return replace(self, links=tuple(
            made if one.source == made.source else one
            for one in self.links))

    def without_link(self, source: str) -> 'Report':
        from dataclasses import replace
        return replace(self, links=tuple(one for one in self.links
                                         if one.source != source))


# ------------------------------------------------------------------ the rows

@dataclass
class Row:
    """One line of the answer, before anybody decides what it looks like."""

    spine: Any
    #: The record each link kept for this row, by the link's source.
    linked: Dict[str, Any] = field(default_factory=dict)
    part: Any = None
    #: How many records of each link matched before reducing. The `count`
    #: and `exists` columns read this, and it is what a coverage grid
    #: counts.
    matches: Dict[str, int] = field(default_factory=dict)
    #: For a link with a condition on the row's own line: every record that
    #: passed its other conditions, in the order it reduces -- newest first
    #: for the latest -- for the split to choose one per line from.
    history: Dict[str, List] = field(default_factory=dict)

    def matched(self, source: str) -> bool:
        return self.matches.get(source, 0) > 0

    def of(self, which: str):
        """
        The object at `spine`, `part`, `link.<source>`, or a path below
        one of them.
        """
        head, _, rest = (which or '').partition('.')
        if head == 'link':
            source, _, rest = rest.partition('.')
            held = self.linked.get(source)
        else:
            held = {'spine': self.spine, 'part': self.part}.get(head)
        return _get(rest)(held) if rest else held


def pick(report: Report, spine: Sequence,
         linked: Optional[Dict[str, Dict[str, List]]] = None) -> List[Row]:
    """
    One row per spine record and per kept linked record, not yet split.

    `linked` holds each linked collection grouped by the key it joins on,
    keyed by its source, built once by the caller rather than scanned per
    spine row -- a hundred joints against four hundred assessments is forty
    thousand comparisons done the obvious way.

    Only one link may keep every record (the builder will not let a second
    one): two would give a row for each pair, and a joint with three
    inspections and two assessments would come out as six rows that mean
    nothing.
    """
    rows: List[Row] = []
    joined = linked or {}

    for one in report.narrowed(spine):
        kept: Dict[str, List] = {}
        matches: Dict[str, int] = {}
        history: Dict[str, List] = {}
        left_out = False
        for link in report.links:
            key = _get(link.to)(one)
            found = link.narrowed(joined.get(link.source, {})
                                  .get(_key(key), []))
            matches[link.source] = len(found)
            if not found and link.required:
                left_out = True
                break
            kept[link.source] = REDUCERS[link.reduce](found, link.by)
            if link.per_part:
                ordered = [r for _, r in _dated(found, link.by)]
                history[link.source] = ordered[::-1] \
                    if link.reduce == 'latest' else ordered
        if left_out:
            continue

        many = next((link.source for link in report.links
                     if link.multiplies and kept.get(link.source)), None)
        single = {source: (records[0] if records else None)
                  for source, records in kept.items() if source != many}
        for record in (kept[many] if many else [None]):
            held = dict(single)
            if many:
                held[many] = record
            rows.append(Row(spine=one, linked=held, matches=dict(matches),
                            history=dict(history)))
    return rows


def expand_rows(report: Report, rows: Sequence[Row]) -> List[Row]:
    """
    Each picked row split over the list it carries, where the report splits.

    A row whose record has nothing to split over -- a joint with no
    assessment, or one whose assessment recorded no lines -- stays one row,
    so the joint still shows.
    """
    if not report.expand:
        return list(rows)
    out: List[Row] = []
    by = report.expand.carried_by(report)
    link = report.link(by[len('link.'):]) if by.startswith('link.') else None
    for row in rows:
        if link is not None and link.per_part:
            out += _per_line(report.expand, row, link)
            continue
        holder = row.of(by)
        parts = report.expand.narrowed(_get(report.expand.over)(holder) or [])
        if not parts and holder is None:
            # Nothing linked to split -- a joint with no assessment that
            # qualifies. Where the split knows its parts by name, the joint
            # still gets a row for each, named and blank, so a per-line
            # sheet is every joint by every line and its gaps line up.
            parts = report.expand.narrowed(report.expand.blanks())
        if not parts:
            out.append(row)
            continue
        out += [Row(spine=row.spine, linked=row.linked, part=part,
                    matches=row.matches) for part in parts]
    return out


def line_holds(part, link: Attach) -> bool:
    """Whether a line passes the link's conditions on the row's own line."""
    return all(rule.holds(part) for rule in link.line_rules)


def _per_line(expand: Expand, row: Row, link: Attach) -> List[Row]:
    """
    A row per line, each carrying the first record in the link's order --
    the newest, for the latest -- in which that line passes the link's
    conditions on it.

    Which lines appear is the split's own conditions. A line no record
    passes for is still a row, named and nothing else -- not the newest
    record's values, which are the ones its condition turned down.
    """
    source = link.source
    named = expand.order_on or 'part'
    chosen: Dict[str, Tuple[Any, Any]] = {}
    for record in row.history.get(source, []):
        for part in _get(expand.over)(record) or []:
            if not expand.keeps(part):
                continue
            name = expand.name_of(part)
            if name not in chosen and line_holds(part, link):
                chosen[name] = (record, part)
    for part in expand.narrowed(expand.blanks()):
        chosen.setdefault(expand.name_of(part), (None, part))
    for record in row.history.get(source, []):
        # Lines a record has that the split's names did not list.
        for part in _get(expand.over)(record) or []:
            if expand.keeps(part):
                chosen.setdefault(expand.name_of(part), (
                    None, _Blank(**{named: _get(named)(part)})))
    if not chosen:
        return [row]
    by_part = {id(part): record for record, part in chosen.values()}
    parts = expand.ordered([part for _, part in chosen.values()])
    return [Row(spine=row.spine, linked={**row.linked,
                                         source: by_part[id(part)]},
                part=part, matches=row.matches, history=row.history)
            for part in parts]


def build(report: Report, spine: Sequence,
          linked: Optional[Dict[str, Dict[str, List]]] = None) -> List[Row]:
    """
    Pick and expand in one go, for records already read whole.

    A run against Merit does the two apart, with the details read between
    them -- see `needs_detail`.
    """
    return expand_rows(report, pick(report, spine, linked))


#: Which collection each split's parts belong to, for the fields to know
#: whether they can be reached. Both kinds of line are lines.
PART_SOURCE = {
    'anomalies': 'lines',
    'recorded_anomalies': 'lines',
    'welds': 'welds',
    'parts': 'parts',
}

#: Records that carry the riser they are about, so a report over them can
#: still show the joint number without linking anything.
HOLDS_RISER = ('assessments', 'inspections')


def reach(report: Report, source: str, counted: bool = False) -> Optional[str]:
    """
    Where in a row of this report a field from `source` is read, or None.

    None is the answer that matters. A column the report cannot reach comes
    out empty on every row, which reads as Merit holding nothing rather than
    the report asking wrongly -- so the builder asks this before offering
    one, and flags a chosen one when a later change makes it None.

    A counted field (how many inspections) needs the link to exist and
    nothing more; a read one needs the link to keep a record to read.
    """
    if counted:
        return 'spine' if report.link(source) else None
    if source == report.spine:
        return 'spine'
    link = report.link(source)
    if link is not None:
        return f'link.{source}' if link.keeps_record else None
    if report.expand and source == PART_SOURCE.get(report.expand.over):
        return 'part'
    if source == 'risers' and report.spine in HOLDS_RISER:
        return 'spine.riser'
    return None


def needs_detail(report: Report, catalogue: Dict[str, Field]) -> bool:
    """
    Whether the records a run picks must be read whole before the end.

    A costly column needs it. So does a split over the lines or the welds,
    which are on the detail and nowhere else, and so does a condition on
    one of those lines -- "remaining life under five" narrows a list that a
    search row does not have.
    """
    if costs(report, catalogue):
        return True
    if report.expand and report.expand.over in DETAIL_LISTS:
        return True
    return False


def group(records: Sequence, on: str) -> Dict[str, List]:
    """A linked collection keyed by what it joins on."""
    reader = _get(on)
    out: Dict[str, List] = {}
    for record in records:
        out.setdefault(_key(reader(record)), []).append(record)
    return out


def _key(value) -> str:
    return str(value or '').strip()


# --------------------------------------------------------------- the columns

def spread_labels(report: Report, rows: Sequence[Row],
                  catalogue: Dict[str, Field]) -> Dict[str, List[str]]:
    """
    For each spreading column, every label its records carry across these
    rows, in the order they are first met -- the columns it becomes. One
    that finds nothing stays one empty column under its own title, so the
    sheet still shows it was asked for, and nothing beside it moves.
    """
    out: Dict[str, List[str]] = {}
    for key in report.columns:
        found = catalogue.get(key)
        if found is None or not found.spread:
            continue
        where = found.of or reach(report, found.source)
        seen: Dict[str, None] = {}
        for row in rows:
            values = found.read(row.of(where)) if where else None
            for label in values or {}:
                seen.setdefault(label, None)
        out[key] = list(seen) or [found.title]
    return out


def headers(report: Report, catalogue: Dict[str, Field],
            rows: Optional[Sequence[Row]] = None,
            spread: Optional[Dict[str, List[str]]] = None
            ) -> List[Tuple[str, str, str]]:
    """
    (column key, label, header) for every column of the sheet, in order.

    The label is what a field -- or, given the rows, each of the columns a
    spreading field becomes -- calls itself; the header is what the sheet
    is headed, and no two in a report are the same. Twenty-odd titles are
    shared between records: an assessment's Inspection Type and an
    inspection's, a riser's Rig and a well's. The rows are keyed by the
    header, and two columns under one title were one value written twice,
    so an assessment's type showed the inspection's. Where a label is
    shared, each column carrying it says which record it is from:
    "Inspection Type (Assessment)", "Inspection Type (Inspection)".
    """
    from domain.report_fields import SOURCE_TITLES

    if spread is None and rows is not None:
        spread = spread_labels(report, rows, catalogue)
    spread = spread or {}
    out: List[Tuple[str, str, str]] = []
    for key in report.columns:
        found = catalogue.get(key)
        if found is not None and found.spread and rows is not None:
            out += [(key, label, '') for label in spread.get(key, [])]
        else:
            out.append((key, found.title if found else key, ''))

    shared = {label for _, label, _ in out
              if sum(1 for _, other, _ in out if other == label) > 1}
    used: Dict[str, int] = {}
    headed: List[Tuple[str, str, str]] = []
    for key, label, _ in out:
        head = label
        if label in shared:
            source = catalogue[key].source if key in catalogue else ''
            head = f'{label} ({SOURCE_TITLES.get(source, source or "?")})'
        # Two columns of one record can still share a label -- two that
        # spread over the same readings -- and are numbered.
        used[head] = used.get(head, 0) + 1
        if used[head] > 1:
            head = f'{head} {used[head]}'
        headed.append((key, label, head))
    return headed


def cells(report: Report, rows: Sequence[Row],
          catalogue: Dict[str, Field]) -> List[Dict[str, Any]]:
    """
    Each row as {column header: value}, in the order the report asked for,
    under the headers `headers` gives -- each one the report's only column
    of that name.

    A column naming a field this report cannot reach -- a linked record
    where nothing is linked -- comes out empty rather than raising. A
    report is run by somebody who wants the rows they can have. A spreading
    column is a column per label its records carry; a row whose record
    lacks one is blank in it.
    """
    spread = spread_labels(report, rows, catalogue)
    head = {(key, label): header for key, label, header
            in headers(report, catalogue, rows, spread)}
    out = []
    for row in rows:
        made: Dict[str, Any] = {}
        for key in report.columns:
            found = catalogue.get(key)
            if found is None:
                made[head[(key, key)]] = None
                continue
            if found.spread:
                where = found.of or reach(report, found.source)
                values = (found.read(row.of(where)) if where else None) or {}
                for label in spread.get(key, []):
                    made[head[(key, label)]] = values.get(label)
                continue
            title = head[(key, found.title)]
            if found.counts:
                if report.link(found.source) is None:
                    made[title] = None
                elif found.counts == 'count':
                    made[title] = row.matches.get(found.source, 0)
                else:
                    made[title] = row.matched(found.source)
                continue
            where = found.of or reach(report, found.source)
            value = found.read(row.of(where)) if where else None
            if found.kind == CHOICE and isinstance(value, str):
                value = pretty(value)
            made[title] = value
        out.append(made)
    return out


def titles(report: Report, catalogue: Dict[str, Field],
           rows: Optional[Sequence[Row]] = None) -> List[str]:
    """
    The columns' headers, in order, as `headers` makes them. Given the
    rows, a spreading column is the headers it becomes; without them, its
    own title.
    """
    return [header for _, _, header in headers(report, catalogue, rows)]


def costs(report: Report, catalogue: Dict[str, Field]) -> List[str]:
    """
    Which chosen columns mean a call per record rather than one per rig.

    Asked before a run so somebody choosing remaining life on a hundred
    joints is told it is a hundred reads, rather than finding out by
    watching a progress bar for four minutes.
    """
    return [catalogue[key].title for key in report.columns
            if key in catalogue and catalogue[key].costly]
