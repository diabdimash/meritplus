"""
The Report Builder page's decisions, apart from its drawing.

The page is a sentence that is its own control and a spreadsheet header row
that is its own column list. What can be tested without a browser is what
it decides: which reports a search leaves, where a column moves, whether a
split means anything, what a column says it will hold before there is
anything in it, and which sheets the file will have.
"""
import pytest

from domain.reporting import Attach, Expand, Report
from features.reports import page, saved


def a_report(**changes):
    base = dict(name='x', spine='risers',
                columns=('spine.joint_number', 'spine.serial_number'))
    base.update(changes)
    return Report(**base)


# -- the shelf ------------------------------------------------------------

def test_a_search_finds_a_report_by_its_name():
    found = page.shown(saved.BUILT_IN, 'remaining')
    assert [r.name for r in found] == ['Remaining life by line']


def test_a_search_finds_a_report_by_what_it_does():
    """Somebody looking for "assessment" means the reports about them."""
    found = page.shown(saved.BUILT_IN, 'assessment')
    names = {r.name for r in found}
    assert 'Latest confirmed assessment' in names
    assert 'Remaining life by line' in names
    assert 'Risers inspected this year' not in names


def test_no_search_shows_everything():
    assert page.shown(saved.BUILT_IN, '   ') == list(saved.BUILT_IN)


# -- moving a column ------------------------------------------------------

COLS = ('a', 'b', 'c')


@pytest.mark.parametrize('key, step, expected', [
    ('b', -1, ('b', 'a', 'c')),
    ('b', 1, ('a', 'c', 'b')),
    ('a', -1, ('a', 'b', 'c')),      # already first
    ('c', 1, ('a', 'b', 'c')),       # already last
    ('z', 1, ('a', 'b', 'c')),       # not there
])
def test_a_column_moves_one_place_and_no_further(key, step, expected):
    assert page.moved(COLS, key, step) == expected


# -- whether a split means anything ---------------------------------------

def test_a_riser_report_can_split_only_with_an_assessment_attached():
    """
    The lines are on an assessment. A riser with inspections attached would
    have nothing to split, and every row would stay one row.
    """
    assert not page.can_split(a_report())
    assert not page.can_split(a_report(
        attach=Attach('inspections', on='riser.id')))
    assert page.can_split(a_report(
        attach=Attach('assessments', on='riser_id')))


def test_an_assessment_report_can_always_split():
    assert page.can_split(a_report(spine='assessments', columns=()))


# -- what a column says before there is anything in it --------------------

def test_an_empty_column_says_where_its_values_will_come_from():
    """
    The preview row before a run. It is what tells somebody that adding
    Assessor gives one per row and adding Remaining Life gives four.
    """
    report = a_report(
        attach=Attach('assessments', on='riser_id'),
        expand=Expand(over='anomalies'),
        columns=('spine.joint_number', 'attached.assessor',
                 'part.remaining_life', 'match.exists'))
    assert page.where_from(report, 'spine.joint_number') == 'from the riser'
    assert page.where_from(report, 'attached.assessor') == 'from the assessment'
    assert page.where_from(report, 'part.remaining_life') == 'per line'
    assert page.where_from(report, 'match.exists') == 'yes or no'
    assert page.where_from(report, 'nonsense') == ''


# -- the file's sheets ----------------------------------------------------

@pytest.mark.parametrize('rigs, expected', [
    ([], ['Summary', 'one per rig', 'All Rigs']),
    (['Tidal Action'], ['Summary', 'Tidal Action']),
    (['Tidal Action', 'Deepwater Aquila'],
     ['Summary', 'Tidal Action', 'Deepwater Aquila', 'All Rigs']),
])
def test_the_sheets_drawn_are_the_sheets_the_file_will_have(rigs, expected):
    """The same rule as sheet.write, so the strip never promises a tab the
    workbook does not have."""
    assert page.workbook_sheets(rigs) == expected


def test_the_strip_agrees_with_the_workbook_it_describes():
    import io
    from openpyxl import load_workbook
    from features.reports import sheet
    for rigs in (['A'], ['A', 'B']):
        rows = [{'Rig': rig, 'Joint Number': 'J'} for rig in rigs]
        book = load_workbook(io.BytesIO(sheet.write('x', ['Rig', 'Joint Number'],
                                                    rows)))
        assert book.sheetnames == page.workbook_sheets(rigs)


# -- a cell in the preview ------------------------------------------------

def test_a_preview_cell_reads_as_the_workbook_will():
    from datetime import datetime
    assert page.said(datetime(2026, 2, 14, 7, 0)) == '14-Feb-26'
    assert page.said(True) == 'Yes'
    assert page.said(None) == ''
    assert page.said(6.4) == '6.4'


# -- what the + offers ----------------------------------------------------

def test_the_match_columns_are_only_offered_when_something_is_attached():
    """Found and How Many count what attached; with nothing, they are noise."""
    keys = {k for k, _ in page._offered(a_report())}
    assert 'match.exists' not in keys
    keys = {k for k, _ in page._offered(a_report(
        attach=Attach('inspections', on='riser.id')))}
    assert 'match.exists' in keys
