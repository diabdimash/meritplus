"""
Two inspections side by side: which one is picked, and how they keep step.

The reading is the point. Two forms that scroll independently, or that show
the box end on one side and the pin on the other, are two inspections of
two different things pretending to be a comparison.
"""

import inspect
import re
from datetime import datetime

from features.analytics import record_view, workflow
from ui import inspection_form


def a_record(rid: str, riser: str, when: datetime, state: str = 'CONFIRMED',
             kind: str = None) -> workflow.Record:
    return workflow.Record(
        kind=kind or workflow.INSPECTIONS, record_id=rid, state=state,
        started=when, riser_id=riser, joint='AMS-106', serial='S1',
        type_name='Major')


NOW = a_record('i3', 'r1', datetime(2026, 1, 8))
THEN = a_record('i2', 'r1', datetime(2024, 3, 12))
LONG_AGO = a_record('i1', 'r1', datetime(2022, 2, 2))
ELSEWHERE = a_record('x1', 'r9', datetime(2025, 5, 5))


# -- which inspection it pairs with -------------------------------------------

def test_the_previous_inspection_is_the_next_one_back_on_the_same_riser():
    state = {'records': [NOW, THEN, LONG_AGO, ELSEWHERE]}
    assert record_view._previous_inspection(state, NOW).record_id == 'i2'
    assert record_view._previous_inspection(state, THEN).record_id == 'i1'


def test_the_oldest_inspection_has_nothing_before_it():
    state = {'records': [NOW, THEN, LONG_AGO]}
    assert record_view._previous_inspection(state, LONG_AGO) is None


def test_a_joint_inspected_once_has_nothing_to_compare():
    state = {'records': [NOW, ELSEWHERE]}
    assert record_view._previous_inspection(state, NOW) is None


def test_a_rejected_inspection_is_never_the_one_compared_against():
    """
    A rejected finding is one somebody threw out. Comparing against it
    reports damage that was decided not to be there -- the same reason
    domain/comparison.py refuses to pair with one.
    """
    thrown_out = a_record('ix', 'r1', datetime(2025, 6, 1), state='REJECTED')
    state = {'records': [NOW, thrown_out, THEN]}
    assert record_view._previous_inspection(state, NOW).record_id == 'i2'


def test_an_assessment_has_no_previous_inspection():
    assessment = a_record('a1', 'r1', datetime(2026, 1, 8),
                          kind=workflow.ASSESSMENTS)
    state = {'records': [NOW, THEN, assessment]}
    assert record_view._previous_inspection(state, assessment) is None


def test_a_record_the_workflow_read_does_not_hold_still_finds_one():
    """
    Opened from somewhere holding a record the rig read did not, the newest
    that is not this one is still the right answer.
    """
    state = {'records': [THEN, LONG_AGO]}
    stranger = a_record('i9', 'r1', datetime(2026, 2, 2))
    assert record_view._previous_inspection(state, stranger).record_id == 'i2'


def test_nothing_is_paired_until_somebody_asks():
    """
    Two forms at once is a wider window and twice the reading, so the pair
    is a mode the window is put into rather than what it does by default.
    """
    state = {'records': [NOW, THEN]}
    assert record_view._paired_with(state, NOW, True) == (None, None)


def test_a_pair_that_has_been_asked_for_but_not_read_yet_does_not_draw():
    """Half a comparison is worse than none: it would read as an empty side."""
    state = {'records': [NOW, THEN], 'proto_pair': {'i3': THEN},
             'proto_detail': {'i2': 'asking'}}
    assert record_view._paired_with(state, NOW, True) == (None, None)


def test_once_read_the_pair_is_the_record_and_its_detail():
    held = object()
    state = {'records': [NOW, THEN], 'proto_pair': {'i3': THEN},
             'proto_detail': {'i2': held}}
    assert record_view._paired_with(state, NOW, True) == (held, THEN)


# -- how wide, and which way round --------------------------------------------

def test_the_window_is_built_wide_when_it_holds_two():
    """
    The width is settled before the card is built, because a card cannot be
    widened once it is on the page.
    """
    body = inspect.getsource(record_view._build_record)
    assert 'older, older_record = _paired_with(' in body
    assert 'wide = PAIR_WIDE if older is not None else ONE_WIDE' in body
    assert body.index('wide =') < body.index('ui.card()')
    assert inspection_form.PAIR_WIDE > inspection_form.ONE_WIDE


def test_the_older_inspection_is_on_the_left():
    """
    The direction a change is read in: 2 became 4, not 4 came from 2.
    """
    body = inspect.getsource(inspection_form.paired_pages)
    assert body.index("data-rec-pane=then") < body.index("data-rec-pane=now")
    assert body.index("side='then'") < body.index("side='now'")


def test_each_pane_says_which_inspection_it_is():
    body = inspect.getsource(inspection_form.paired_pages)
    assert body.count('pane_head(') == 2
    head = inspect.getsource(inspection_form.pane_head)
    assert 'this one' in head, 'the newer one is marked'
    assert 'undated' in head, 'and a missing date says so'


def test_a_side_that_could_not_be_read_says_so_rather_than_sitting_empty():
    body = inspect.getsource(inspection_form.paired_pages)
    assert '_pane_trouble(' in body


# -- keeping step --------------------------------------------------------------

def test_the_pair_script_is_one_guarded_script():
    assert inspection_form.PAIR_JS.count('<script') == 1
    assert re.search(r'if \(window\.\w+\) \{ return; \}',
                     inspection_form.PAIR_JS)


def test_a_scroll_on_one_pane_reaches_the_other():
    js = inspection_form.PAIR_JS
    assert "dataset.recSide" in js
    assert 'other.scrollTop = from.scrollTop' in js


def test_the_scroll_link_cannot_feed_itself():
    """
    Setting scrollTop fires scroll on the other pane, which would set it
    back on this one. Released on the next frame, not at the end of the
    handler, or the two panes chase each other for ever.
    """
    js = inspection_form.PAIR_JS
    assert 'holding = true' in js
    assert 'requestAnimationFrame' in js
    assert 'holding = false' in js


def test_the_two_ends_move_together():
    """
    One pane showing the box end while the other shows the pin is two
    inspections of two different things pretending to be a comparison.
    """
    js = inspection_form.PAIR_JS
    assert "closest('[data-rec-end]')" in js
    assert "querySelector('[data-rec-end=\"' + want + '\"]')" in js
    assert 'twin.click()' in js


def test_a_tab_names_its_end_in_an_attribute_not_in_its_label():
    """
    The label carries the worst grade beside the words, so matching on its
    text would have the paired panes hunting for "Box end 4".
    """
    body = inspect.getsource(inspection_form._end_tab)
    assert 'data-rec-end={end_slug(title)}' in body
    assert inspection_form.end_slug('Box end') == 'box-end'
    assert ' ' not in inspection_form.end_slug('Main tube'), \
        'props split on spaces'


def test_only_a_paired_body_is_marked_as_a_side():
    """A single form has nothing to keep up with."""
    body = inspect.getsource(inspection_form.inspection_page)
    assert 'if side:' in body
    assert 'data-rec-side={side}' in body


def test_the_pair_stylesheet_and_script_are_on_the_analytics_page():
    source = inspect.getsource(record_view).split('\n')[0]  # touch the module
    page = __import__('features.analytics.page', fromlist=['x'])
    text = inspect.getsource(page)
    assert 'inspection_form.PAIR_CSS' in text
    assert 'ui.add_body_html(inspection_form.PAIR_JS)' in text
    assert source is not None


def test_the_pair_falls_to_one_column_on_a_narrow_page():
    assert '@media (max-width: 1100px)' in inspection_form.PAIR_CSS
    assert 'grid-template-columns: 1fr;' in inspection_form.PAIR_CSS
