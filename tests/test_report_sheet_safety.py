"""
The workbook with what Merit actually sends in it, and with a lot of it.

Text nobody here wrote goes into every cell: a note pasted from Word with a
character the file format refuses, a note beginning "=" that Excel would
run. And a fleet of joints split by line is tens of thousands of rows, each
block merged, which used to take a minute and a half.
"""
import io
import math
import time

from openpyxl import Workbook, load_workbook

from core import cells
from features.reports import sheet

TITLES = ['Rig', 'Joint Number', 'Line', 'Notes']


def opened(blob):
    return load_workbook(io.BytesIO(blob))


# -- core.cells ---------------------------------------------------------------

def test_a_control_character_is_taken_out_and_the_rest_kept():
    assert cells.safe('line one\x0bline two\x00') == 'line oneline two'
    assert cells.safe('kept\nas it is\t') == 'kept\nas it is\t'


def test_text_that_reads_as_a_formula_is_kept_as_text():
    page = Workbook().active
    for at, text in enumerate(['=HYPERLINK("x","click")', '+1', '-2', '@SUM',
                               '\t=1', '\r=1'], start=1):
        cell = cells.write(page.cell(row=at, column=1), text)
        assert cell.data_type == 's', text
        assert cell.value == text


def test_numbers_and_dates_are_left_as_they_are():
    page = Workbook().active
    assert cells.write(page.cell(row=1, column=1), 6.5).data_type == 'n'
    assert cells.write(page.cell(row=2, column=1), -3).value == -3


def test_a_number_that_is_not_one_is_blank():
    assert cells.safe(float('nan')) is None
    assert cells.safe(float('inf')) is None
    assert cells.safe(1.5) == 1.5


def test_text_longer_than_a_cell_holds_is_cut_at_the_limit():
    assert len(cells.safe('x' * 40000)) == cells.MOST


# -- the report's workbook ------------------------------------------------------

def test_a_note_with_a_word_line_break_does_not_fail_the_run():
    blob = sheet.write('R', TITLES, [{'Rig': 'A', 'Notes': 'one\x0btwo'}])
    assert opened(blob)['A'].cell(row=4, column=4).value == 'onetwo'


def test_a_note_beginning_with_equals_is_text_in_the_file():
    blob = sheet.write('=1+1', TITLES, [
        {'Rig': 'A', 'Notes': '=HYPERLINK("http://example.invalid","x")'},
        {'Rig': 'A', 'Notes': '== see attached =='}])
    page = opened(blob)['A']
    for row in (4, 5):
        cell = page.cell(row=row, column=4)
        assert cell.data_type == 's' and cell.value.startswith('=')
    assert opened(blob)['Summary'].cell(row=1, column=1).data_type == 's'


def test_a_number_that_is_not_one_leaves_the_file_readable():
    blob = sheet.write('R', ['Rig', 'Life'], [{'Rig': 'A', 'Life': math.nan},
                                              {'Rig': 'A', 'Life': math.inf}])
    page = opened(blob)['A']
    assert page.cell(row=4, column=2).value is None
    assert page.cell(row=5, column=2).value is None


# -- sheet names --------------------------------------------------------------

def test_sheet_names_are_compared_whatever_their_capitals():
    assert sheet.tab_name('summary', ['Summary']) == 'summary (2)'
    book = opened(sheet.write('R', ['Rig'], [{'Rig': 'summary'},
                                             {'Rig': 'ALL RIGS'}]))
    assert book.sheetnames == ['Summary', 'summary (2)', 'ALL RIGS',
                               'All Rigs (2)']


# -- the same joint number on two rigs ------------------------------------------

def test_one_joint_number_on_two_rigs_is_not_flagged_on_all_rigs():
    rows = [{'Rig': 'A', 'Joint Number': '12', 'Line': 'Main Tube'},
            {'Rig': 'B', 'Joint Number': '12', 'Line': 'Main Tube'},
            {'Rig': 'B', 'Joint Number': '14', 'Line': 'Main Tube'},
            {'Rig': 'B', 'Joint Number': '14', 'Line': 'Main Tube'}]
    for at, row in enumerate(rows):
        row[sheet.BLOCK] = at
    book = opened(sheet.write('R', TITLES, rows, flag_on='Joint Number'))
    combined = book['All Rigs']
    tinted = [combined.cell(row=r, column=2).fill.fgColor.rgb
              for r in range(4, 8)]
    flag = sheet.FLAG_FILL.fgColor.rgb
    assert tinted[:2] != [flag, flag], 'joint 12 is two joints, one a rig'
    assert tinted[2:] == [flag, flag], 'joint 14 twice on rig B is flagged'


def test_rows_with_no_rig_get_the_unknown_rig_sheet():
    book = opened(sheet.write('R', ['Rig'], [{'Rig': 'A'}, {'Rig': ''}]))
    assert sheet.NO_RIG in book.sheetnames


# -- merging a big sheet --------------------------------------------------------

def joints(count, lines=4):
    out = []
    for joint in range(count):
        for line in range(lines):
            out.append({'Rig': 'A', 'Joint Number': f'J{joint}',
                        'Line': f'L{line}', sheet.BLOCK: joint})
    return out


def test_each_block_is_merged_down_its_rows_and_only_those():
    blob = sheet.write('R', TITLES, joints(3), repeated=['Rig',
                                                         'Joint Number'])
    page = opened(blob)['A']
    merged = sorted(str(one) for one in page.merged_cells.ranges)
    assert merged == sorted(['A4:A7', 'A8:A11', 'A12:A15',
                             'B4:B7', 'B8:B11', 'B12:B15'])
    assert page.cell(row=4, column=2).value == 'J0'
    assert page.cell(row=8, column=2).value == 'J1'
    assert page.cell(row=5, column=2).value is None, 'under the merge'
    assert page.cell(row=4, column=3).value == 'L0', 'lines are not merged'


def test_a_merge_does_not_search_the_merges_already_made(monkeypatch):
    """
    openpyxl's merge_cells looks through every merge on the sheet before
    adding one, which is what made a big sheet take the square of its size.
    """
    from openpyxl.worksheet.cell_range import MultiCellRange
    looked = []
    real = MultiCellRange.__contains__
    monkeypatch.setattr(MultiCellRange, '__contains__',
                        lambda self, coord: looked.append(coord)
                        or real(self, coord))
    sheet.write('R', TITLES, joints(50), repeated=['Rig', 'Joint Number'])
    assert looked == []


def test_a_fleet_of_joints_split_by_line_writes_in_seconds():
    rows = joints(1250)                      # 5,000 rows, 1,250 blocks
    began = time.perf_counter()
    blob = sheet.write('R', TITLES, rows, repeated=['Rig', 'Joint Number'])
    took = time.perf_counter() - began
    assert len(opened(blob)['A'].merged_cells.ranges) == 2 * 1250
    assert took < 10, f'{took:.1f}s'
