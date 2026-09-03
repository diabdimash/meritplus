"""
The joints table out to a workbook, and a campaign back from one.

The import is the alternative to dropping a folder, so most of what is here
is about it reading only paths and working everything else out again --
exactly as it would from a folder -- rather than believing a column somebody
typed in Excel.
"""

import io

from openpyxl import Workbook, load_workbook

from features.ndt import gather, grid, match, sheet
from types import SimpleNamespace

ROWS = [
    {'joint': 'AMS-001', 'number': '026', 'rig': 'Deepwater Aquila',
     'line': 'Main Tube', 'kind': 'scan', 'file': 'AMS-001-MW.scn',
     'path': 'P/01022026/AMS-001/AMS-001-MW.scn', 'size': 2400000},
    {'joint': 'AMS-001', 'number': '026', 'rig': 'Deepwater Aquila',
     'line': 'Main Tube', 'kind': 'data export', 'file': 'AMS-001-MW.CSV',
     'path': 'P/01022026/AMS-001/AMS-001-MW.CSV', 'size': 51200},
]


def placed(names, number='026'):
    joint = gather.gather(names).joints[0]
    return SimpleNamespace(
        joint=joint, placed=True,
        riser=match.Riser(id='r-1', number=number, serial='s',
                          rig='Deepwater Aquila'))


# -- out: every joint, every file, every path ------------------------------

def test_one_row_per_file_not_per_joint():
    """
    "Which file went where" is the question somebody takes away from this
    page. A joint with its files squeezed into one cell cannot be sorted,
    filtered or checked by anybody.
    """
    rows = grid.file_rows([placed(
        [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')])])
    assert len(rows) == 8
    assert {r['joint'] for r in rows} == {'AMS-001'}
    assert sorted({r['kind'] for r in rows}) == ['data export', 'scan']


def test_the_path_is_carried_not_just_the_name():
    """
    Two files called MW.scn in two joint folders are one file by name. The
    path is the identity, and it is what the workbook can be read back from.
    """
    rows = grid.file_rows([placed(['DAY1/AMS-001/AMS-001-MW.scn'])])
    assert rows[0]['path'] == 'DAY1/AMS-001/AMS-001-MW.scn'
    assert rows[0]['file'] == 'AMS-001-MW.scn'


def test_the_lines_come_out_in_the_order_the_page_lists_them():
    """So the workbook and the screen can be read side by side."""
    rows = grid.file_rows([placed(['AMS-001-BOX-GW.scn', 'AMS-001-KL.scn',
                                   'AMS-001-MW.scn'])])
    assert [r['line'] for r in rows] == ['Main Tube', 'Kill Line',
                                         'Girth weld BOX']


def test_a_second_scan_of_one_tube_gets_its_own_row():
    rows = grid.file_rows([placed(['AMS-001-MW.scn', 'AMS-001-MW-SCN2.scn'])])
    assert len(rows) == 2
    assert all(r['kind'] == 'scan' for r in rows)


def test_a_joint_on_no_rig_still_exports_its_files():
    loose = SimpleNamespace(joint=gather.gather(['AMS-001-MW.scn']).joints[0],
                            placed=False, riser=None)
    rows = grid.file_rows([loose])
    assert rows[0]['joint'] == 'AMS-001'
    assert rows[0]['rig'] == '' and rows[0]['number'] == ''


def test_the_file_sheet_has_the_columns_and_the_rows():
    page = load_workbook(io.BytesIO(sheet.write(ROWS)))[sheet.SHEET]
    lines = [list(line) for line in page.iter_rows(values_only=True)]
    assert lines[0] == ['Joint', 'Line', 'Kind', 'File', 'Path', 'Size']
    assert lines[1][4] == 'P/01022026/AMS-001/AMS-001-MW.scn'
    assert lines[1][5] == 2400000, 'a number, so it can be summed'


def test_a_joint_and_a_line_are_written_once():
    """
    Repeated down every row it is four hundred copies of AMS-001 for the eye
    to step over, and the shape of the thing -- this joint, these lines,
    these files -- disappears into it. Blank means "same as above", which is
    what a person reads it as anyway.
    """
    rows = grid.file_rows([placed(
        ['AMS-001-MW.scn', 'AMS-001-MW.csv', 'AMS-001-BR.scn'])])
    page = load_workbook(io.BytesIO(sheet.write(rows)))[sheet.SHEET]
    got = [(line[0], line[1]) for line in page.iter_rows(min_row=2,
                                                         values_only=True)]
    assert got == [('AMS-001', 'Main Tube'),
                   (None, None),
                   (None, 'Mud Boost')]


def test_a_new_joint_says_its_name_again():
    rows = grid.file_rows([placed(['AMS-001-MW.scn']),
                           placed(['AMS-002-MW.scn'], number='027')])
    page = load_workbook(io.BytesIO(sheet.write(rows)))[sheet.SHEET]
    assert [line[0] for line in page.iter_rows(min_row=2, values_only=True)]         == ['AMS-001', 'AMS-002']


def test_each_joint_is_banded_so_the_eye_finds_where_one_ends():
    rows = grid.file_rows([placed(['AMS-001-MW.scn', 'AMS-001-MW.csv']),
                           placed(['AMS-002-MW.scn'], number='027')])
    page = load_workbook(io.BytesIO(sheet.write(rows)))[sheet.SHEET]
    shaded = [page.cell(at, 1).fill.fgColor.rgb.endswith('F7F9FB')
              for at in range(2, 5)]
    assert shaded == [True, True, False], 'one block shaded, the next not'


def test_the_joints_sheet_answers_how_they_stand():
    """
    A thousand rows of paths cannot answer "how many joints are short of
    something", which is the question somebody opens the workbook with.
    """
    joints = grid.joint_rows([
        placed([f'AMS-001-{w}.{e}' for w in gather.OWED
                for e in ('scn', 'csv')]),
        placed(['AMS-002-MW.scn'], number='027')])
    page = load_workbook(io.BytesIO(sheet.write([], joints=joints)))[
        sheet.JOINTS]
    lines = [list(line) for line in page.iter_rows(values_only=True)]
    assert lines[0][:6] == ['Joint', 'Merit joint', 'Serial', 'Rig', 'Files',
                            'State']
    assert lines[1][0] == 'AMS-001' and lines[1][5] == 'complete'
    assert lines[2][0] == 'AMS-002' and lines[2][5] == 'unfinished'
    assert 'Mud Boost' in lines[2][6], 'and what it owes, by name'


def test_the_joints_sheet_is_the_one_that_opens():
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    assert book.sheetnames[0] == sheet.JOINTS
    assert sheet.SHEET in book.sheetnames


def test_a_file_found_in_three_months_explains_itself():
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    said = ' '.join(str(c.value or '')
                    for line in book['About'].iter_rows() for c in line)
    assert 'one path per row on the paths sheet' in said.lower()
    assert 'same as above' in said, 'the blank cells are explained'
    assert 'the template' in said, 'and that an empty one is a template'
    # Including the one thing it cannot do, said before somebody finds out.
    assert 'needs the files themselves' in said


# -- back: a campaign described by a list ----------------------------------

def test_a_round_trip_gives_back_the_paths():
    """
    The blank joint and line cells matter not at all here: the path is on
    every row, and the path is the only thing read.
    """
    got = sheet.read(sheet.write(ROWS))
    assert got.ok
    assert [p for p, _s in got.files] == [
        'P/01022026/AMS-001/AMS-001-MW.scn',
        'P/01022026/AMS-001/AMS-001-MW.CSV']
    assert [s for _p, s in got.files] == [2400000, 51200]


def test_the_paths_gather_into_the_same_joints():
    """
    The whole point: a list of names is a complete description of a campaign
    as far as the reading goes, because the module only ever reads names.
    """
    rows = grid.file_rows([placed(
        [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')])])
    got = sheet.read(sheet.write(rows))
    again = gather.gather([p for p, _s in got.files])
    assert [j.id for j in again.joints] == ['AMS-001']
    assert again.joints[0].complete, 'and it comes back finished, as it went'


def test_only_the_path_column_is_read():
    """
    Everything else is this page's reading of the paths and is worked out
    again. A column claiming otherwise would be a fact invented in Excel.
    """
    meddled = [dict(ROWS[0], joint='NONSENSE', line='Kill Line',
                    kind='data export', number='999')]
    got = sheet.read(sheet.write(meddled))
    assert got.ok
    assert vars(got).keys() == {'files', 'trouble', 'blank'}
    again = gather.gather([p for p, _s in got.files])
    assert again.joints[0].id == 'AMS-001', 'read from the path, not the cell'


def test_a_column_somebody_headed_themselves_is_found():
    """Not everybody starts from the export."""
    for heading in ('Path', 'File path', 'Filename', 'File'):
        book = Workbook()
        book.active.title = 'Sheet1'
        book.active.append([heading])
        book.active.append(['AMS-001-MW.scn'])
        out = io.BytesIO()
        book.save(out)
        got = sheet.read(out.getvalue())
        assert got.ok, heading
        assert got.files == [('AMS-001-MW.scn', None)], heading


def test_a_size_nobody_wrote_is_not_required():
    book = Workbook()
    book.active.append(['Path'])
    book.active.append(['AMS-001-MW.scn'])
    out = io.BytesIO()
    book.save(out)
    assert sheet.read(out.getvalue()).files == [('AMS-001-MW.scn', None)]


def test_a_size_that_is_not_a_number_does_not_stop_it():
    book = Workbook()
    book.active.append(['Path', 'Size'])
    book.active.append(['AMS-001-MW.scn', '1.4 MB'])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.ok
    assert got.files == [('AMS-001-MW.scn', None)]


def test_backslashes_become_the_separator_the_rest_of_the_page_reads():
    book = Workbook()
    book.active.append(['Path'])
    book.active.append(['P\\DAY1\\AMS-001\\AMS-001-MW.scn'])
    out = io.BytesIO()
    book.save(out)
    assert sheet.read(out.getvalue()).files[0][0] \
        == 'P/DAY1/AMS-001/AMS-001-MW.scn'


def test_a_row_with_no_path_is_counted_and_skipped():
    book = Workbook()
    book.active.append(['Path'])
    book.active.append(['AMS-001-MW.scn'])
    book.active.append([None])
    book.active.append(['   '])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.count == 1
    assert got.blank == 2


def test_the_same_path_twice_is_one_file():
    book = Workbook()
    book.active.append(['Path'])
    book.active.append(['AMS-001-MW.scn'])
    book.active.append(['AMS-001-MW.scn'])
    out = io.BytesIO()
    book.save(out)
    assert sheet.read(out.getvalue()).count == 1


def test_a_path_that_looks_like_a_formula_survives_the_round_trip():
    """
    A value beginning = + - or @ is a formula to openpyxl and to Excel, so
    written as one it comes back empty. It is also how a workbook built from
    names off somebody else's disk runs something when it is opened.
    """
    rows = [dict(ROWS[0], path='=cmd|.exe', file='=cmd|.exe')]
    got = sheet.read(sheet.write(rows))
    assert got.files == [('=cmd|.exe', 2400000)]


# -- what it refuses -------------------------------------------------------

def test_something_that_is_not_a_workbook_says_so():
    got = sheet.read(b'this is not a spreadsheet')
    assert not got.ok
    assert 'could not be opened' in got.trouble
    assert got.files == []


def test_a_workbook_with_no_path_column_says_which_headings_would_do():
    book = Workbook()
    book.active.append(['Something', 'Else'])
    book.active.append(['a', 'b'])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert not got.ok
    assert 'no path column' in got.trouble
    assert 'path' in got.trouble


def test_an_empty_workbook_says_so():
    book = Workbook()
    out = io.BytesIO()
    book.save(out)
    assert 'empty' in sheet.read(out.getvalue()).trouble


def test_a_path_column_with_nothing_in_it_says_so():
    """Rather than reporting nought files read as though that were an answer."""
    book = Workbook()
    book.active.append(['Path'])
    book.active.append([None])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert not got.ok
    assert 'nothing in it' in got.trouble


# -- the sheet made to type into ------------------------------------------

def test_the_paths_sheet_asks_for_one_thing():
    """
    The grouped sheets are for reading and are a poor thing to type into.
    Somebody filling this in by hand has one thing to say per file, and this
    asks for exactly that: the joint, the line and the kind all come out of
    the path.
    """
    page = load_workbook(io.BytesIO(sheet.write(ROWS)))[sheet.PATHS]
    lines = [list(line) for line in page.iter_rows(values_only=True)]
    assert lines[0][:2] == ['Path', 'Size']
    assert 'ignored' in str(lines[0][2]), 'and the hint says so'
    assert [line[0] for line in lines[1:]] == [
        'P/01022026/AMS-001/AMS-001-MW.scn',
        'P/01022026/AMS-001/AMS-001-MW.CSV']


def test_the_paths_sheet_is_the_one_read_back():
    """
    So that typing into the sheet meant for typing into is what takes effect,
    rather than being quietly ignored in favour of the grouped one.
    """
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    book[sheet.PATHS]['A2'] = 'TYPED/BY-HAND-MW.scn'
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert 'TYPED/BY-HAND-MW.scn' in [p for p, _s in got.files]


def test_a_size_still_survives_the_round_trip():
    """It travels beside the path, so reading the one column loses nothing."""
    got = sheet.read(sheet.write(ROWS))
    assert [s for _p, s in got.files] == [2400000, 51200]


def test_an_empty_table_writes_a_template():
    """
    A button that only works once you already have the answer is no use to
    somebody trying to describe a campaign they cannot drop.
    """
    book = load_workbook(io.BytesIO(sheet.write([], joints=[])))
    assert book.sheetnames == [sheet.JOINTS, sheet.SHEET, sheet.PATHS,
                               'About']
    page = book[sheet.PATHS]
    assert page['A1'].value == 'Path'
    assert page.max_row == 1, 'a header and nothing else, waiting'


def test_a_template_filled_in_by_hand_reads_back():
    book = load_workbook(io.BytesIO(sheet.write([], joints=[])))
    page = book[sheet.PATHS]
    for at, path in enumerate(['YARD/RHI-001/RHI-001-MW.scn',
                               'YARD/RHI-001/RHI-001-MW.CSV'], start=2):
        page.cell(at, 1).value = path
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.ok
    assert got.count == 2
    again = gather.gather([p for p, _s in got.files])
    assert [j.id for j in again.joints] == ['RHI-001']


def test_a_template_nobody_filled_in_says_so_rather_than_reading_nothing():
    """
    Every sheet in it has a path column and none of them has a path. That is
    somebody bringing back the wrong file, and it is worth saying.
    """
    got = sheet.read(sheet.write([], joints=[]))
    assert not got.ok
    assert 'nothing in it' in got.trouble
