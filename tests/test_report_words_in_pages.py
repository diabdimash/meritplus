"""
Words nobody here wrote, on the page and in the sheet's headers.

A report's name is somebody's typing and a condition's value is Merit's;
both end up in the attributes of the elements that show them. NiceGUI
parses a props string -- backslashes as escapes -- so a name with "\\N" in
it stopped the list of reports drawing for everybody. And the headers of a
report must be its own: twenty-odd titles are shared between records, and
two columns under one title were one value written twice.
"""
from datetime import datetime

import pytest
from nicegui import ui
from nicegui.client import Client
from nicegui.page import page as a_page

from domain import reporting
from domain.assessment import Assessment
from domain.model import Inspection, Riser
from domain.recorded import as_number
from domain.report_fields import FIELDS
from domain.reporting import Narrow, Report
from features.reports import page, saved

AWKWARD = ['Rigs \\N and more', 'Ends in a backslash \\', 'Quote " here',
           "Apostrophe ' here", 'Brace {x} and \\x41']


def drawn(draw):
    """Every element `draw` makes, in a client of its own, nothing served."""
    client = Client(a_page(''), request=None)
    with client:
        with ui.element('div'):
            draw()
    return list(client.elements.values())


def labels(elements):
    return [e.props.get('aria-label') for e in elements
            if e.props.get('aria-label')]


@pytest.mark.parametrize('name', AWKWARD)
def test_the_list_draws_a_report_whatever_it_is_called(name):
    report = Report(name, 'risers', ('risers.joint_number',), id='x')
    state = {'chosen': None, 'view': 'edit'}
    made = drawn(lambda: page._library_item(state, report))
    assert f'Actions for {name}' in labels(made), 'the name exactly'
    assert any(e.props.get('title') == reporting_sentence(report)
               for e in made)


def reporting_sentence(report):
    from features.reports import wording
    return wording.sentence(report)


@pytest.mark.parametrize('name', AWKWARD)
def test_a_template_copy_button_says_its_name_exactly(name):
    report = Report(name, 'risers', ('risers.joint_number',))
    state = {'chosen': None, 'view': 'edit'}
    original = saved.is_built_in
    saved.is_built_in = lambda _: True
    try:
        made = drawn(lambda: page._library_item(state, report))
    finally:
        saved.is_built_in = original
    assert f'Copy {name} to make it yours' in labels(made)


def test_a_condition_on_a_merit_value_with_a_backslash_draws():
    report = Report('x', 'assessments', ('assessments.assessor',),
                    where=(Narrow('assessor', contains='C:\\N\\'),))
    state = {'chosen': report, 'view': 'edit', 'dialogs': None}
    made = drawn(lambda: page._condition_chip(
        state, report, page.ON_ROWS, 0, report.where[0], '', False))
    assert any('C:\\N\\' in said for said in labels(made))


def test_a_token_and_a_remove_button_take_any_words():
    def draw():
        page._token('Odd \\N', [], '', lambda _: None, 'What', False)
        page._remove_button('Remove \\', lambda: None)
    said = labels(drawn(draw))
    assert 'What: Odd \\N. Change' in said and 'Remove \\' in said


# -- headers of one report are its own ----------------------------------------

def test_two_records_with_one_field_title_keep_their_own_values():
    """An assessment's Inspection Type showed the inspection's."""
    report = page.linked(saved.copy_of(saved.BUILT_IN[2], set()),
                         'inspections')
    riser = Riser(id='r1', joint_number='12', site_name='Rig A')
    assessment = Assessment.from_merit({
        'id': 'a1', 'riserId': 'r1', 'assessedDate': 1780000000,
        'status': {'id': 3, 'name': 'CONFIRMED'}})
    from dataclasses import replace
    assessment = replace(assessment, inspection_type='MAJOR')
    inspection = Inspection(id='i1', riser=riser, type='annual',
                            date=datetime(2026, 5, 1))
    rows = reporting.build(report, [riser], {
        'assessments': reporting.group([assessment], 'riser_id'),
        'inspections': reporting.group([inspection], 'riser.id')})
    heads = reporting.titles(report, FIELDS, rows)
    cells = reporting.cells(report, rows, FIELDS)[0]
    assert len(heads) == len(set(heads)) == len(report.columns)
    assert list(cells) == heads
    assert cells['Inspection Type (Assessment)'] == 'Major'
    assert cells['Inspection Type (Inspection)'] == 'Annual'


def test_a_title_used_once_is_left_as_it_is():
    report = Report('x', 'risers', ('risers.joint_number', 'risers.length'))
    assert reporting.titles(report, FIELDS) == ['Joint Number', 'Length']


def test_merged_columns_are_named_as_the_sheet_heads_them():
    report = Report('x', 'risers', ('risers.site_name', 'operations.rig_name',
                                    'lines.part'))
    report = page.split(page.linked(report, 'assessments'), 'anomalies')
    merged = page.merged_titles(report)
    heads = reporting.titles(report, FIELDS)
    assert set(merged) <= set(heads)


# -- numbers that are not --------------------------------------------------------

@pytest.mark.parametrize('text', ['nan', 'NaN', 'inf', '-inf', '1e400'])
def test_a_value_that_is_not_a_number_passes_no_bound(text):
    record = type('Record', (), {'x': text})()
    assert not Narrow('x', at_least=3).holds(record)
    assert not Narrow('x', at_most=3).holds(record)


def test_a_reading_of_nan_stays_the_text_merit_sent():
    assert as_number('NaN') == 'NaN'
    assert as_number('inf') == 'inf'
    assert as_number(' 6.500 ') == 6.5
