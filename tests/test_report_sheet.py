"""
A report as a workbook: sheets, blocks and the thing worth looking at.

Three behaviours the hand-written reports all had, and which are easy to
get subtly wrong:

  * a joint number is unique only within a rig, so a combined sheet
    without the rig column has rows nobody can tell apart
  * a block of four lines is one entry and reads as one; two assessments
    of the same joint are two entries and must not merge into one, which
    would hide the duplicate the report exists to show
  * that duplicate is tinted rather than left to be counted
"""
import io

import pytest
from openpyxl import load_workbook

from features.reports import sheet

TITLES = ['Rig', 'Joint Number', 'Assessed Date', 'Line',
          'Remaining Life (yrs)']


def a_block(rig, joint, when, lives=(6.4, 5.1, 7.8, 4.2)):
    names = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost')
    return [{'Rig': rig, 'Joint Number': joint, 'Assessed Date': when,
             'Line': line, 'Remaining Life (yrs)': life}
            for line, life in zip(names, lives)]


def opened(blob):
    return load_workbook(io.BytesIO(blob))


# -- sheets ---------------------------------------------------------------

def test_one_rig_gets_one_sheet_and_a_summary():
    book = opened(sheet.write('Remaining life', TITLES,
                              a_block('Tidal Action', 'DDS1-104', '2026-07-07')))
    assert book.sheetnames == ['Summary', 'Tidal Action']


def test_several_rigs_get_one_each_plus_all_rigs():
    rows = (a_block('Tidal Action', 'DDS1-104', '2026-07-07')
            + a_block('Deepwater Aquila', 'LGS-045', '2026-02-14'))
    book = opened(sheet.write('Remaining life', TITLES, rows))
    assert book.sheetnames == ['Summary', 'Tidal Action',
                               'Deepwater Aquila', 'All Rigs']
    assert book['All Rigs'].max_row == 4 + 8 - 1


def test_the_combined_sheet_keeps_the_rig_column():
    """A joint number is unique within a rig and not across them."""
    rows = (a_block('A', 'DDS1-104', '2026-07-07')
            + a_block('B', 'DDS1-104', '2026-02-14'))
    page = opened(sheet.write('x', TITLES, rows))['All Rigs']
    assert [c.value for c in page[3]][:2] == ['Rig', 'Joint Number']
    assert {page.cell(row=r, column=1).value for r in range(4, 12)} == {'A', 'B'}


@pytest.mark.parametrize('wanted, expected', [
    ('Tidal Action', 'Tidal Action'),
    ('Rig/With:Punctuation', 'Rig-With-Punctuation'),
    ('A' * 40, 'A' * 31),
    ('', 'Sheet'),
])
def test_a_rig_name_excel_would_refuse_is_made_acceptable(wanted, expected):
    assert sheet.tab_name(wanted) == expected


def test_two_rigs_that_truncate_the_same_are_still_two_sheets():
    """
    openpyxl renames a clash quietly, so a sheet somebody goes looking for
    is not where they looked. Numbered here, where it can be seen.
    """
    long_a, long_b = 'Deepwater Explorer ' + 'A' * 20, 'Deepwater Explorer ' + 'B' * 20
    first = sheet.tab_name(long_a)
    second = sheet.tab_name(long_b, [first])
    assert first != second
    assert len(second) <= 31


# -- blocks ---------------------------------------------------------------

REPEATED = ('Joint Number', 'Assessed Date')


def test_the_four_lines_of_a_joint_merge_into_one_entry():
    blob = sheet.write('x', TITLES,
                       a_block('A', 'DDS1-104', '2026-07-07'),
                       repeated=REPEATED)
    page = opened(blob)['A']
    merged = {str(r) for r in page.merged_cells.ranges}
    assert 'B4:B7' in merged, 'the joint number down the block'
    assert 'C4:C7' in merged, 'and the date'


def test_two_assessments_of_one_joint_stay_two_blocks():
    """
    The duplicate is the finding. Merging on the joint number alone would
    run them together and hide it.
    """
    rows = (a_block('A', 'DDS1-104', '2026-02-14')
            + a_block('A', 'DDS1-104', '2026-08-22'))
    page = opened(sheet.write('x', TITLES, rows, repeated=REPEATED))['A']
    merged = {str(r) for r in page.merged_cells.ranges}
    assert 'B4:B7' in merged and 'B8:B11' in merged
    assert 'B4:B11' not in merged, 'two entries, not one'


def test_a_report_with_nothing_to_expand_merges_nothing():
    flat = [{'Rig': 'A', 'Joint Number': f'J-{n}', 'Assessed Date': '2026-01-01',
             'Line': '', 'Remaining Life (yrs)': ''} for n in range(3)]
    page = opened(sheet.write('x', TITLES, flat, repeated=REPEATED))['A']
    assert not page.merged_cells.ranges


# -- the thing worth looking at -------------------------------------------

def test_a_joint_appearing_twice_is_tinted():
    rows = (a_block('A', 'DDS1-104', '2026-02-14')
            + a_block('A', 'DDS1-104', '2026-08-22')
            + a_block('A', 'DDS1-105', '2026-03-01'))
    page = opened(sheet.write('x', TITLES, rows, repeated=REPEATED,
                              flag_on='Joint Number'))['A']
    assert page.cell(row=4, column=2).fill.fgColor.rgb.endswith('FDF3D0')
    assert page.cell(row=8, column=2).fill.fgColor.rgb.endswith('FDF3D0')
    assert not page.cell(row=12, column=2).fill.fgColor.rgb.endswith('FDF3D0')


def test_a_joint_appearing_once_with_four_lines_is_not_tinted():
    """Four rows is one entry, not four appearances."""
    page = opened(sheet.write('x', TITLES,
                              a_block('A', 'DDS1-104', '2026-07-07'),
                              repeated=REPEATED,
                              flag_on='Joint Number'))['A']
    assert not page.cell(row=4, column=2).fill.fgColor.rgb.endswith('FDF3D0')


def test_the_summary_names_the_duplicates():
    rows = (a_block('A', 'DDS1-104', '2026-02-14')
            + a_block('A', 'DDS1-104', '2026-08-22'))
    page = opened(sheet.write('Remaining life', TITLES, rows,
                              repeated=REPEATED,
                              flag_on='Joint Number'))['Summary']
    said = ' '.join(str(c.value) for row in page.iter_rows() for c in row
                    if c.value is not None)
    assert 'DDS1-104' in said
    assert 'Remaining life' in said


# -- the summary ----------------------------------------------------------

def test_the_summary_counts_each_rig_and_the_whole():
    rows = (a_block('A', 'J-1', '2026-01-01')
            + a_block('B', 'J-2', '2026-01-01'))
    page = opened(sheet.write('x', TITLES, rows))['Summary']
    said = [[c.value for c in row] for row in page.iter_rows()]
    flat = [str(v) for row in said for v in row if v is not None]
    assert 'Total' in flat
    assert '8' in flat, 'two rigs, four lines each'


def test_a_workbook_opens_on_its_summary():
    book = opened(sheet.write('x', TITLES, a_block('A', 'J', '2026-01-01')))
    assert book.sheetnames[0] == 'Summary'


# -- the cells ------------------------------------------------------------

def test_an_empty_value_is_blank_rather_than_the_word_none():
    rows = [{'Rig': 'A', 'Joint Number': 'J-1', 'Assessed Date': None,
             'Line': None, 'Remaining Life (yrs)': None}]
    page = opened(sheet.write('x', TITLES, rows))['A']
    assert page.cell(row=4, column=3).value in (None, '')


def test_a_yes_or_no_column_reads_as_words():
    titles = ['Rig', 'Joint Number', 'Found']
    rows = [{'Rig': 'A', 'Joint Number': 'J-1', 'Found': True},
            {'Rig': 'A', 'Joint Number': 'J-2', 'Found': False}]
    page = opened(sheet.write('x', titles, rows))['A']
    assert page.cell(row=4, column=3).value == 'Yes'
    assert page.cell(row=5, column=3).value == 'No'


def test_no_rows_still_makes_a_readable_workbook():
    book = opened(sheet.write('Nothing found', TITLES, []))
    assert 'Summary' in book.sheetnames
    said = ' '.join(str(c.value) for row in book['Summary'].iter_rows()
                    for c in row if c.value is not None)
    assert 'Nothing found' in said


def test_the_filename_carries_the_report_and_the_moment():
    made = sheet.filename('Remaining life / by line')
    assert made.startswith('Remaining life  by line ')
    assert made.endswith('.xlsx')


def test_a_date_reads_as_a_date_and_not_as_a_timestamp():
    """
    Merit keeps dates as timestamps, so an assessed date arrives carrying
    a time nobody entered. Formatted rather than turned into text, so the
    cell still sorts and filters as a date.
    """
    from datetime import datetime
    titles = ['Rig', 'Joint Number', 'Assessed Date']
    rows = [{'Rig': 'A', 'Joint Number': 'J-1',
             'Assessed Date': datetime(2026, 7, 3, 7, 0)}]
    page = opened(sheet.write('x', titles, rows))['A']
    cell = page.cell(row=4, column=3)
    assert cell.number_format == 'dd-mmm-yy'
    assert isinstance(cell.value, datetime), 'still a date, not text'
