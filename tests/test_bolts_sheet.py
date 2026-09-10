"""
The field catalog and the sheet, out and back in.

A record in three spellings, and a sheet that has to find its way from a
heading a person typed to the key a save takes. The rules a person relies
on -- blank leaves alone, a lone dash clears, unknown columns are ignored
and named -- are what these hold.
"""

import io
import json
import pathlib
from datetime import datetime

from openpyxl import Workbook, load_workbook

from features.bolts import fields, sheet

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
ASSETS = json.loads((FIXTURES / 'search_bolts_inserts.json').read_text())
RECORD = json.loads((FIXTURES / 'get_bolt_insert.json').read_text())['boltInsert']
SAVE = json.loads((FIXTURES / 'save_bolt_insert_request.json').read_text())


def workbook(heads, *rows):
    book = Workbook()
    page = book.active
    page.title = 'Assets'
    page.append(heads)
    for row in rows:
        page.append(list(row))
    blob = io.BytesIO()
    book.save(blob)
    return blob.getvalue()


# -- the catalog -------------------------------------------------------------

def test_every_key_the_save_capture_sent_is_a_field_marked_seen():
    """The capture is the only ground truth for the save's spelling."""
    keys = {f.key for f in fields.FIELDS if f.seen} | {fields.KEY.key}
    for key in SAVE:
        if key in ('action', 'id'):
            continue
        assert key in keys, key


def test_every_field_reads_from_the_full_record():
    """The read spelling, against the getBoltInsert capture."""
    for f in fields.FIELDS:
        assert f.read in RECORD, f.read


def test_a_heading_finds_its_field_however_it_is_spelled():
    assert fields.find('Marking').key == 'markinginformation'
    assert fields.find('markingInformation').key == 'markinginformation'
    assert fields.find('marking information').key == 'markinginformation'
    assert fields.find('RFID').key == 'rfid'
    assert fields.find('Riser Model').key == 'risermodel'
    assert fields.find('Kind').key == 'assettype'
    assert fields.find('Tag 2').key == 'tagtwo'
    assert fields.find('Nonsense') is None
    assert fields.is_serial('Serial') and fields.is_serial('serial number')
    assert fields.is_serial('S/N') is True
    assert fields.is_serial('Name') is False


def test_cells_are_read_by_the_kind_of_field():
    ok, value, _ = fields.parse(fields.find('Marking'), '  PE 42-015 ')
    assert (ok, value) == (True, 'PE 42-015')
    ok, value, _ = fields.parse(fields.find('Nominal diameter'), '3.731')
    assert (ok, value) == (True, 3.731)
    ok, value, _ = fields.parse(fields.find('Nominal length'), 8)
    assert (ok, value) == (True, 8)
    ok, _v, why = fields.parse(fields.find('Nominal diameter'), 'thick')
    assert not ok and 'not a number' in why
    ok, value, _ = fields.parse(fields.find('Kind'), 'Insert')
    assert (ok, value) == (True, fields.parse(fields.find('Kind'), '1')[1] == 1 and 1)
    ok, _v, why = fields.parse(fields.find('Kind'), 'Screw')
    assert not ok and 'Bolt, Insert' in why
    ok, value, _ = fields.parse(fields.find('Manufactured'), '2024-06-03')
    assert ok and value == int(datetime(2024, 6, 3).timestamp())
    ok, value, _ = fields.parse(fields.find('Manufactured'),
                                datetime(2024, 6, 3, 14, 5))
    assert ok and value == int(datetime(2024, 6, 3).timestamp())


def test_a_lone_dash_clears_and_is_shown_as_empty():
    ok, value, _ = fields.parse(fields.find('RFID'), ' - ')
    assert (ok, value) == (True, None)
    assert fields.shown(fields.find('RFID'), None) == 'empty'
    assert fields.shown(fields.find('Kind'), 0) == 'Bolt'


def test_same_looks_through_merits_spellings_of_nothing_and_numbers():
    assert fields.same(None, '') and fields.same('', None)
    assert fields.same('334', 334) and fields.same(3.731, '3.731')
    assert fields.same(' HMF-H ', 'HMF-H')
    assert not fields.same(None, 'x') and not fields.same(1, 2)


def test_a_save_is_the_whole_record_with_the_changes_on_it():
    """
    Whole, because it is not known whether Merit patches or replaces, and a
    replacement built from the changes alone would erase everything else.
    """
    out = fields.to_save(RECORD, {'markinginformation': 'NE 42-13',
                                  'rfid': 'E2001234'})
    assert out['action'] == 'update' and out['id'] == RECORD['id']
    assert out['markinginformation'] == 'NE 42-13'
    assert out['rfid'] == 'E2001234'
    assert out['partnumber'] == 'H460-13-303', 'carried, untouched'
    assert out['boltinsertmaterial'] == '4340'
    assert out['maximumhardnessrequired'] == '334'
    assert out['serialnumber'] == 'NE 42-12'
    assert out['riser'] == RECORD['riser'] and out['rig'] == RECORD['rig']
    for key in SAVE:
        assert key in out, f'the capture sent {key}; the save must too'


# -- the sheet out -------------------------------------------------------------

def test_the_sheet_out_has_the_columns_a_help_row_and_what_is_known():
    blob = sheet.write(ASSETS['boltsAndInserts'],
                       {'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62': 'BlackRhino'})
    book = load_workbook(io.BytesIO(blob))
    page = book['Assets']
    heads = [c.value for c in page[1]]
    assert heads[:2] == ['Serial', 'Site']
    assert 'Marking' in heads and 'RFID' in heads and 'Kind' in heads
    assert page['A2'].value.startswith('Must match Merit')
    assert page['A3'].value == 'NE 42-12'
    assert page['B3'].value == 'BlackRhino'
    kind_at = heads.index('Kind') + 1
    assert page.cell(row=3, column=kind_at).value == 'Insert'
    model_at = heads.index('Riser model') + 1
    assert page.cell(row=3, column=model_at).value == 'HMF-H'
    part_at = heads.index('Part number') + 1
    assert page.cell(row=3, column=part_at).value is None, \
        'the search does not know it, so it is left blank: leave alone'
    assert 'How to' in book.sheetnames


def test_a_blank_sheet_is_the_columns_and_the_rules():
    book = load_workbook(io.BytesIO(sheet.write([], {})))
    assert book['Assets'].max_row == 2


# -- the sheet in --------------------------------------------------------------

def test_a_sheet_comes_back_as_rows_of_changes():
    got = sheet.read(workbook(['Serial', 'Marking', 'RFID'],
                              ['NE 42-12', 'NE 42-13', None],
                              ['NE 25-15', None, 'E200ABCD']))
    assert got.ok
    assert [f.key for f in got.columns] == ['markinginformation', 'rfid']
    assert [(r.serial, r.values) for r in got.rows] == [
        ('NE 42-12', {'markinginformation': 'NE 42-13'}),
        ('NE 25-15', {'rfid': 'E200ABCD'})]


def test_blank_leaves_alone_and_a_dash_clears():
    got = sheet.read(workbook(['Serial', 'RFID', 'Material'],
                              ['NE 42-12', '-', None]))
    assert got.rows[0].values == {'rfid': None}


def test_the_sheet_this_writes_comes_back_in_unchanged():
    """The help row is recognised and skipped; the filled values are not
    changes unless somebody changed them, which the planner decides."""
    blob = sheet.write(ASSETS['boltsAndInserts'], {})
    got = sheet.read(blob)
    assert got.ok
    assert [r.serial for r in got.rows] == ['NE 42-12', 'NE 25-15']
    assert got.rows[0].values['risermodel'] == 'HMF-H'
    assert 'Site' in got.ignored


def test_unknown_columns_are_ignored_and_named():
    got = sheet.read(workbook(['Serial', 'Colour of the box', 'Marking'],
                              ['NE 42-12', 'red', 'NE 1']))
    assert got.ok and got.ignored == ['Colour of the box']
    assert got.rows[0].values == {'markinginformation': 'NE 1'}


def test_no_serial_column_is_refused():
    got = sheet.read(workbook(['Name', 'Marking'], ['x', 'y']))
    assert not got.ok and 'No Serial column' in got.trouble


def test_a_bad_cell_is_named_and_the_rest_of_the_row_is_kept():
    got = sheet.read(workbook(['Serial', 'Nominal diameter', 'Marking'],
                              ['NE 42-12', 'thick', 'NE 1']))
    assert got.ok
    assert got.problems == ["line 2, Nominal diameter: 'thick' is not a number"]
    assert got.rows[0].values == {'markinginformation': 'NE 1'}


def test_a_serial_on_the_sheet_twice_uses_the_first_and_says_so():
    got = sheet.read(workbook(['Serial', 'Marking'], ['NE 42-12', 'a'],
                              ['ne42-12', 'b']))
    assert [r.values for r in got.rows] == [{'markinginformation': 'a'}]
    assert 'twice' in got.problems[0]


def test_rows_with_no_serial_are_counted_and_skipped():
    got = sheet.read(workbook(['Serial', 'Marking'], [None, 'a'],
                              ['NE 42-12', 'b']))
    assert got.blank_serials == 1 and len(got.rows) == 1


def test_a_sheet_that_changes_nothing_says_so():
    got = sheet.read(workbook(['Serial', 'Marking'], ['NE 42-12', None]))
    assert not got.ok and 'nothing to change' in got.trouble


def test_something_that_is_not_a_workbook_is_refused_kindly():
    got = sheet.read(b'not a workbook')
    assert not got.ok and 'not a workbook' in got.trouble


def test_only_the_columns_somebody_filled_in_are_reported():
    """
    The sheet this page hands out carries every column. Listing them back
    was the page reciting its own template rather than saying what the
    sheet asked for.
    """
    got = sheet.read(workbook(['Serial', 'Marking', 'RFID', 'Material'],
                              ['NE 42-12', None, 'E200ABCD', None],
                              ['NE 25-15', None, 'E200BEEF', None]))
    assert [f.label for f in got.columns] == ['Marking', 'RFID', 'Material']
    assert [f.label for f in got.filled] == ['RFID']


def test_a_sheet_that_fills_several_columns_names_them_in_order():
    got = sheet.read(workbook(['Serial', 'Marking', 'RFID'],
                              ['NE 42-12', 'a', None],
                              ['NE 25-15', None, 'b']))
    assert [f.label for f in got.filled] == ['Marking', 'RFID']
