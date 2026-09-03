"""
The filing table out to a workbook and back.

A spreadsheet is a thing anybody can type anything into, so most of what is
here is about what an import refuses to take: only two columns are read, and
a row naming a joint the campaign does not have is reported rather than
guessed at.
"""

import io

from openpyxl import load_workbook

from features.ndt import sheet

ROWS = [
    {'joint': 'AMS-001', 'number': '026', 'rig': 'Deepwater Aquila',
     'files': 8, 'owed': '', 'kind': 'Major', 'when': '02 Dec 2024',
     'status': 'Confirmed', 'in_ndt': 'empty', 'send': True,
     'inspection_id': 'i-1'},
    {'joint': 'AMS-002', 'number': '027', 'rig': 'Deepwater Aquila',
     'files': 1, 'owed': '4 lines owed', 'kind': 'Ad hoc',
     'when': '01 Jan 2025', 'status': 'Draft', 'in_ndt': '2', 'send': False,
     'inspection_id': 'i-2'},
]


def book_of(rows=ROWS):
    return load_workbook(io.BytesIO(sheet.write(rows)), data_only=True)


# -- out -------------------------------------------------------------------

def test_the_table_goes_out_as_it_stands():
    """
    An export that quietly holds more than the page did is worse than none:
    the two stop agreeing and nobody can say which is right.
    """
    page = book_of()[sheet.SHEET]
    values = [[c for c in line] for line in page.iter_rows(values_only=True)]
    assert values[0][0] == 'Joint'
    assert [r[0] for r in values[1:]] == ['AMS-001', 'AMS-002']
    assert values[1][3] == 8, 'the file count, as a number not a string'


def test_the_two_columns_that_are_read_back_are_written_plainly():
    page = book_of()[sheet.SHEET]
    headings = [c for c in next(page.iter_rows(values_only=True))]
    assert headings[-2:] == ['Send', 'Inspection id']
    # Ticked shows as yes, unticked as nothing rather than "no": a person
    # scanning the column wants the ones to do, not a column of noes.
    assert page['J2'].value == 'yes'
    assert page['J3'].value in (None, '')


def test_the_ignored_columns_are_shaded_so_it_shows():
    """Somebody opening this can see which two the tool will listen to."""
    page = book_of()[sheet.SHEET]
    assert page['A2'].fill.fgColor.rgb.endswith('F2F4F7')
    assert not page['J2'].fill.fgColor.rgb.endswith('F2F4F7')


def test_a_file_found_in_three_months_explains_itself():
    book = book_of()
    assert 'About' in book.sheetnames
    said = ' '.join(str(c.value or '')
                    for line in book['About'].iter_rows() for c in line)
    assert 'Send' in said and 'Inspection id' in said
    assert 'ignored on import' in said


# -- and back --------------------------------------------------------------

def test_a_round_trip_keeps_the_decisions():
    got = sheet.read(sheet.write(ROWS), {'AMS-001', 'AMS-002'})
    assert got.ok
    assert got.ticked == {'AMS-001'}
    assert got.picks == {'AMS-001': 'i-1', 'AMS-002': 'i-2'}
    assert got.strangers == []


def test_only_the_two_columns_are_read():
    """
    Everything else in the file is Merit's answer or the campaign's, and a
    number typed over it in Excel would be a fact invented in a spreadsheet.
    """
    meddled = [dict(ROWS[0], files=999, owed='nonsense', in_ndt='40',
                    kind='Annual', rig='somewhere else')]
    got = sheet.read(sheet.write(meddled), {'AMS-001'})
    assert got.ok
    # Nothing on the Read carries any of it.
    assert vars(got).keys() == {'picks', 'ticked', 'strangers', 'trouble'}
    assert got.picks == {'AMS-001': 'i-1'}


def test_a_joint_the_campaign_does_not_have_is_reported_not_guessed_at():
    """
    A mistyped key that silently matches nothing is how an import appears to
    work and does nothing at all.
    """
    got = sheet.read(sheet.write(ROWS), {'AMS-001'})
    assert got.ok
    assert got.strangers == ['AMS-002']
    assert 'AMS-002' not in got.picks


def test_the_ways_a_person_writes_yes():
    for said in ('yes', 'Y', 'x', '1', 'TRUE', ' send '):
        rows = [dict(ROWS[0], send=False)]
        blob = sheet.write(rows)
        book = load_workbook(io.BytesIO(blob))
        book[sheet.SHEET]['J2'] = said
        out = io.BytesIO()
        book.save(out)
        got = sheet.read(out.getvalue(), {'AMS-001'})
        assert got.ticked == {'AMS-001'}, said


def test_anything_else_means_no():
    for said in ('no', 'n', '0', '', 'later', 'maybe'):
        rows = [dict(ROWS[0], send=False)]
        book = load_workbook(io.BytesIO(sheet.write(rows)))
        book[sheet.SHEET]['J2'] = said
        out = io.BytesIO()
        book.save(out)
        assert sheet.read(out.getvalue(), {'AMS-001'}).ticked == set(), said


def test_the_columns_are_found_by_name_not_by_position():
    """A spreadsheet that has been through a meeting has had columns moved."""
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    page = book[sheet.SHEET]
    page.insert_cols(1)
    page['A1'] = 'Somebody added this'
    page['A2'] = 'a note'
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue(), {'AMS-001', 'AMS-002'})
    assert got.ok
    assert got.ticked == {'AMS-001'}


def test_a_blank_inspection_id_keeps_what_was_there():
    """
    A blank cell means "I did not touch this" far more often than it means
    "send this nowhere".
    """
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    book[sheet.SHEET]['K2'] = None
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue(), {'AMS-001', 'AMS-002'})
    assert 'AMS-001' not in got.picks, 'nothing said, so nothing changed'
    assert got.picks == {'AMS-002': 'i-2'}


def test_a_row_with_no_joint_is_skipped():
    book = load_workbook(io.BytesIO(sheet.write(ROWS)))
    page = book[sheet.SHEET]
    page.append([None, None, None, None, None, None, None, None, None,
                 'yes', 'i-9'])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue(), {'AMS-001', 'AMS-002'})
    assert got.ok
    assert 'i-9' not in got.picks.values()


# -- what it refuses -------------------------------------------------------

def test_something_that_is_not_a_workbook_says_so():
    got = sheet.read(b'this is not a spreadsheet', {'AMS-001'})
    assert not got.ok
    assert 'could not be opened' in got.trouble
    assert got.picks == {} and got.ticked == set()


def test_a_workbook_with_no_joint_column_says_so():
    from openpyxl import Workbook
    book = Workbook()
    book.active.title = sheet.SHEET
    book.active.append(['Something', 'Else'])
    book.active.append(['a', 'b'])
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue(), {'AMS-001'})
    assert not got.ok
    assert 'no "Joint" column' in got.trouble


def test_an_empty_workbook_says_so():
    from openpyxl import Workbook
    book = Workbook()
    book.active.title = sheet.SHEET
    out = io.BytesIO()
    book.save(out)
    got = sheet.read(out.getvalue(), {'AMS-001'})
    assert not got.ok
    assert 'empty' in got.trouble


def test_nothing_in_a_joint_id_can_break_the_workbook():
    """The ids come off a disk somebody else filled."""
    rows = [dict(ROWS[0], joint='=1+1', number='<script>')]
    got = sheet.read(sheet.write(rows), {'=1+1'})
    assert got.ok
    assert got.picks == {'=1+1': 'i-1'}
