"""
The Report Builder page's decisions, apart from its drawing.

What can be tested without a browser is what the page decides: which
reports a search leaves, where a column moves, what each step does to the
definition, what a column says it will hold before there is anything in it,
the ghost of the file's shape, and which sheets the file will have.
"""
import pytest

from domain.reporting import Attach, Expand, Narrow, Report, Row
from features.reports import page, rules, saved


def a_report(**changes):
    base = dict(name='x', spine='risers',
                columns=('risers.joint_number', 'risers.serial_number'))
    base.update(changes)
    return Report(**base)


# -- the library ----------------------------------------------------------

def test_a_search_finds_a_report_by_its_name():
    found = page.shown(saved.BUILT_IN, 'remaining')
    assert [r.name for r in found] == ['Latest remaining life per line']


def test_a_search_finds_a_report_by_what_it_does():
    """Somebody looking for "assessment" means the reports about them."""
    found = page.shown(saved.BUILT_IN, 'assessment')
    names = {r.name for r in found}
    assert 'Latest confirmed assessment' in names
    assert 'Latest remaining life per line' in names
    assert 'Major assessments this year' in names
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


# -- what each step does to the definition --------------------------------

def test_linking_a_record_brings_its_columns_with_it():
    made = page.linked(a_report(), 'assessments')
    link = made.link('assessments')
    assert link.on == 'riser_id' and link.by == 'assessed_date'
    assert 'assessments.assessed_date' in made.columns


def test_a_riser_can_carry_its_assessment_and_its_inspections():
    """Linking one no longer rules out the other."""
    made = page.linked(page.linked(a_report(), 'inspections'), 'assessments')
    assert [link.source for link in made.links] == ['inspections',
                                                    'assessments']
    assert not rules.run_blockers(made, 1)


def test_unlinking_keeps_the_columns_so_they_can_be_flagged():
    """Removing them unasked loses somebody's choices without a word."""
    gone = page.unlinked(page.linked(a_report(), 'assessments'),
                         'assessments')
    assert gone.links == ()
    assert 'assessments.assessed_date' in gone.columns
    assert 'assessments.assessed_date' in rules.column_problems(gone)


def test_relinking_swaps_the_record_in_its_place():
    report = page.linked(page.linked(a_report(), 'assessments'),
                         'inspections')
    report = page.reduced(report, 'assessments', 'count')
    swapped = page.relinked(report, 'inspections', 'assessments')
    assert swapped == report, 'already linked: nothing to swap to'
    alone = page.relinked(page.linked(a_report(), 'assessments'),
                          'assessments', 'inspections')
    assert [link.source for link in alone.links] == ['inspections']


def test_whether_there_is_any_brings_its_own_column():
    made = page.reduced(page.linked(a_report(), 'inspections'),
                        'inspections', 'exists')
    assert made.link('inspections').reduce == 'exists'
    assert 'inspections.found' in made.columns


def test_splitting_by_line_keeps_every_line_main_tube_first():
    """No filter of its own: a hydraulic line with nothing on it, and a
    joint never given a remaining life, are part of the answer."""
    made = page.split(page.linked(a_report(), 'assessments'), 'anomalies')
    assert made.expand.over == 'anomalies'
    assert made.expand.order[0] == 'Main Tube'
    assert len(made.expand.order) == 6
    assert made.expand.where == ()
    assert {'lines.part', 'lines.remaining_life'} <= set(made.columns)


def test_a_condition_is_added_replaced_and_removed_in_its_place():
    report = page.linked(page.linked(a_report(), 'assessments'),
                         'inspections')
    place = rules.on_link('assessments')
    first = Narrow('status_name', among=('CONFIRMED',))
    second = Narrow('assessed_date', year=0)
    report = page.with_rule(report, place, None, first)
    report = page.with_rule(report, place, None, second)
    assert report.link('assessments').where == (first, second)
    other = Narrow('status_name', among=('PENDING',))
    report = page.with_rule(report, place, 0, other)
    assert report.link('assessments').where == (other, second)
    report = page.without_rule(report, place, 0)
    assert report.link('assessments').where == (second,)
    assert report.where == () and report.link('inspections').where == ()


def test_a_new_report_runs_as_it_stands():
    for option in rules.spine_options():
        made = page.starting(option.value, 'n')
        assert made.columns
        assert not rules.column_problems(made)


# -- what a column says before there is anything in it --------------------

def test_an_empty_column_says_where_its_values_will_come_from():
    report = a_report(
        links=(Attach('assessments', on='riser_id'),),
        expand=Expand(over='anomalies'),
        columns=('risers.joint_number', 'assessments.assessor',
                 'lines.remaining_life', 'assessments.found'))
    assert page.where_from(report, 'risers.joint_number') == 'from the riser'
    assert page.where_from(report, 'assessments.assessor') == \
        'from the assessment'
    assert page.where_from(report, 'lines.remaining_life') == 'per line'
    assert page.where_from(report, 'assessments.found') == 'yes or no'
    assert page.where_from(report, 'nonsense') == ''


# -- the ghost of the file ------------------------------------------------

def test_the_ghost_shows_a_joint_split_into_its_lines_and_one_with_none():
    report = page.split(page.linked(a_report(), 'assessments'), 'anomalies')
    rows = page.ghost(report)
    lines = [r['cells']['lines.part'] for r in rows if r['block'] == 0]
    assert lines == ['Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost',
                     'Hydraulic Line 1', 'Hydraulic Line 2']
    gap = [r for r in rows if r['block'] == 1]
    assert len(gap) == 1 and 'stays' in gap[0]['gap']
    assert gap[0]['cells']['lines.part'] is None


def test_the_ghost_leaves_out_the_gap_when_those_rows_are_dropped():
    report = page.required(page.linked(a_report(), 'assessments'),
                           'assessments', True)
    assert not [r for r in page.ghost(report) if r['gap']]


def test_merged_cells_cover_a_block_and_are_drawn_once():
    rows = [{'block': 0}, {'block': 0}, {'block': 0}, {'block': 1},
            {'block': 2}, {'block': 2}]
    assert page.spans(rows) == [3, 0, 0, 1, 2, 0]


def test_rows_split_from_one_record_share_a_block():
    joint, other, assessment = object(), object(), object()
    rows = [Row(joint, {'assessments': assessment}, 'Main Tube'),
            Row(joint, {'assessments': assessment}, 'Kill Line'), Row(other)]
    assert page.blocks_of(rows) == [0, 0, 1]


def test_only_columns_off_the_record_are_merged_down_a_split():
    report = page.split(page.linked(a_report(), 'assessments'), 'anomalies')
    merged = page.merged_titles(report)
    assert 'Joint Number' in merged and 'Assessed Date' in merged
    assert 'Line' not in merged and 'Remaining Life (yrs)' not in merged
    assert page.merged_titles(a_report()) == []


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


def test_without_a_rig_column_the_file_is_one_sheet():
    assert page.workbook_sheets(['A', 'B'], has_rig=False, name='Mine') == \
        ['Summary', 'Mine']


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
    assert page.said(7.0) == '7'


def test_the_gaps_counted_are_records_with_nothing_attached():
    report = page.linked(page.linked(a_report(), 'assessments'),
                         'inspections')
    joint, other = object(), object()
    rows = [Row(joint, {'assessments': 'a'},
                matches={'assessments': 1, 'inspections': 0}),
            Row(other, {}, matches={'assessments': 0, 'inspections': 0})]
    assert page.gaps_in(report, rows) == {'assessments': 1, 'inspections': 2}
    assert page.gaps_in(a_report(), rows) == {}


def test_a_dragged_column_lands_before_or_after_the_one_it_is_dropped_on():
    cols = ('a', 'b', 'c', 'd')
    assert page.placed(cols, 'a', 'c', after=False) == ('b', 'a', 'c', 'd')
    assert page.placed(cols, 'a', 'c', after=True) == ('b', 'c', 'a', 'd')
    assert page.placed(cols, 'd', 'a', after=False) == ('d', 'a', 'b', 'c')
    assert page.placed(cols, 'b', 'b', after=True) == cols
    assert page.placed(cols, 'z', 'a', after=True) == cols


# -- the tour ---------------------------------------------------------------

@pytest.mark.parametrize('own', [False, True],
                         ids=['a-template-open', 'one-of-your-own-open'])
def test_the_tour_lights_what_the_page_draws(own, tmp_path, monkeypatch):
    from features.reports import tour
    from page_tree import drawn_page
    from tour_check import found, missing
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    if own:
        saved.keep_new(a_report(name='Monthly'))
    made = drawn_page(monkeypatch, page, page.create_reports_page)
    assert missing(made, tour.STEPS) == []
    # Said to be absent on reports with nothing to split, but drawn on
    # these, both risers: a renamed anchor is caught here all the same.
    split = next(s for s in tour.STEPS if s.title == 'Split rows')
    assert found(made, split.target)


def test_the_tour_examples_are_drawn_by_the_page_code():
    """The condition dialog, the column chooser and a run's results."""
    from features.reports import tour
    samples = {s.title: s.sample_html() for s in tour.STEPS if s.sample}
    assert len(samples) == 4
    assert 'Only assessments where' in samples['Making a condition']
    columns = samples['Add a column']
    assert 'Joint Number' in columns and 'Link an inspection first.' in columns
    rows = samples['Check the rows']
    assert 'DAQ-014' in rows and '03-Feb-26' in rows
    assert samples['How the run went, and the file'] == rows


def test_what_a_run_leaves_is_drawn_where_the_spreadsheet_is():
    """
    In the page, over the shape of the file: the status card and the
    spreadsheet with its tabs, each lit by its own step. The dialog and the
    menu only ever open as such, so theirs stay in the card.
    """
    import re
    from features.reports import tour
    placed = {s.title: s.sample_at for s in tour.STEPS if s.sample}
    assert placed == {'Making a condition': '', 'Add a column': '',
                      'How the run went, and the file': tour.RESULTS,
                      'Check the rows': tour.RESULTS}
    html = tour._result()
    assert '<section class="rp-card rp-status ok">' in html
    assert 'data-tour="rp-sheet"' in html and 'class="rp-tabs"' in html
    # The page's drag script finds columns and grips by these, by key.
    assert 'data-rp-col' not in html and 'data-rp-grip' not in html
    # Nothing in it is reached from the keyboard.
    tags = re.findall(r'<(?:button|[^>]*tabindex)[^>]*>', html)
    assert tags and all('tabindex="-1"' in t for t in tags)
