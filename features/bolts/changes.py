"""
What a sheet asks for, against what Merit holds: the plan, and the check.

Pure. A sheet's rows are matched to assets by serial, each asset's full
record is diffed against what the row asks, and what comes out is a list of
changes a person can read one line at a time before any of them is made.

The check is the other half. It is not known whether saveBoltInsert treats
what it is sent as a patch or as the whole record, and a whole-record save
built from a partial understanding would erase fields nobody meant to
touch. So every save is followed by a read, and the record after is held
against the record before: the fields that were asked to change must have,
and no other field may have moved. A field that moved unasked stops the
run on the first asset, which is exactly where somebody wants to find out.
"""

from dataclasses import dataclass, field as dfield
from typing import Any, Dict, List, Optional, Sequence, Set

from domain.bolts import BoltInsert
from features.bolts import fields
from features.bolts.sheet import Row


@dataclass(frozen=True)
class Change:
    field: fields.Field
    before: Any
    after: Any

    @property
    def said(self) -> str:
        """
        The change in one line, for a log and for a sheet.

        Plain characters: this goes to a console whose encoding is whatever
        the machine's is, and an arrow in it raised inside logging itself,
        mid-run, from a worker thread.
        """
        return (f'{self.field.label}: {fields.shown(self.field, self.before)}'
                f' -> {fields.shown(self.field, self.after)}')


@dataclass
class Planned:
    """One asset, and what the sheet asks of it."""
    serial: str
    asset_id: str
    site: str
    line: int
    asked: Dict[str, Any]
    changes: List[Change] = dfield(default_factory=list)
    record: Optional[Dict] = None
    #: The diff came out empty: the sheet asks for what Merit already holds.
    #: Kept as a fact of its own rather than read off `changes`, because
    #: changes can also be emptied by somebody unticking them, and those are
    #: two different things to say.
    nothing_to_do: bool = False


@dataclass(frozen=True)
class Doubtful:
    """A row whose serial names more than one asset, and why that is."""
    row: Row
    why: str


@dataclass
class Plan:
    matched: List[Planned] = dfield(default_factory=list)
    unmatched: List[Row] = dfield(default_factory=list)
    ambiguous: List[Doubtful] = dfield(default_factory=list)

    @property
    def to_do(self) -> List[Planned]:
        return [p for p in self.matched if p.changes]

    @property
    def already_so(self) -> List[Planned]:
        return [p for p in self.matched if p.nothing_to_do]

    @property
    def change_count(self) -> int:
        return sum(len(p.changes) for p in self.matched)

    @property
    def fields_touched(self) -> List[fields.Field]:
        seen: Dict[str, fields.Field] = {}
        for p in self.matched:
            for c in p.changes:
                seen.setdefault(c.field.key, c.field)
        return list(seen.values())


def normalise(serial) -> str:
    """Spaces and case aside: "pe42-015" is "PE 42-015"."""
    return ''.join(ch for ch in str(serial or '').upper() if not ch.isspace())


def index(assets: Sequence[Dict]) -> Dict[str, List[Dict]]:
    """
    Search rows grouped by normalised serial: every asset that carries it.

    A list rather than one row, because a serial is not always unique.
    Merit has two assets carrying PE 29-005 on one site, and a sheet keyed
    by serial cannot say which of them a row is about.
    """
    by: Dict[str, List[Dict]] = {}
    for row in assets:
        key = normalise(_asset(row).serial_number)
        if key:
            by.setdefault(key, []).append(row)
    return by


def _asset(row: Dict) -> BoltInsert:
    """
    A search row as the domain reads it, or an empty asset where it is not one.

    The rows themselves are kept and passed on, because the save is built
    from the record and not from this; what is read off them here -- the
    serial, the id, the site -- is read the way domain.bolts reads it, so the
    spelling Merit used on this endpoint is not this module's to know.
    """
    return BoltInsert.from_merit(row) or BoltInsert(id='')


def why_doubtful(serial: str, found: Sequence[Dict]) -> str:
    """
    Why a serial cannot be used, said as the fact it is.

    This used to say "on more than one site", which was a guess about the
    cause rather than the fact, and it was wrong the first time somebody met
    it: the two assets were on the same site. What is true is that the
    serial names more than one asset. Where they sit is said after, because
    that is what somebody needs in order to go and look.
    """
    n = len(found)
    where = []
    for row in found:
        name = _asset(row).rig or 'an unnamed site'
        if name not in where:
            where.append(name)
    if len(where) == 1:
        place = f'all on {where[0]}'
    else:
        place = 'on ' + ' and '.join(where)
    return (f'{serial} is the serial of {n} assets, {place}. A sheet keyed '
            'by serial cannot say which one, so this row is left alone.')


def match(rows: Sequence[Row], assets: Sequence[Dict]) -> Plan:
    """The sheet's rows against the assets read, by serial."""
    by = index(assets)
    plan = Plan()
    for row in rows:
        found = by.get(normalise(row.serial)) or []
        if not found:
            plan.unmatched.append(row)
            continue
        if len(found) > 1:
            plan.ambiguous.append(
                Doubtful(row, why_doubtful(row.serial, found)))
            continue
        one = _asset(found[0])
        plan.matched.append(Planned(
            serial=one.serial_number or row.serial,
            asset_id=one.id,
            site=one.rig,
            line=row.line, asked=dict(row.values)))
    return plan


def diff(record: Dict, asked: Dict[str, Any]) -> List[Change]:
    """The changes a request amounts to, against what the record holds.
    A value already so is not a change."""
    out = []
    by_key = fields.by_key()
    for key, after in asked.items():
        f = by_key.get(key)
        if f is None:
            continue
        before = fields.current(record, f)
        if fields.same(before, after):
            continue
        out.append(Change(f, before, after))
    return out


def settle(planned: Planned, record: Dict) -> None:
    """Give a planned asset its record, and work out its changes from it."""
    planned.record = record
    planned.changes = diff(record, planned.asked)
    planned.nothing_to_do = not planned.changes


def mark(planned: Planned, change: Change) -> str:
    """How one change is named when somebody leaves it out by hand."""
    return f'{planned.asset_id}|{change.field.key}'


def without(plan: Plan, left_out: Set[str]) -> Plan:
    """
    The plan less the changes somebody unticked.

    A copy rather than a filter in place: the full plan is what the page
    draws, and the smaller one is what it counts, says and writes. An asset
    whose every change was unticked still knows it had some, which is why
    `already_so` is a fact settled at the diff rather than read off an
    empty list.
    """
    out = Plan(unmatched=list(plan.unmatched), ambiguous=list(plan.ambiguous))
    for p in plan.matched:
        out.matched.append(Planned(
            serial=p.serial, asset_id=p.asset_id, site=p.site, line=p.line,
            asked=p.asked, record=p.record, nothing_to_do=p.nothing_to_do,
            changes=[c for c in p.changes if mark(p, c) not in left_out]))
    return out


def verify(before: Dict, after: Dict, changes: Sequence[Change]) -> List[str]:
    """
    What a read-back says went wrong, if anything did.

    Two kinds of wrong, both named by field. A change that did not land is a
    key Merit ignored -- most likely one this tool derived rather than saw.
    A field that moved without being asked is Merit treating the save as a
    replacement and erasing what the save did not carry, which is the one
    outcome that must stop the run.
    """
    asked = {c.field.key: c for c in changes}
    wrong: List[str] = []
    for f in (fields.KEY,) + fields.FIELDS:
        was, now = fields.current(before, f), fields.current(after, f)
        if f.key in asked:
            want = asked[f.key].after
            if not fields.same(now, want):
                wrong.append(f'{f.label} did not change: still '
                             f'{fields.shown(f, now)}, asked for '
                             f'{fields.shown(f, want)}')
        elif not fields.same(was, now):
            wrong.append(f'{f.label} moved without being asked: '
                         f'{fields.shown(f, was)} became '
                         f'{fields.shown(f, now)}')
    for name in fields.CARRIED:
        if (before.get(name) or None) != (after.get(name) or None):
            wrong.append(f'{name} moved without being asked')
    # And every other key the record carries.
    #
    # Without this the check had the same blind spot as the save: both walk
    # the same list of known fields, so a key `to_save` does not know is not
    # sent, is erased if the save replaces rather than patches, and is then
    # invisible to the very check meant to catch that. Comparing the raw
    # keys is what makes the check independent of the list.
    known = ({f.read for f in (fields.KEY,) + fields.FIELDS}
             | {f.key for f in (fields.KEY,) + fields.FIELDS}
             | set(fields.CARRIED) | {'id'})
    for key in sorted(set(before) | set(after)):
        if key in known:
            continue
        if (before.get(key) or None) != (after.get(key) or None):
            wrong.append(f'{key} moved without being asked')
    return wrong


def diff_said(record: Dict, asked: Dict[str, Any]) -> List[str]:
    """What a write amounted to, against the record it was written over."""
    return [c.said for c in diff(record, asked)] or ['nothing to change']


def sentence(plan: Plan, site_names: Sequence[str]) -> str:
    """
    What is about to be done, in one sentence, before it is.

    Assets and changes both, because "37 assets" and "52 changes" are
    different facts and a person about to type a number should know which
    one they are typing.

    One sentence, and only that. What the sheet asked for and could not have
    is `asides`, said in its own weight underneath: jammed onto the end of
    this it made the sentence somebody has to read before typing a number
    into three clauses about other things.
    """
    assets = len(plan.to_do)
    changes = plan.change_count
    names = [f.label for f in plan.fields_touched]
    which = (', '.join(names[:-1]) + ' and ' + names[-1]
             if len(names) > 1 else (names[0] if names else 'nothing'))
    where = ' and '.join(site_names) if site_names else 'no site'
    return (f'{changes:,} change{"" if changes == 1 else "s"} on '
            f'{assets:,} asset{"" if assets == 1 else "s"}, to {which}, '
            f'on {where}.')


def asides(plan: Plan) -> List[str]:
    """What the sheet asked for and could not have, a fact each."""
    out = []
    if plan.already_so:
        n = len(plan.already_so)
        out.append(f'{n:,} row{"" if n == 1 else "s"} '
                   f'{"already says" if n == 1 else "already say"} what '
                   'Merit holds, so nothing changes there.')
    if plan.unmatched:
        n = len(plan.unmatched)
        out.append(f'{n:,} serial{"" if n == 1 else "s"} on the sheet '
                   f'{"is" if n == 1 else "are"} not an asset on these '
                   'sites.')
    if plan.ambiguous:
        n = len(plan.ambiguous)
        out.append(f'{n:,} serial{"" if n == 1 else "s"} '
                   f'{"names" if n == 1 else "name"} more than one asset, so '
                   f'{"it cannot" if n == 1 else "they cannot"} be used.')
    return out
