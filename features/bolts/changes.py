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
from typing import Any, Dict, List, Optional, Sequence, Tuple

from features.bolts import fields
from features.bolts.sheet import Row


@dataclass(frozen=True)
class Change:
    field: fields.Field
    before: Any
    after: Any

    @property
    def said(self) -> str:
        return (f'{self.field.label}: {fields.shown(self.field, self.before)}'
                f' → {fields.shown(self.field, self.after)}')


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


@dataclass
class Plan:
    matched: List[Planned] = dfield(default_factory=list)
    unmatched: List[Row] = dfield(default_factory=list)
    ambiguous: List[Row] = dfield(default_factory=list)

    @property
    def to_do(self) -> List[Planned]:
        return [p for p in self.matched if p.changes]

    @property
    def already_so(self) -> List[Planned]:
        return [p for p in self.matched if p.record is not None
                and not p.changes]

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


def index(assets: Sequence[Dict]) -> Tuple[Dict[str, Dict], Dict[str, int]]:
    """
    Search rows by normalised serial, and which serials appear more than
    once across the chosen sites. A serial on two sites cannot be edited by
    serial alone; the plan says so rather than picking one.
    """
    by: Dict[str, Dict] = {}
    seen: Dict[str, int] = {}
    for row in assets:
        key = normalise(row.get('serialNumber'))
        if not key:
            continue
        seen[key] = seen.get(key, 0) + 1
        by.setdefault(key, row)
    return by, {k: n for k, n in seen.items() if n > 1}


def match(rows: Sequence[Row], assets: Sequence[Dict]) -> Plan:
    """The sheet's rows against the assets read, by serial."""
    by, twice = index(assets)
    plan = Plan()
    for row in rows:
        key = normalise(row.serial)
        if key in twice:
            plan.ambiguous.append(row)
            continue
        found = by.get(key)
        if found is None:
            plan.unmatched.append(row)
            continue
        rig = found.get('rig') if isinstance(found.get('rig'), dict) else {}
        plan.matched.append(Planned(
            serial=str(found.get('serialNumber') or row.serial),
            asset_id=str(found.get('id') or ''),
            site=str(rig.get('name') or ''),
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
                         f'{fields.shown(f, was)} → {fields.shown(f, now)}')
    for name in fields.CARRIED:
        if (before.get(name) or None) != (after.get(name) or None):
            wrong.append(f'{name} moved without being asked')
    return wrong


def sentence(plan: Plan, site_names: Sequence[str]) -> str:
    """
    What is about to be done, in one sentence, before it is.

    Assets and changes both, because "37 assets" and "52 changes" are
    different facts and a person about to type a number should know which
    one they are typing.
    """
    assets = len(plan.to_do)
    changes = plan.change_count
    names = [f.label for f in plan.fields_touched]
    which = (', '.join(names[:-1]) + ' and ' + names[-1]
             if len(names) > 1 else (names[0] if names else 'nothing'))
    where = ' and '.join(site_names) if site_names else 'no site'
    said = (f'{changes:,} change{"" if changes == 1 else "s"} on '
            f'{assets:,} asset{"" if assets == 1 else "s"}, to {which}, '
            f'on {where}.')
    extras = []
    if plan.already_so:
        n = len(plan.already_so)
        extras.append(f'{n:,} row{"" if n == 1 else "s"} already say what '
                      'Merit holds and change nothing')
    if plan.unmatched:
        n = len(plan.unmatched)
        extras.append(f'{n:,} serial{"" if n == 1 else "s"} on the sheet '
                      f'{"is" if n == 1 else "are"} not on these sites')
    if plan.ambiguous:
        n = len(plan.ambiguous)
        extras.append(f'{n:,} serial{"" if n == 1 else "s"} '
                      f'{"is" if n == 1 else "are"} on more than one site and '
                      'cannot be edited by serial')
    if extras:
        said += ' ' + '; '.join(extras) + '.'
    return said
