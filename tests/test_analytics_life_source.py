"""
The Life view opens the assessment its figure came from.

Not the newest one. `_life_source` walks back to the newest assessment that
measured any remaining life, because an assessment that measured none is
silent rather than authoritative -- so a joint whose latest examination
scanned nothing shows an earlier year's figures. The click opened the
newest regardless, which then showed a record with no mention of the number
that had been clicked.
"""

import asyncio
import re
from datetime import datetime
from types import SimpleNamespace

from domain.assessment import Anomaly, Assessment
from features.analytics import workflow
from features.analytics.riser_facts import life_source
from page_tree import drawn


class Joint:
    riser_id = 'r1'


NEWER, OLDER = datetime(2026, 6, 1), datetime(2023, 4, 1)


def a_record(rid: str, when: datetime) -> workflow.Record:
    return workflow.Record(kind=workflow.ASSESSMENTS, record_id=rid,
                           state='CONFIRMED', started=when, riser_id='r1')


def an_assessment(when: datetime, life) -> Assessment:
    return Assessment(id=f'x{when:%Y}', assessed_date=when,
                      anomalies=[Anomaly(part='Choke Line', box=3, pin=3,
                                         remaining_life=life)])


def test_the_figure_and_the_record_come_from_the_same_assessment():
    """
    The newest measured nothing, so the drawing shows the older one's seven
    years -- and the click has to open the older one.
    """
    state = {
        'records': [a_record('a2', NEWER), a_record('a1', OLDER)],
        'proto_assess': {'r1': an_assessment(NEWER, None)},
        'proto_detail': {'a1': an_assessment(OLDER, 7.0)},
    }
    held, record = life_source(state, Joint())
    assert held.anomalies[0].remaining_life == 7.0
    assert record.record_id == 'a1', 'the one that measured it'
    assert record.started == OLDER


def test_where_the_newest_measured_one_it_is_the_newest():
    state = {
        'records': [a_record('a2', NEWER), a_record('a1', OLDER)],
        'proto_assess': {'r1': an_assessment(NEWER, 4.0)},
        'proto_detail': {'a1': an_assessment(OLDER, 7.0)},
    }
    held, record = life_source(state, Joint())
    assert held.anomalies[0].remaining_life == 4.0
    assert record.record_id == 'a2'


def test_no_assessment_measured_a_life_at_all():
    state = {
        'records': [a_record('a2', NEWER)],
        'proto_assess': {'r1': an_assessment(NEWER, None)},
    }
    assert life_source(state, Joint()) == (None, None)


def test_nothing_read_yet():
    assert life_source({}, Joint()) == (None, None)


def clicked_on_life(state, monkeypatch):
    """Click a line on the drawing's Life view; return the record opened."""
    from features.analytics.workspace import fleet
    opened = []

    async def show_record(_state, record, part='', end=''):
        opened.append((record, part, end))

    monkeypatch.setattr(fleet, 'show_record', show_record)
    rig = SimpleNamespace(joints=[Joint()])
    state.update({'rigs': [rig], 'ws_picked': 'r1', 'proto_side': 'life'})
    asyncio.run(fleet._open_part(state, 'Choke Line'))
    assert len(opened) == 1
    return opened[0]


def test_the_life_click_takes_the_record_the_figure_came_from(monkeypatch):
    record, part, end = clicked_on_life({
        'records': [a_record('a2', NEWER), a_record('a1', OLDER)],
        'proto_assess': {'r1': an_assessment(NEWER, None)},
        'proto_detail': {'a1': an_assessment(OLDER, 7.0)},
    }, monkeypatch)
    assert record.record_id == 'a1', 'not the newest, the one that measured it'
    assert (part, end) == ('Choke Line', '')


def test_with_no_life_measured_the_click_opens_the_newest(monkeypatch):
    """The newest is the starting point; the life source only overrides it."""
    record, _part, _end = clicked_on_life({
        'records': [a_record('a2', NEWER), a_record('a1', OLDER)],
        'proto_assess': {'r1': an_assessment(NEWER, None)},
    }, monkeypatch)
    assert record.record_id == 'a2'


def test_a_joint_is_found_on_the_rack_by_its_riser_id():
    from features.analytics.workspace import fleet

    class Rig:
        def __init__(self, joints):
            self.joints = joints

    class One:
        def __init__(self, rid):
            self.riser_id = rid

    wanted = One('r2')
    state = {'rigs': [Rig([One('r1')]), Rig([wanted])]}
    assert fleet._joint_of(state, 'r2') is wanted
    assert fleet._joint_of(state, 'nobody') is None
    assert fleet._joint_of({}, 'r1') is None


# -- and it lands on the row ----------------------------------------------------

def test_an_assessment_is_still_scrolled_to_the_row_that_was_clicked(
        monkeypatch):
    """
    When the inspection form took over its own scrolling, this call went
    with it -- and the Life view then opened the right assessment at the
    top of it. An assessment is one page of tables whose row names are
    unique on it, so it is scrolled from here.
    """
    from features.analytics import record_view
    done = []
    monkeypatch.setattr(record_view, 'record_window',
                        lambda _state, record, open_at=None:
                        done.append(('window', record.record_id, open_at)))
    monkeypatch.setattr(record_view, '_scroll_to_part',
                        lambda name: done.append(('scroll', name)))
    assessment = a_record('a1', OLDER)
    state = {'proto_detail': {'a1': an_assessment(OLDER, 7.0)}}
    asyncio.run(record_view.show_record(state, assessment, part='Choke Line'))
    assert done == [('window', 'a1', ('Choke Line', '')),
                    ('scroll', 'Choke Line')], 'drawn, then scrolled'

    # An inspection scrolls itself, from inside the form.
    done.clear()
    inspection = workflow.Record(kind=workflow.INSPECTIONS, record_id='i1',
                                 state='CONFIRMED', started=OLDER,
                                 riser_id='r1')
    state['proto_detail']['i1'] = 'failed: not read'
    asyncio.run(record_view.show_record(state, inspection, part='Choke Line',
                                        end='box'))
    assert done == [('window', 'i1', ('Choke Line', 'box'))]


def test_the_drawings_part_names_are_the_anchors_the_tables_write():
    """
    The drawing sends a part's name; the assessment's table writes the same
    name as its row id. One goes wrong and the scroll silently finds
    nothing.
    """
    from features.analytics.joint_icon import AUX_LINES
    from ui.inspection_form import part_anchor
    for _label, part, _bore, _angle in AUX_LINES:
        assert part_anchor(part).startswith('rec-part-')
    assert part_anchor('Choke Line') == 'rec-part-choke-line'
    assert part_anchor('Hydraulic Line 1') == 'rec-part-hydraulic-line-1'
    assert part_anchor('Main Tube') == 'rec-part-main-tube'
    # The table writes it with the name alone, as it always did.
    from features.analytics import record_view
    held = Assessment(id='x', anomalies=[
        Anomaly(part=part, box=3, pin=3, remaining_life=5.0)
        for _label, part, _bore, _angle in AUX_LINES])
    made = drawn(lambda: record_view._elements_table(held))
    rows = set(re.findall(r'<tr id="([^"]+)"', made.markup()))
    assert rows == {part_anchor(part) for _l, part, _b, _a in AUX_LINES}


def test_a_table_row_can_show_the_mark_at_all():
    """
    A row paints nothing of its own, so the mark goes on its cells.

    The scroll marks whatever it found with a class, and the found thing is
    a table row here; the stylesheet has to carry a rule for that class on
    a row's cells. A contract between the script and the sheet.
    """
    from features.analytics import record_view
    from ui import inspection_form
    made = drawn(lambda: record_view._scroll_to_part('Choke Line'))
    assert len(made.ran) == 1
    assert "'rec-part-came-for'" in made.ran[0]
    assert "'rec-part-choke-line'" in made.ran[0]
    assert re.search(r'tr\.rec-part-came-for\s+td\s*[,{]', inspection_form.CSS)
