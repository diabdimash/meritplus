"""
Which bolt and insert inspections a search found, and which are the group.

Pure: a search row in, a record out, no Merit. The search answers with rows
shaped for a list -- the asset under `boltInsert`, the date as a Unix stamp,
people by name -- and everything the page says about a row is read here
once, so the table, the counts and the sentence somebody types the number
back against cannot disagree about what a row is.

The group is what will be deleted. It is the found rows, less what a date
range leaves out, less what the narrowing leaves out, less what somebody
left out by hand. Every one of those is a function here, so the number on
the button and the sentence in the dialog are worked out the same way.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Sequence, Set

from domain import catalog

#: Merit's asset-type codes, from its AssetTypes catalog: 0 is Bolt, 1 is
#: Insert. Repeated here so this module reads on its own, and pinned by a
#: test against the catalog so the two cannot drift.
BOLT, INSERT = 0, 1

#: Statuses in the order a person reads them. Merit's names are shouted;
#: the page says them quietly.
STATUSES = ('DRAFT', 'PENDING', 'CONFIRMED', 'REJECTED')

#: The facets a group can be narrowed by, in the order the form shows them.
FACETS = ('status', 'kind', 'type', 'person')


def asset_name(code: Optional[int]) -> str:
    """The kind as Merit names it, with the code where Merit has no name."""
    if code is None:
        return 'unknown kind'
    return catalog.name_of('AssetTypes', code) or f'kind {code}'


@dataclass(frozen=True)
class Found:
    """One inspection, as the list needs to say it."""

    id: str
    serial: str
    rfid: str
    site: str
    site_id: str
    asset_type: Optional[int]
    kind: str
    status: str
    when: Optional[datetime]
    created_by: str
    confirmed_by: str

    @property
    def asset(self) -> str:
        """The kind of thing inspected, as Merit names it."""
        return asset_name(self.asset_type)

    @property
    def status_said(self) -> str:
        """CONFIRMED, as a person would write it."""
        return self.status.title() if self.status else 'unknown'

    def facet(self, name: str) -> str:
        """This row's value on a facet, as the facet's option key."""
        return {'status': self.status or '',
                'kind': str(self.asset_type) if self.asset_type is not None
                else '',
                'type': self.kind or '',
                'person': self.created_by or ''}[name]


def read(row: Dict) -> Optional[Found]:
    """
    One search row as a record, or None where it is not one.

    Both spellings of the asset's fields are looked for. The search row says
    `assetType` and `serialNumber`; the full record from getBoltsAndInserts-
    Inspection says `assettype` and `serialnumber` for the same things, and
    a reader that knew one spelling would read the other as blank.
    """
    if not isinstance(row, dict):
        return None
    ident = str(row.get('id') or '').strip()
    if not ident:
        return None
    asset = row.get('boltInsert')
    asset = asset if isinstance(asset, dict) else {}
    site = asset.get('site')
    site = site if isinstance(site, dict) else {}
    return Found(
        id=ident,
        serial=str(asset.get('serialNumber') or asset.get('serialnumber')
                   or '').strip(),
        rfid=str(asset.get('rfid') or '').strip(),
        site=str(site.get('name') or '').strip(),
        site_id=str(site.get('id') or '').strip(),
        asset_type=_code(asset, 'assetType', 'assettype'),
        kind=_named(row.get('type')),
        status=_named(row.get('status')).upper(),
        when=_when(row.get('dateCreated')),
        created_by=str(row.get('createdBy') or '').strip(),
        confirmed_by=str(row.get('confirmedBy') or '').strip(),
    )


def read_all(rows: Iterable[Dict]) -> List[Found]:
    out = []
    for row in rows or []:
        one = read(row)
        if one is not None:
            out.append(one)
    return out


# -------------------------------------------------------------- the group

def within(found: Iterable[Found], since: Optional[datetime],
           until: Optional[datetime]) -> List[Found]:
    """
    The ones inspected in the range, both ends inclusive.

    An undated one is left out. A range is a decision about dates, and a
    record without one cannot be inside it; `undated` says how many there
    were, so they are not deleted by accident and not forgotten either.
    """
    out = []
    for one in found:
        if one.when is None:
            continue
        if since is not None and one.when < since:
            continue
        if until is not None and one.when > until:
            continue
        out.append(one)
    return out


def undated(found: Iterable[Found]) -> List[Found]:
    return [one for one in found if one.when is None]


def of_kind(found: Iterable[Found],
            asset_type: Optional[int]) -> List[Found]:
    """
    The ones of this kind, or all of them for None.

    Checked here as well as asked of Merit. Merit has been seen to ignore a
    filter on some deployments, and this list feeds a deletion: a row of
    the other kind that slipped through the search must not slip through
    to the request.
    """
    if asset_type is None:
        return list(found)
    return [one for one in found if one.asset_type == asset_type]


def narrow(found: Iterable[Found], off: Dict[str, Set[str]],
           serial_prefixes: Sequence[str] = ()) -> List[Found]:
    """
    The rows the narrowing keeps.

    `off` names, per facet, the option keys somebody switched off: a facet
    with nothing off keeps everything. Serial prefixes are compared without
    regard to case or the spaces people put in serials, so "PE42" finds
    "PE 42-015".
    """
    wants = [_plain(p) for p in serial_prefixes if _plain(p)]
    out = []
    for one in found:
        if any(one.facet(name) in gone for name, gone in off.items() if gone):
            continue
        if wants and not any(_plain(one.serial).startswith(w) for w in wants):
            continue
        out.append(one)
    return out


def prefixes(text: str) -> List[str]:
    """What was typed in the serial box: several, comma-separated."""
    return [p.strip() for p in str(text or '').split(',') if p.strip()]


def facets(found: Iterable[Found]) -> Dict[str, List[Dict]]:
    """
    Every facet's options with a count of the rows that carry each.

    Statuses and kinds are the known lists, so an option with no rows still
    shows as nought; types and people are what the rows say, because the
    page cannot know a person before it has met them.
    """
    rows = list(found)
    out: Dict[str, List[Dict]] = {}

    counts = _counts(rows, 'status')
    out['status'] = [{'key': s, 'label': s.title(), 'count': counts.get(s, 0)}
                     for s in STATUSES]
    for s in counts:
        if s not in STATUSES:
            out['status'].append({'key': s, 'label': s.title(),
                                  'count': counts[s]})

    counts = _counts(rows, 'kind')
    out['kind'] = [{'key': str(k), 'label': asset_name(k),
                    'count': counts.get(str(k), 0)} for k in (BOLT, INSERT)]

    counts = _counts(rows, 'type')
    out['type'] = [{'key': k, 'label': k or 'untyped', 'count': n}
                   for k, n in sorted(counts.items(), key=lambda kv: kv[0])]

    counts = _counts(rows, 'person')
    out['person'] = [{'key': k, 'label': k or 'nobody named', 'count': n}
                     for k, n in sorted(counts.items(),
                                        key=lambda kv: (-kv[1], kv[0]))]
    return out


def by(found: Iterable[Found], what: str) -> Dict[str, int]:
    """Counts by site, asset, kind or status: most first, then by name."""
    counts: Dict[str, int] = {}
    for one in found:
        key = str(getattr(one, what) or '?')
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def short_site(name: str) -> str:
    """Diamond BlackRhino - Offshore, as BlackRhino Off: the row is narrow."""
    parts = [p.strip() for p in str(name or '').split(' - ')]
    rig = parts[0].split(' ')[-1] if parts and parts[0] else ''
    if len(parts) > 1 and parts[1]:
        return f'{rig} {"Off" if parts[1].lower().startswith("off") else "On"}'
    return rig or str(name or '')


# --------------------------------------------------------------- the words

def describe(group: Sequence[Found], site_names: Sequence[str],
             since: Optional[datetime], until: Optional[datetime],
             off: Optional[Dict[str, Set[str]]] = None,
             serial_prefixes: Sequence[str] = (),
             options: Optional[Dict[str, List[Dict]]] = None) -> str:
    """
    What the group is, in one sentence, before anything is done to it.

    The sentence somebody reads and then types the number back against. It
    restates every choice the group was made with, because the number alone
    says nothing about whether the right site was chosen, and a narrowing
    somebody forgot they made is exactly the kind of thing that deletes the
    wrong hundred.
    """
    off = off or {}
    options = options or {}
    n = len(group)
    kinds_off = off.get('kind') or set()
    if str(BOLT) in kinds_off and str(INSERT) not in kinds_off:
        which = 'insert inspection'
    elif str(INSERT) in kinds_off and str(BOLT) not in kinds_off:
        which = 'bolt inspection'
    else:
        which = 'bolt and insert inspection'
    bits = [f'{n:,} {which}{"" if n == 1 else "s"}']
    names = list(site_names)
    bits.append('on ' + (' and '.join(names) if names else 'no site'))
    for name, word in (('status', 'with status'), ('type', 'of type'),
                       ('person', 'created by')):
        gone = off.get(name) or set()
        if not gone:
            continue
        kept = [o['label'] for o in options.get(name, [])
                if o['key'] not in gone]
        if kept:
            bits.append(f'{word} ' + ' or '.join(kept))
    wants = [p for p in serial_prefixes if p]
    if wants:
        bits.append('with serial beginning ' + ' or '.join(wants))
    if since and until:
        bits.append(f'inspected between {since:%d %b %Y} and {until:%d %b %Y}')
    elif since:
        bits.append(f'inspected from {since:%d %b %Y}')
    elif until:
        bits.append(f'inspected up to {until:%d %b %Y}')
    return ', '.join(bits) + '.'


def sentence(found: List[Found], site_names: List[str],
             since: Optional[datetime], until: Optional[datetime],
             asset_type: Optional[int]) -> str:
    """The old shape of `describe`, kept for what still calls it."""
    off = {'kind': {str(INSERT)}} if asset_type == BOLT else \
        {'kind': {str(BOLT)}} if asset_type == INSERT else {}
    return describe(found, site_names, since, until, off)


# ---------------------------------------------------------------- helpers

def _counts(rows: List[Found], name: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for one in rows:
        key = one.facet(name)
        out[key] = out.get(key, 0) + 1
    return out


def _plain(text: str) -> str:
    return ''.join(ch for ch in str(text or '').upper() if not ch.isspace())


def _code(asset: Dict, *keys: str) -> Optional[int]:
    for key in keys:
        raw = asset.get(key)
        if raw is None or raw == '':
            continue
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None
    return None


def _named(value) -> str:
    if isinstance(value, dict):
        return str(value.get('name') or '').strip()
    return str(value or '').strip()


def _when(raw) -> Optional[datetime]:
    """A Unix stamp, or an ISO date, as a moment; else nothing."""
    if raw in (None, ''):
        return None
    try:
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw)
        text = str(raw).strip()
        if text.isdigit():
            return datetime.fromtimestamp(int(text))
        return datetime.fromisoformat(text[:19])
    except (ValueError, OSError, OverflowError):
        return None
