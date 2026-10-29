"""
A workbook of bolts and inserts, out and back in.

Out: one row per asset with what the search already knows filled in --
serial, site, kind, riser model, RFID, tag two -- and every other editable
field as an empty column, so somebody edits in place rather than typing
headings. A second row under the headings says what each column takes.

In: the serial column is found by its heading, every other heading is
matched to a field or listed as ignored, and a cell is a change only if it
holds something. Blank leaves the field alone; a lone "-" clears it. That
rule is the whole reason a sheet with one column filled in changes one
thing per row and nothing else.
"""

import io
from dataclasses import dataclass, field as dfield
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core import cells
from domain.bolts import BoltInsert
from features.bolts import fields

HEADER_FILL = PatternFill('solid', fgColor='1F3A5F')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
HELP_FONT = Font(color='5F6B7A', italic=True, size=9)
HELP_FILL = PatternFill('solid', fgColor='F6F7F9')

#: Columns before the fields: the key, and one the reader ignores.
LEAD = (('Serial', 22), ('Site', 30))


@dataclass
class Row:
    line: int
    serial: str
    values: Dict[str, Any] = dfield(default_factory=dict)


@dataclass
class Read:
    ok: bool
    trouble: str = ''
    # `columns`, not `fields`: an attribute called fields would shadow the
    # fields module in this class body, the value being bound before the
    # annotation is read.
    columns: List[fields.Field] = dfield(default_factory=list)
    ignored: List[str] = dfield(default_factory=list)
    rows: List[Row] = dfield(default_factory=list)
    problems: List[str] = dfield(default_factory=list)
    blank_serials: int = 0

    @property
    def filled(self) -> List['fields.Field']:
        """
        The columns that actually carry something, in the order they appear.

        `columns` is every column this page recognised, which for the sheet
        it hands out is all nineteen of them. What somebody wants told back
        is the one they filled in.
        """
        used = {key for row in self.rows for key in row.values}
        return [f for f in self.columns if f.key in used]


def write(assets: List[Dict], site_names: Dict[str, str]) -> bytes:
    """
    The assets as a sheet to edit, with what is known filled in.

    Search rows, not full records: reading twelve hundred full records to
    edit forty is six minutes for nothing. What the search row carries is
    filled in; the rest is empty, and empty means leave alone.
    """
    book = Workbook()
    page = book.active
    page.title = 'Assets'
    heads = [name for name, _w in LEAD] + [f.label for f in fields.FIELDS]
    widths = [w for _n, w in LEAD] + [max(12, len(f.label) + 4)
                                     for f in fields.FIELDS]
    page.append(heads)
    page.append(['Must match Merit. Never changed by the sheet.',
                 'Ignored on the way back in.']
                + [f.help for f in fields.FIELDS])
    for at, width in enumerate(widths, start=1):
        page.column_dimensions[get_column_letter(at)].width = width
        page.cell(row=1, column=at).fill = HEADER_FILL
        page.cell(row=1, column=at).font = HEADER_FONT
        page.cell(row=2, column=at).fill = HELP_FILL
        page.cell(row=2, column=at).font = HELP_FONT
        page.cell(row=2, column=at).alignment = Alignment(wrap_text=True,
                                                          vertical='top')
    page.row_dimensions[2].height = 42
    page.freeze_panes = 'B3'

    for one in assets:
        rig = one.get('rig') if isinstance(one.get('rig'), dict) else {}
        asset = BoltInsert.from_merit(one)
        line: List[Any] = [
            asset.serial_number if asset else '',
            site_names.get(str(rig.get('id') or ''), str(rig.get('name') or '')),
        ]
        for f in fields.FIELDS:
            value = _from_search_row(one, f)
            line.append(fields.shown(f, value) if value not in (None, '')
                        else None)
        cells.append(page, line)
    # Serials and markings as text, so Excel does not read "1E5" as a number.
    for column in (1, 3, 4, 5):
        for cell in page.iter_cols(min_col=column, max_col=column, min_row=3):
            for c in cell:
                c.number_format = '@'

    how = book.create_sheet('How to')
    how.column_dimensions['A'].width = 96
    for words in (
            'Edit the Assets sheet and bring it back to the Bolts & Inserts '
            'page.',
            'The Serial column says which asset a row is about. It must match '
            'a serial on the chosen sites, spaces and case aside.',
            'A blank cell leaves that field as it is. Only cells with '
            'something in them are changes.',
            'A cell holding just  -  clears the field.',
            'Columns the page does not know are ignored and named. Delete '
            'columns you are not changing if you like; leave the Serial one.',
            'Nothing is changed by opening the sheet on the page. It shows '
            'every change first, one line each, and asks for the number of '
            'assets to be typed before it writes anything.'):
        cells.append(how, [words])
    for row in how.iter_rows(min_row=1, max_row=how.max_row):
        row[0].alignment = Alignment(wrap_text=True, vertical='top')

    blob = io.BytesIO()
    book.save(blob)
    return blob.getvalue()


def _from_search_row(row: Dict, f: fields.Field):
    """What a search row knows of a field: a few, spelled its own way."""
    if f.key == 'assettype':
        return row.get('assetType')
    if f.key == 'tagtwo':
        return row.get('tagtwo', row.get('tagTwo'))
    if f.key == 'status':
        status = row.get('status')
        return status.get('id') if isinstance(status, dict) else status
    return row.get(f.read)


def read(blob: bytes) -> Read:
    """
    The sheet as rows of changes, or why it could not be one.

    The Assets sheet is used if the book has one, else the first. Headings
    are matched loosely: a person's column called "marking" is the marking
    field. Problems are collected and named by line and column rather than
    stopping at the first, because a sheet is fixed all at once.
    """
    try:
        book = load_workbook(io.BytesIO(blob), data_only=True, read_only=True)
    except Exception as exc:                                  # noqa: BLE001
        return Read(False, f'That is not a workbook this can open: {exc}')
    page = book['Assets'] if 'Assets' in book.sheetnames else book.worksheets[0]
    lines = list(page.iter_rows(values_only=True))
    if not lines:
        return Read(False, 'The sheet is empty.')
    heads = [str(h).strip() if h is not None else '' for h in lines[0]]

    serial_at: Optional[int] = None
    columns: List[Tuple[int, fields.Field]] = []
    ignored: List[str] = []
    seen_keys = set()
    for at, head in enumerate(heads):
        if not head:
            continue
        if serial_at is None and fields.is_serial(head):
            serial_at = at
            continue
        f = fields.find(head)
        if f is None or f.key in seen_keys:
            ignored.append(head)
            continue
        seen_keys.add(f.key)
        columns.append((at, f))
    if serial_at is None:
        return Read(False, 'No Serial column. The first row has to name one, '
                           'and every row has to say which asset it is about.',
                    ignored=ignored)
    if not columns:
        return Read(False, 'No column this page knows, so nothing to change. '
                           'Columns: ' + ', '.join(h for h in heads if h),
                    ignored=ignored)

    out = Read(True, columns=[f for _a, f in columns], ignored=ignored)
    seen_serials = set()
    for number, line in enumerate(lines[1:], start=2):
        if number == 2 and _looks_like_help(line, serial_at):
            continue
        held = list(line) + [None] * (len(heads) - len(line))
        serial = str(held[serial_at] or '').strip() \
            if held[serial_at] is not None else ''
        if not serial:
            if any(c not in (None, '') for c in held):
                out.blank_serials += 1
            continue
        key = normalise(serial)
        if key in seen_serials:
            out.problems.append(f'line {number}: {serial} is on the sheet '
                                'twice; the first row is used')
            continue
        seen_serials.add(key)
        row = Row(line=number, serial=serial)
        for at, f in columns:
            raw = held[at] if at < len(held) else None
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                continue
            ok, value, why = fields.parse(f, raw)
            if not ok:
                out.problems.append(f'line {number}, {f.label}: {why}')
                continue
            row.values[f.key] = value
        if row.values:
            out.rows.append(row)
    if not out.rows and not out.problems:
        out.ok = False
        out.trouble = ('Every row is blank apart from its serial, so there '
                       'is nothing to change.')
    return out


def _looks_like_help(line, serial_at: int) -> bool:
    """The help row this module writes under the headings, coming back."""
    try:
        cell = line[serial_at]
    except IndexError:
        return False
    return isinstance(cell, str) and cell.startswith('Must match Merit')


def normalise(serial) -> str:
    """
    Spaces and case aside: "pe42-015" is "PE 42-015".

    The one rule for a bolt or insert serial, used to key both the sheet's
    rows and Merit's assets (features/bolts/changes.py), so the two halves
    of a match cannot spell a serial differently.

    The dashes stay, which is not domain.serials.strip_dashes. That is a
    riser serial's rule: Merit punctuates a riser serial and a certificate
    number does not, so the dash is known to be decoration there. Nothing
    says the same of a bolt serial, which reaches this sheet from Merit
    with its dash and comes back with it, so matching keeps what was
    written rather than deciding two serials are one.
    """
    return ''.join(ch for ch in str(serial or '').upper() if not ch.isspace())
