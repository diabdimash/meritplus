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


def test_the_joints_sheet_opens_when_there_are_joints():
    joints = grid.joint_rows([placed(['AMS-001-MW.scn'])])
    book = load_workbook(io.BytesIO(sheet.write(ROWS, joints=joints)))
    assert book.sheetnames[0] == sheet.JOINTS
    assert sheet.SHEET in book.sheetnames


def test_a_template_has_no_empty_joints_sheet():
    """
    It is worked out from the paths and cannot fill itself in a spreadsheet,
    so an empty one is a sheet somebody waits for and then asks about. It
    appears on the next export, once the paths have been read.
    """
    book = load_workbook(io.BytesIO(sheet.write([], joints=[])))
    assert book.sheetnames == [sheet.SHEET, 'About']
    assert sheet.JOINTS not in book.sheetnames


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
    assert set(vars(got)) == {'files', 'trouble', 'blank', 'said',
                              'odd_lines'}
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


# -- one sheet read, one derived ------------------------------------------

def test_there_are_two_sheets_and_only_one_is_read():
    """
    Three was too many. The path column on the file sheet is the whole of
    what an import needs, so a second sheet holding the same paths was one
    more thing to keep in step for no answer it could give.
    """
    book = load_workbook(io.BytesIO(sheet.write(
        ROWS, joints=grid.joint_rows([placed(['AMS-001-MW.scn'])]))))
    assert book.sheetnames == [sheet.JOINTS, sheet.SHEET, 'About']


def test_the_joints_sheet_is_derived_and_never_read():
    """
    Kept only because it is automatic: worked out from the paths, never read
    back, so it cannot fall out of step with what it summarises.
    """
    book = load_workbook(io.BytesIO(sheet.write(
        ROWS, joints=grid.joint_rows([placed(['AMS-001-MW.scn'])]))))
    # Wreck it entirely; the import does not care.
    page = book[sheet.JOINTS]
    for at in range(2, page.max_row + 1):
        for col in range(1, 10):
            page.cell(at, col).value = 'NONSENSE'
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.ok
    assert [p for p, _s in got.files] == [r['path'] for r in ROWS]


def test_the_file_sheet_is_what_gets_typed_into():
    """
    Put paths in the Path column and leave the rest blank: everything beside
    it is worked out again from the path.
    """
    book = load_workbook(io.BytesIO(sheet.write([], joints=[])))
    page = book[sheet.SHEET]
    at = page.max_row + 1
    for path in ('YARD/RHI-001/RHI-001-MW.scn', 'YARD/RHI-001/RHI-001-MW.CSV'):
        page.cell(at, 5).value = path          # the Path column, nothing else
        at += 1
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.ok and got.count == 2
    again = gather.gather([p for p, _s in got.files])
    assert [j.id for j in again.joints] == ['RHI-001']
    assert again.joints[0].pieces['MW'].complete, 'the line read off the path'


def test_an_empty_table_writes_a_template():
    """
    A button that only works once you already have the answer is no use to
    somebody trying to describe a campaign they cannot drop.
    """
    book = load_workbook(io.BytesIO(sheet.write([], joints=[])))
    page = book[sheet.SHEET]
    assert [c.value for c in page[1]] == ['Joint', 'Line', 'Kind', 'File',
                                          'Path', 'Size']
    assert page.max_row == 1, 'the columns and nothing under them'


def test_a_template_nobody_filled_in_says_so():
    got = sheet.read(sheet.write([], joints=[]))
    assert not got.ok
    assert 'nothing in it' in got.trouble


def test_the_about_sheet_says_how_to_fill_it_in():
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    said = ' '.join(str(c.value or '')
                    for line in book['About'].iter_rows() for c in line)
    assert 'one path per row in the Path column' in said
    assert 'That is all that is needed' in said
    # The two that are read as corrections say when to touch them.
    assert 'only where the filename is wrong' in said
    assert 'carries down the rows below it' in said
    assert 'A line does not' in said
    assert 'never read back' in said, 'and that the joints sheet is derived'
    assert 'needs the files themselves' in said, 'and what it cannot do'


# -- easier to fill in ----------------------------------------------------

def test_the_line_column_offers_the_seven_it_can_be():
    """
    A column that only ever holds one of seven things should not be typed
    into freehand.
    """
    page = load_workbook(io.BytesIO(sheet.write(ROWS)))[sheet.SHEET]
    lists = [v for v in page.data_validations.dataValidation
             if v.type == 'list']
    said = ' '.join(str(v.formula1) for v in lists)
    for line in sheet.LINE_CHOICES:
        assert line in said, line
    for kind in sheet.KIND_CHOICES:
        assert kind in said, kind


def test_the_dropdown_reaches_rows_nobody_has_added_yet():
    """The point of a template is the rows somebody is about to type."""
    page = load_workbook(io.BytesIO(sheet.write([], joints=[])))[sheet.SHEET]
    spans = ' '.join(str(v.sqref)
                     for v in page.data_validations.dataValidation)
    assert 'B2:B500' in spans or 'B2:B' in spans
    assert any(int(str(v.sqref).split(':B')[-1]) >= 400
               for v in page.data_validations.dataValidation
               if ':B' in str(v.sqref))


def test_clicking_a_cell_says_what_goes_in_it():
    """Rather than sending somebody to the About sheet to find out."""
    page = load_workbook(io.BytesIO(sheet.write(ROWS)))[sheet.SHEET]
    prompts = {v.promptTitle: (v.prompt or '')
               for v in page.data_validations.dataValidation if v.promptTitle}
    assert 'AMS-001-MW.scn' in prompts['Path'], 'with an example'
    assert 'blank' in prompts['Line']
    assert 'blank' in prompts['Joint']
    assert 'Nothing to fill in' in prompts['Kind']


def test_a_size_has_to_be_a_number_of_bytes():
    page = load_workbook(io.BytesIO(sheet.write(ROWS)))[sheet.SHEET]
    whole = [v for v in page.data_validations.dataValidation
             if v.type == 'whole']
    assert whole, 'the size column is checked'
    assert 'F2' in str(whole[0].sqref)


def test_a_line_label_becomes_the_codes_a_correction_uses():
    assert sheet.as_line('Main Tube') == ('MW', '')
    assert sheet.as_line('kill line') == ('KL', '')
    assert sheet.as_line('Girth weld BOX') == ('GW', 'BOX')
    assert sheet.as_line('Girth weld') == ('GW', '')


def test_something_typed_over_the_dropdown_is_not_guessed_at():
    """
    Acting on half of what somebody meant is worse than telling them it was
    not understood.
    """
    assert sheet.as_line('main tubes') is None
    assert sheet.as_line('') is None
    assert sheet.as_line(None) is None


def test_the_joint_and_line_come_back_for_the_caller_to_judge():
    """
    Not applied here: the caller compares them with what the path itself says
    and keeps only the disagreements.
    """
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    page = book[sheet.SHEET]
    page['A2'] = 'AMS-999'
    page['B2'] = 'Kill Line'
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    said = got.said['P/01022026/AMS-001/AMS-001-MW.scn']
    assert said == {'joint': 'AMS-999', 'line': 'Kill Line'}


def test_a_joint_written_once_carries_down_the_rows_below_it():
    """As it reads on the sheet, where blank means the same as above."""
    rows = grid.file_rows([placed(['AMS-001-MW.scn', 'AMS-001-MW.csv',
                                   'AMS-001-BR.scn'])])
    book = load_workbook(io.BytesIO(sheet.write(rows)))
    book[sheet.SHEET]['A2'] = 'AMS-777'          # written once, on row one
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert [v['joint'] for v in got.said.values()] == ['AMS-777'] * 3


def test_a_line_typed_over_the_dropdown_is_reported():
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    book[sheet.SHEET]['B2'] = 'the big one'
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    assert got.ok, 'the paths still read'
    assert got.odd_lines == ['the big one']


def test_a_line_does_not_carry_down_to_the_row_below():
    """
    It reads the same way on the page as the joint does, but carrying it down
    here turned a kill line scan into a girth weld: the row above said "Girth
    weld BOX" and the row below said nothing, which means it has nothing to
    say rather than the same thing again.
    """
    rows = grid.file_rows([placed(['AMS-001-MW.scn', 'AMS-001-KL.scn'])])
    book = load_workbook(io.BytesIO(sheet.write(rows)))
    page = book[sheet.SHEET]
    page['B2'] = 'Girth weld BOX'      # said of the first row only
    page['B3'] = None
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue())
    lines = {k.rsplit('/', 1)[-1]: v['line'] for k, v in got.said.items()}
    assert lines == {'AMS-001-MW.scn': 'Girth weld BOX',
                     'AMS-001-KL.scn': ''}


def test_an_unmodified_export_loses_nothing_by_that():
    """
    Its lines agree with their own paths, so they are never corrections
    either way and carrying them down would change nothing.
    """
    rows = grid.file_rows([placed(
        [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')])])
    got = sheet.read(sheet.write(rows))
    assert got.ok and got.count == 8
    # Every row's line is either what the export wrote or blank, and both
    # agree with the path.
    for path, said in got.said.items():
        if said['line']:
            assert sheet.as_line(said['line']) is not None
