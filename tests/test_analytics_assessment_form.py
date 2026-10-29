"""
What the assessment record shows, and what it works out for itself.

An inspection is a wall of readings. An assessment is a handful of decisions,
and the first of them -- when this joint must next be looked at -- is why
anybody opens the record. Merit sends none of that ready-made: the interval is
implied by a remaining life per element, and the structure is in the field
names rather than in the JSON.
"""

import json
import pathlib
import re
from types import SimpleNamespace

import pytest

from domain.assessment import Assessment
from features.analytics import workflow, record_view
from page_tree import drawn
from ui import palette

FIXTURE = pathlib.Path('tests/fixtures/get_assessment_wrapped.json')


@pytest.fixture
def held():
    return Assessment.from_merit(
        json.loads(FIXTURE.read_text(encoding='utf-8')))


# -- the groups Merit grades as wholes -------------------------------------

def test_the_three_group_grades_are_read_and_named(held):
    """
    These were parsed away and shown nowhere, so an assessment that said the
    wall was a 4 said nothing about the wall anywhere on the page.
    """
    assert held.group_statuses == [('Wall', 4), ('Welds', 3), ('Aux lines', 4)]


def test_a_group_merit_left_empty_is_not_a_nought():
    bare = Assessment(id='x')
    assert bare.group_statuses == []


# -- the figure the interval turns on --------------------------------------

def test_the_shortest_life_on_the_joint_is_found_across_lines_and_welds(held):
    years, part = record_view._shortest_life(held)
    assert years == 2.0
    assert part == 'Main Tube'


def test_a_weld_can_be_the_shortest_life():
    subject = SimpleNamespace(
        anomalies=[SimpleNamespace(part='Choke Line', box=3, pin=3,
                                   remaining_life=12.0)],
        welds=[SimpleNamespace(name='A', condition=3, life=4.0)])
    assert record_view._shortest_life(subject) == (4.0, 'weld A')


def test_an_assessment_with_no_lives_recorded_has_no_shortest():
    subject = SimpleNamespace(
        anomalies=[SimpleNamespace(part='Choke Line', box=3, pin=3,
                                   remaining_life=None)],
        welds=[])
    assert record_view._shortest_life(subject) is None


# -- how a remaining life is drawn -----------------------------------------

def test_a_short_life_is_marked_and_a_long_one_is_not():
    """Two years or less is what drives the interval, so it is said in red."""
    assert 'short' in record_view._life_html(2.0)
    assert palette.CONDITION[5] in record_view._life_html(2.0)
    assert 'short' not in record_view._life_html(12.0)


def test_a_line_that_is_never_scanned_says_so_rather_than_showing_nothing():
    out = record_view._life_html(None)
    assert 'not scanned' in out
    assert 'unscanned' in out


def test_a_life_is_written_without_a_trailing_zero():
    assert record_view._years(12.0) == '12 yr'
    assert record_view._years(2.5) == '2.5 yr'


# -- what the blank cells mean ---------------------------------------------

def test_the_note_explains_the_blank_lives(held):
    """
    The one blank worth a word: a hydraulic line is never scanned, so an
    empty life is the record being right rather than incomplete.
    """
    note = record_view._elements_note(held)
    assert 'Hydraulic lines are never scanned' in note


def test_nothing_is_said_about_a_wall_thickness_merit_did_not_send():
    """
    This carried a second sentence saying the wall was not returned. It was
    not wanted: a reader is told what is missing and why only where the blank
    could otherwise read as an oversight.
    """
    assert 'Wall thickness' not in record_view._elements_note(held_stub())
    assert 'Wall thickness' not in record_view._elements_note(
        Assessment(id='x', thickness_condition=3, thickness_life=8.0))


def held_stub():
    return Assessment(id='x')


def test_a_wall_merit_sent_nothing_for_reads_as_not_scanned(held):
    assert not held.scanned_wall


# -- the elements, in the order they are read ------------------------------

def test_the_main_tube_leads_and_the_unscanned_lines_come_last():
    assert record_view.ELEMENT_ORDER[0] == 'Main Tube'
    assert record_view.ELEMENT_ORDER[-2:] == ('Hydraulic Line 1',
                                            'Hydraulic Line 2')


# -- the way back to the inspection ----------------------------------------

def test_a_linked_inspection_becomes_a_record_the_window_can_open(held):
    about = SimpleNamespace(riser_id='r1', joint='LGS-009', serial='s',
                            rig='Corcovado Offshore', account='Transocean')
    latest = max(held.inspections, key=lambda i: i.date)
    made = record_view._as_record(latest, about)

    assert made.kind == workflow.INSPECTIONS
    assert made.record_id == latest.id
    assert made.joint == 'LGS-009'
    assert made.rig == 'Corcovado Offshore'


def test_the_assessment_carries_more_than_one_inspection(held):
    """
    Which is why the link names the one it opens rather than calling it "the
    inspection this was based on" and picking silently.
    """
    assert len(held.inspections) > 1


# -- which inspection the assessment was decided on ------------------------

def test_the_link_goes_to_the_last_inspection_before_the_assessment(held):
    """
    Merit lists every inspection on the joint, including ones carried out
    after the assessment. Taking the most recent of those offered a link
    forward in time, to evidence the assessor could not have seen.
    """
    chosen = record_view._decided_on(held)
    assert chosen is not None
    assert chosen.date <= held.assessed_date
    assert chosen.type == 'major'
    assert chosen.date.year == 2025


def test_an_inspection_carried_out_afterwards_is_not_offered(held):
    later = max(held.inspections, key=lambda i: i.date)
    assert later.date > held.assessed_date
    assert record_view._decided_on(held) is not later


def test_no_link_where_every_inspection_postdates_the_assessment():
    from datetime import datetime
    subject = SimpleNamespace(
        assessed_date=datetime(2025, 1, 1),
        inspections=[SimpleNamespace(id='i', type='annual',
                                     date=datetime(2026, 1, 1))])
    assert record_view._decided_on(subject) is None


def test_no_link_where_merit_lists_no_inspections():
    assert record_view._decided_on(SimpleNamespace(inspections=[],
                                                 assessed_date=None)) is None


# -- what the sections and columns are called ------------------------------

def an_assessment_record():
    return workflow.Record(kind=workflow.ASSESSMENTS, record_id='a1',
                           state='CONFIRMED', started=None, riser_id='r1',
                           joint='LGS-009', serial='s', rig='Corcovado')


def assessment_page(held):
    return drawn(lambda: record_view._assessment_page(
        held, an_assessment_record()))


def test_the_group_grades_are_headed_summary_conditions(held):
    made = assessment_page(held)
    heads = [one.text for one in made.with_class('rec-block-title')]
    assert 'Summary conditions' in heads
    assert 'Status by group' not in made.text()
    groups = made.one('rec-groups')
    assert [one.text for one in made.with_class('rec-group-k', groups)] == [
        'Wall', 'Welds', 'Aux lines']


def test_the_elements_column_is_headed_component(held):
    made = assessment_page(held)
    tables = [one.content for one in made.all()
              if 'rec-table elements' in (getattr(one, 'content', '') or '')]
    heads = [re.findall(r'<th>([^<]*)</th>', one)[0] for one in tables]
    assert 'Component' in heads
    assert 'Element' not in heads


def test_the_service_history_section_is_gone(held):
    """Dropped on request: it was kept from the drawing, and not wanted."""
    assert not hasattr(record_view, '_service')
    assert 'Since the last assessment' not in assessment_page(held).text()


# -- the header both records share -----------------------------------------

def test_the_record_body_scrolls_in_one_place_only(held, monkeypatch):
    """
    Both pages make their own scrolling body. The window used to wrap the
    assessment in a second, putting a `.rec-body` inside a `.rec-body` with
    an overflow each -- so it grew two scrollbars side by side.
    """
    monkeypatch.setattr(record_view, 'photo_api', lambda: None)
    record = an_assessment_record()
    state = {'proto_detail': {record.record_id: held}}
    made = drawn(lambda: record_view.record_window(state, record))
    # The window hangs off the page's own container, not the slot it was
    # opened from, so it is looked for across the whole client.
    everything = list(made.client.elements.values())
    bodies = [one for one in everything if 'rec-body' in one.classes]
    assert len(bodies) == 1
    assert any('rec-due' in one.classes for one in bodies[0].descendants()), \
        'and it is the assessment page that is in it'
