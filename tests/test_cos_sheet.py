"""
Reading the COS workbook, and checking the rules against one a person filled in.

cos_templates/Test1.xlsx is a real, completed COS sheet for the Laguna Star. It
is the only independent statement of what these columns are supposed to contain,
so the rules are replayed against it: if `zones_for` disagrees with the zones a
person wrote, or `build` produces a different certificate number from the one
already issued, that is a defect here and not in the workbook.

Skipped rather than failed when the workbook is absent, because it is a customer
document and may not travel with the source.
"""

from datetime import datetime

import pytest

from config.settings import settings
from features.cos import fill, naming, sheet

WORKBOOK = settings.BASE_DIR / 'cos_templates' / 'Test1.xlsx'
pytestmark = pytest.mark.skipif(not WORKBOOK.exists(),
                                reason='the sample COS workbook is not present')


@pytest.fixture(scope='module')
def filled():
    return sheet.read(WORKBOOK)


def test_the_columns_are_read_by_letter_not_by_header(filled):
    """Headers are template placeholders and change with the Word template."""
    assert filled.headers['C'] == '#SerialNum#'
    assert filled.headers['H'] == '#IssueDate#'


def test_every_row_that_names_a_joint_is_read(filled):
    assert len(filled) >= 5
    assert all(row['SerialNum'] for row in filled.rows)


def test_rows_keep_the_worksheet_line_they_came_from(filled):
    """A fill has to go back into the cell it was read from."""
    assert filled.row_numbers[0] == sheet.HEADER_ROW + 1
    assert len(filled.row_numbers) == len(filled.rows)


def test_a_serial_is_read_as_text_and_not_as_a_number(filled):
    """20092487-10543 must not arrive as 2009248710543.0."""
    assert filled.rows[0]['SerialNum'] == '20092487-10543'


# -- the rules, replayed against what a person wrote -----------------------

def test_the_zones_match_the_buoyancy_rating_on_every_row(filled):
    for row in filled.rows:
        assert fill.zones_for(row['BuoyRating']) == row['Zones'], row


def test_the_next_inspection_is_a_year_after_the_last_on_every_row(filled):
    for row in filled.rows:
        assert isinstance(row['IssueDate'], datetime), row
        assert fill.next_inspection(row['IssueDate']) == row['NextInspectDate'], row


def test_the_certificate_number_rebuilds_exactly_on_every_row(filled):
    """
    The whole formula, checked end to end against numbers already issued:
    customer, rig, joint without dashes, serial without dashes, year, revision.
    """
    for row in filled.rows:
        issued = naming.parse(row['certNum'])
        assert issued is not None, row['certNum']
        rebuilt = naming.build(
            issued.customer, issued.rig,
            row['CustomerRefNum'], row['SerialNum'],
            year=int(issued.year), revision=int(issued.revision),
        )
        assert rebuilt == row['certNum'], row


def test_every_rating_in_the_sheet_is_one_of_the_ratings_in_use(filled):
    for row in filled.rows:
        assert fill.is_known_rating(row['BuoyRating']), row['BuoyRating']


# -- writing back ----------------------------------------------------------

def test_writing_back_keeps_the_workbook_and_changes_only_the_cells(filled, tmp_path):
    rows = [dict(row) for row in filled.rows]
    rows[0]['BuoyRating'] = "8000'"
    rows[0]['Zones'] = fill.zones_for("8000'")

    written = sheet.write(filled, rows, tmp_path / 'filled.xlsx')
    reread = sheet.read(written)

    assert len(reread) == len(filled)
    assert reread.rows[0]['BuoyRating'] == "8000'"
    assert reread.rows[0]['Zones'] == 'B, C, D'
    # everything else survived, including the header block above the data
    assert reread.headers == filled.headers
    assert reread.rows[1] == filled.rows[1]


def test_a_joint_taken_out_does_not_shift_the_ones_below_it(filled, tmp_path):
    """
    Written back by position, the joints after a removed one went into the
    rows of the ones before them: the second joint's fill landed on the
    first joint's row.
    """
    assert len(filled) >= 3
    rows = [dict(row) for row in filled.rows]
    del rows[0]
    rows[0]['BuoyRating'] = "8000'"

    reread = sheet.read(sheet.write(filled, rows, tmp_path / 'less.xlsx'))

    assert reread.rows[0] == filled.rows[0], 'the removed joint is left as it was'
    assert reread.rows[1]['SerialNum'] == filled.rows[1]['SerialNum']
    assert reread.rows[1]['BuoyRating'] == "8000'"
    assert reread.rows[2] == filled.rows[2]


def test_a_joint_added_by_hand_goes_below_the_sheet(filled, tmp_path):
    rows = [dict(row) for row in filled.rows]
    added = sheet.blank_row()
    added.update(SerialNum='HAND-1', CustomerRefNum='J-999')
    rows.insert(1, added)

    reread = sheet.read(sheet.write(filled, rows, tmp_path / 'more.xlsx'))

    assert len(reread) == len(filled) + 1
    assert [r['SerialNum'] for r in reread.rows[:-1]] == \
        [r['SerialNum'] for r in filled.rows]
    assert reread.rows[-1]['SerialNum'] == 'HAND-1'
    assert reread.rows[-1][sheet.SHEET_ROW] > max(filled.row_numbers)


def test_the_uploaded_workbook_is_never_the_one_written_to(filled, tmp_path):
    before = WORKBOOK.read_bytes()
    sheet.write(filled, [dict(r) for r in filled.rows], tmp_path / 'copy.xlsx')
    assert WORKBOOK.read_bytes() == before


# -- a sheet typed in rather than uploaded ---------------------------------

def test_a_blank_joint_has_every_column_and_no_values():
    blank = sheet.blank_row()
    assert set(blank) == set(sheet.COLUMNS.values())
    assert not any(blank.values())


def test_a_new_workbook_reads_back_through_the_same_reader(tmp_path):
    """What this writes has to be something it can be handed again."""
    typed = [
        {**sheet.blank_row(), 'SerialNum': '20092487-10543',
         'CustomerRefNum': 'LGS-017', 'certNum': '1003-LGS-LGS017-2009248710543-26-1',
         'BuoyRating': 'Slick', 'Zones': 'A, B, C, D, E',
         'IssueDate': datetime(2026, 8, 10),
         'NextInspectDate': datetime(2027, 8, 10)},
        {**sheet.blank_row(), 'SerialNum': '20091483-10450',
         'CustomerRefNum': 'LGS-045', 'BuoyRating': "4000'"},
    ]
    written = sheet.write_new(typed, tmp_path / 'typed.xlsx')
    reread = sheet.read(written)

    assert len(reread) == 2
    # Readable headings, because nothing finds a column by them: the reader
    # goes by letter, and whoever is typing goes by what the certificate calls
    # the field.
    assert reread.headers['C'] == 'Serial number'
    assert reread.rows[0]['certNum'] == '1003-LGS-LGS017-2009248710543-26-1'
    assert reread.rows[0]['IssueDate'] == datetime(2026, 8, 10)
    assert reread.rows[1]['BuoyRating'] == "4000'"


def test_internal_keys_on_a_row_never_reach_the_workbook(tmp_path):
    """The page hangs a riser id on a row; a workbook has no column for it."""
    typed = [{**sheet.blank_row(), 'SerialNum': '1', '_riser_id': 'abc-123'}]
    written = sheet.write_new(typed, tmp_path / 'typed.xlsx')

    from openpyxl import load_workbook
    text = str([cell.value for row in load_workbook(written).active.iter_rows()
                for cell in row])
    assert 'abc-123' not in text


# -- linking a joint back to Merit -----------------------------------------

def test_the_merit_link_is_the_address_merit_actually_uses():
    """
    Confirmed against a real riser, not inferred.

    Every other Merit path in this app is an API endpoint, and the page a
    person opens does not follow the same shape, so this is pinned rather than
    left to be re-derived.
    """
    from config.settings import settings
    assert settings.MERIT_RISER_URL.format(id='85ecf6b7-7f46-11ee-9814-0e6ba5b74c62') == \
        ('https://merit.mertonriser.com/riser-details.html'
         '?riserid=85ecf6b7-7f46-11ee-9814-0e6ba5b74c62')


# -- the sheet a person fills in by hand -----------------------------------

def test_a_written_sheet_is_laid_out_for_typing_into(tmp_path):
    """
    Not decoration. A serial read as a number comes back as 2.00925E+10, a
    rating typed by hand is a rating spelt eight ways, and a date entered as
    text is a date the template cannot format.
    """
    from openpyxl import load_workbook

    written = sheet.write_new([sheet.blank_row() for _ in range(5)],
                              tmp_path / 'template.xlsx')
    workbook = load_workbook(written)
    joints = workbook['Joints']

    assert joints['C6'].number_format == '@'          # serial stays text
    assert joints['H6'].number_format == 'dd-mmm-yy'  # and a date is a date
    assert joints[f'C{sheet.HEADER_ROW}'].value == 'Serial number'


def test_the_choices_are_a_list_a_person_picks_from(tmp_path):
    from openpyxl import load_workbook

    written = sheet.write_new([sheet.blank_row()], tmp_path / 'template.xlsx')
    workbook = load_workbook(written)

    assert workbook['Choices'].sheet_state == 'hidden'
    rules = {str(dv.sqref)[0]: dv.formula1
             for dv in workbook['Joints'].data_validations.dataValidation}
    assert rules['F'].startswith('Choices!')
    assert rules['G'].startswith('Choices!')


def test_a_zone_set_is_one_choice_and_not_five(tmp_path):
    """
    Excel splits an inline list on commas, and "A, B, C, D, E" has four of
    them, so inline it offered A, B, C, D and E as separate answers.
    """
    from openpyxl import load_workbook

    written = sheet.write_new([sheet.blank_row()], tmp_path / 'template.xlsx')
    choices = load_workbook(written)['Choices']

    assert choices['B1'].value == 'A, B, C, D, E'
    assert choices['B2'].value == 'B, C, D'
    assert choices['B3'].value is None


def test_a_filled_sheet_still_reads_back_out_of_the_pretty_one(tmp_path):
    """Formatting is for the person; the reader must not notice it."""
    typed = [{**sheet.blank_row(), 'SerialNum': '20092487-10543',
              'CustomerRefNum': 'LGS-017', 'BuoyRating': 'Slick',
              'IssueDate': datetime(2026, 8, 10)}]
    written = sheet.write_new(typed, tmp_path / 'filled.xlsx')
    reread = sheet.read(written)

    assert len(reread) == 1
    assert reread.rows[0]['SerialNum'] == '20092487-10543'
    assert reread.rows[0]['IssueDate'] == datetime(2026, 8, 10)
