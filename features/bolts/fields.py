"""
The fields of a bolt or insert, in the three spellings Merit uses for them.

A search row spells them camelCase with `tagtwo` lowercase; getBoltInsert
spells them camelCase with `tagTwo`; saveBoltInsert spells them all
lowercase. One record, three dialects, and a sheet column has to find its
way from a heading a person typed to the key a save takes. That mapping is
here, once, so the sheet, the preview and the write cannot disagree about
which field a column is.

`seen` says whether a key has been seen in a saveBoltInsert capture or is
the lowercase of the read key by the pattern the captured ones follow. The
read-back check after every save is what catches a derived key Merit did
not take.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Optional, Tuple

from domain import catalog

#: A cell holding exactly this clears the field. A blank cell leaves it
#: alone, because a sheet with one column filled in should change one thing.
CLEAR = '-'


@dataclass(frozen=True)
class Field:
    key: str      # as saveBoltInsert takes it
    read: str     # as getBoltInsert gives it
    label: str    # the column heading
    kind: str     # text | number | date | code | asset
    help: str     # the second row of the sheet
    seen: bool    # the save key has been seen in a capture


KEY = Field('serialnumber', 'serialNumber', 'Serial', 'text',
            'The bolt or insert, by its serial. The sheet must have it; '
            'the sheet never changes it.', True)

FIELDS = (
    Field('assettype', 'assetType', 'Kind', 'asset',
          'Bolt or Insert (or 0 or 1).', True),
    Field('markinginformation', 'markingInformation', 'Marking', 'text',
          'What is stamped on it.', True),
    Field('rfid', 'rfid', 'RFID', 'text', 'The tag, as read.', True),
    Field('boltinsertmaterial', 'boltInsertMaterial', 'Material', 'text',
          'e.g. 4340.', True),
    Field('risermanufacturer', 'riserManufacturer', 'Riser manufacturer',
          'text', 'e.g. GE-Vetco Gray.', True),
    Field('risermodel', 'riserModel', 'Riser model', 'text', 'e.g. HMF-H.',
          True),
    Field('boltinsertmanufacturedate', 'boltInsertManufactureDate',
          'Manufactured', 'date', 'A date, YYYY-MM-DD.', True),
    Field('partnumber', 'partNumber', 'Part number', 'text',
          'e.g. H460-13-303.', False),
    Field('heatnumber', 'heatNumber', 'Heat number', 'text', '', False),
    Field('coating', 'coating', 'Coating', 'code',
          "Merit's code for the coating, a whole number.", False),
    Field('colorid', 'colorID', 'Colour', 'code',
          "Merit's code for the colour, a whole number.", False),
    Field('minimumhardnessrequired', 'minimumHardnessRequired',
          'Min hardness', 'text', 'As Merit holds it, e.g. 30.', False),
    Field('maximumhardnessrequired', 'maximumHardnessRequired',
          'Max hardness', 'text', 'As Merit holds it, e.g. 334.', False),
    Field('unitsofmeasurement', 'unitsOfMeasurement', 'Hardness units',
          'text', 'e.g. Rockwell C.', False),
    Field('nominaldiameter', 'nominalDiameter', 'Nominal diameter', 'number',
          'A number, e.g. 3.731.', False),
    Field('nominallength', 'nominalLength', 'Nominal length', 'number',
          'A number, e.g. 8.55.', False),
    Field('riserflangeposition', 'riserFlangePosition', 'Flange position',
          'text', 'e.g. 1.', False),
    Field('tagtwo', 'tagTwo', 'Tag two', 'text', 'e.g. RHI-53601-1.', False),
    Field('status', 'status', 'Status', 'code',
          "Merit's status code, a whole number.", False),
)

#: The links a record carries that a sheet does not edit and a save must
#: carry back, spelled as the record spells them.
CARRIED = ('riser', 'rig', 'account')

#: Other ways a person heads the serial column.
SERIAL_WORDS = {'serial', 'serialnumber', 'serialno', 'sn', 'boltserial',
                'insertserial'}


def by_key() -> Dict[str, Field]:
    return {f.key: f for f in FIELDS}


def _plain(text) -> str:
    return re.sub(r'[^a-z0-9]', '', str(text or '').lower())


def is_serial(heading) -> bool:
    return _plain(heading) in SERIAL_WORDS


def find(heading) -> Optional[Field]:
    """The field a column heading means, spelled any of the three ways."""
    want = _plain(heading)
    if not want:
        return None
    for f in FIELDS:
        if want in (f.key, _plain(f.read), _plain(f.label)):
            return f
    aliases = {'marking': 'markinginformation', 'tag2': 'tagtwo',
               'tag': 'tagtwo', 'colour': 'colorid', 'color': 'colorid',
               'diameter': 'nominaldiameter', 'length': 'nominallength',
               'manufacturedate': 'boltinsertmanufacturedate',
               'manufactured': 'boltinsertmanufacturedate',
               'model': 'risermodel', 'manufacturer': 'risermanufacturer',
               'material': 'boltinsertmaterial', 'part': 'partnumber',
               'heat': 'heatnumber', 'minhardness': 'minimumhardnessrequired',
               'maxhardness': 'maximumhardnessrequired',
               'hardnessunits': 'unitsofmeasurement', 'units': 'unitsofmeasurement',
               'flange': 'riserflangeposition', 'type': 'assettype',
               'kind': 'assettype'}
    key = aliases.get(want)
    return by_key().get(key) if key else None


def current(record: Dict, field: Field):
    """
    What the record holds for a field.

    Either spelling. getBoltInsert answers camelCase and the inspection's
    own copy of the same asset answers all-lowercase, and a reader that
    knew one would read the other as blank -- which on the way in means
    sending a blank, and on the way back means a wipe reading as no change
    at all. `finder.read` looks for both for the same reason.
    """
    if field.key == 'status' and isinstance(record.get('status'), dict):
        return record['status'].get('id')
    if field.read in record:
        return record[field.read]
    return record.get(field.key)


def parse(field: Field, raw) -> Tuple[bool, Any, str]:
    """
    A sheet cell as a value for the field: (ok, value, why not).

    Blank is not a value and never reaches here; the sheet reader skips it.
    CLEAR is None. The rest is checked against the field's kind, because a
    diameter of "abc" should stop before it reaches a save.
    """
    if isinstance(raw, str) and raw.strip() == CLEAR:
        return True, None, ''
    if field.kind == 'text':
        return True, str(raw).strip(), ''
    if field.kind == 'number':
        try:
            n = float(str(raw).strip())
        except ValueError:
            return False, None, f'{raw!r} is not a number'
        return True, (int(n) if n.is_integer() else n), ''
    if field.kind == 'code':
        try:
            return True, int(float(str(raw).strip())), ''
        except ValueError:
            return False, None, f'{raw!r} is not a whole number'
    if field.kind == 'asset':
        text = str(raw).strip()
        named = {n.lower(): c for c, n in
                 catalog.catalogs().get('AssetTypes', {}).items()}
        if text.lower() in named:
            return True, named[text.lower()], ''
        try:
            code = int(float(text))
        except ValueError:
            return False, None, f'{raw!r} is not Bolt, Insert, 0 or 1'
        if code not in catalog.catalogs().get('AssetTypes', {}):
            return False, None, f'{raw!r} is not a kind Merit has'
        return True, code, ''
    if field.kind == 'date':
        if isinstance(raw, datetime):
            return True, int(raw.replace(hour=0, minute=0, second=0,
                                         microsecond=0).timestamp()), ''
        if isinstance(raw, date):
            return True, int(datetime(raw.year, raw.month,
                                      raw.day).timestamp()), ''
        text = str(raw).strip()
        try:
            return True, int(datetime.strptime(text[:10],
                                               '%Y-%m-%d').timestamp()), ''
        except ValueError:
            return False, None, f'{raw!r} is not a date like 2026-09-10'
    return False, None, f'no way to read a {field.kind}'


def same(a, b) -> bool:
    """Whether two values are the same thing, across the ways Merit spells
    nothing and numbers."""
    if a in (None, '') and b in (None, ''):
        return True
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        pass
    return str(a).strip() == str(b).strip()


def shown(field: Field, value) -> str:
    """A value as a person reads it."""
    if value in (None, ''):
        return 'empty'
    if field.kind == 'asset':
        return catalog.name_of('AssetTypes', value) or f'kind {value}'
    if field.kind == 'date':
        try:
            return datetime.fromtimestamp(int(value)).strftime('%Y-%m-%d')
        except (TypeError, ValueError, OSError, OverflowError):
            return str(value)
    return str(value)


def to_save(record: Dict, changes: Dict[str, Any]) -> Dict:
    """
    The whole record as a save, with these changes on it.

    The whole record, not the changes, because it is not known whether Merit
    treats a save as a patch or as a replacement, and a replacement built
    from the changes alone would erase everything else. Read fresh, changed
    here, sent whole: the same shape as saveInspection. What comes back is
    read again and compared, which is where a key Merit did not take, or a
    field it erased, is found.
    """
    out: Dict[str, Any] = {'action': 'update', 'id': record.get('id')}
    out[KEY.key] = current(record, KEY)
    for f in FIELDS:
        out[f.key] = changes[f.key] if f.key in changes else current(record, f)
    for name in CARRIED:
        if name in record:
            out[name] = record[name]
    return out
