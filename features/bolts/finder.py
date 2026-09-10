"""
Which bolt and insert inspections a search found, and which fall in a range.

Pure: a search row in, a record out, no Merit. The search answers with rows
shaped for a list -- the asset under `boltInsert`, the date as a Unix stamp,
people by name -- and everything the page says about a row is read here once,
so the table, the counts and the sentence somebody confirms against cannot
disagree about what a row is.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional

#: Merit's asset-type codes. Only 0 has been seen, on a capture whose serials
#: read like bolts (PE 42-015); 1 is taken to be the other kind. The code is
#: shown beside the name on screen, so a wrong word cannot hide a wrong choice
#: from the person about to delete by it.
BOLT, INSERT = 0, 1
ASSET_NAMES = {BOLT: 'Bolt', INSERT: 'Insert'}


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
        """The kind of thing inspected, as a word, with the code where the
        word is not certain."""
        if self.asset_type is None:
            return 'unknown kind'
        name = ASSET_NAMES.get(self.asset_type)
        return name if name else f'kind {self.asset_type}'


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
        status=_named(row.get('status')),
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


def by(found: Iterable[Found], what: str) -> Dict[str, int]:
    """Counts by site, asset, kind or status: most first, then by name."""
    counts: Dict[str, int] = {}
    for one in found:
        key = str(getattr(one, what) or '?')
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def sentence(found: List[Found], site_names: List[str],
             since: Optional[datetime], until: Optional[datetime],
             asset_type: Optional[int]) -> str:
    """
    What is about to be deleted, in one sentence, before it is.

    The sentence somebody reads and then types the number back against. It
    restates every choice the search was made with, because the number alone
    says nothing about whether the right site was chosen.
    """
    how_many = len(found)
    if asset_type is None:
        which = 'bolt and insert inspections'
    else:
        which = (ASSET_NAMES.get(asset_type, f'kind {asset_type}').lower()
                 + ' inspections')
    where = ', '.join(site_names) if site_names else 'no site'
    if since and until:
        span = f' inspected between {since:%d %b %Y} and {until:%d %b %Y}'
    elif since:
        span = f' inspected from {since:%d %b %Y}'
    elif until:
        span = f' inspected up to {until:%d %b %Y}'
    else:
        span = ', whenever inspected'
    return f'{how_many} {which} on {where}{span}.'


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
