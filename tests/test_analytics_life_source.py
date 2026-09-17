"""
The Life view opens the assessment its figure came from.

Not the newest one. `_life_source` walks back to the newest assessment that
measured any remaining life, because an assessment that measured none is
silent rather than authoritative -- so a joint whose latest examination
scanned nothing shows an earlier year's figures. The click opened the
newest regardless, which then showed a record with no mention of the number
that had been clicked.
"""

from datetime import datetime

from domain.assessment import Anomaly, Assessment
from features.analytics import workflow
from features.analytics.riser_facts import life_source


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


def test_the_life_click_takes_the_record_the_figure_came_from():
    """
    Read from the source rather than exercised: `_open_part` needs a page,
    a picked riser and a rack to resolve the joint.
    """
    import inspect
    from features.analytics.workspace import fleet
    body = inspect.getsource(fleet._open_part)
    assert 'if life:' in body
    assert '_held, from_record = life_source(state, joint)' in body
    assert 'record = from_record' in body
    assert body.index('record = _newest(') < body.index('if life:'), (
        'the newest is the starting point and the life source overrides it')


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

def test_an_assessment_is_still_scrolled_to_the_row_that_was_clicked():
    """
    When the inspection form took over its own scrolling, this call went
    with it -- and the Life view then opened the right assessment at the
    top of it. An assessment is one page of tables whose row names are
    unique on it, so it is scrolled from here.
    """
    import inspect
    from features.analytics import record_view
    body = inspect.getsource(record_view.show_record)
    assert 'if part and record.kind != workflow.INSPECTIONS:' in body
    assert '_scroll_to_part(part)' in body
    assert body.index('record_window(') < body.index('_scroll_to_part(')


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
    import inspect
    from features.analytics import record_view
    assert 'id="{part_anchor(name)}"' in inspect.getsource(
        record_view._elements)


def test_a_table_row_can_show_the_mark_at_all():
    """A row paints nothing of its own, so the mark goes on its cells."""
    from ui import inspection_form
    assert 'tr.rec-part-came-for td' in inspection_form.CSS
