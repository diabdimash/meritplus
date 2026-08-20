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


def test_the_uploaded_workbook_is_never_the_one_written_to(filled, tmp_path):
    before = WORKBOOK.read_bytes()
    sheet.write(filled, [dict(r) for r in filled.rows], tmp_path / 'copy.xlsx')
    assert WORKBOOK.read_bytes() == before
