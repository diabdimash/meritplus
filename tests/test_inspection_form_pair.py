"""
Two inspections side by side: which one is picked, and how they keep step.

The reading is the point. Two forms that scroll independently, or that show
the box end on one side and the pin on the other, are two inspections of
two different things pretending to be a comparison.

The window, the form and the photograph viewers are drawn here, in a client
of their own (tests/page_tree.py), and what they drew is read back. The
browser halves -- PAIR_JS, the zoom engine, the stylesheets -- cannot be run
without a browser, so what is checked of them is the contract with the
Python half: every hook a script or a sheet reaches for is one the page
actually draws, and every function Python calls is one the script defines.
"""

import asyncio
import copy
import inspect
import json
import pathlib
import re
from datetime import datetime
from unittest import mock

import pytest
from nicegui import ui

from domain.model import Inspection
from features.analytics import record_view, workflow
from page_tree import click, drawn, drawn_async, drawn_page, handlers
from ui import inspection_form, photos, record_window
from ui.inspection_form import PaneFacts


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


# -- inspections to draw --------------------------------------------------------

def an_inspection(change=None) -> Inspection:
    """The fixture inspection, with `change` applied to Merit's body first."""
    raw = json.loads((pathlib.Path(__file__).parent / 'fixtures'
                      / 'get_inspection_full.json').read_text())
    body = raw.get('data', raw)
    body = body.get('inspection', body)
    if change is not None:
        change(body)
    return Inspection.from_merit(copy.deepcopy(raw))


def two_ended():
    """
    An inspection of a riser with a choke line at each end, a photograph
    on each, a weld and an NDT row. The shape that found both faults.
    """
    def change(body):
        body['components']['box']['subComponents']['chokeLine'][
            'attachments'] = [{'id': 'box-choke', 'originalFilename': 'box.jpg'}]
        body['components']['pin']['subComponents']['chokeLine'] = {
            'name': 'Choke Line', 'condition': {'id': '2'},
            'attachments': [{'id': 'pin-choke',
                             'originalFilename': 'pin.jpg'}]}
        body['components']['mainTube']['subComponents']['weldA'] = {
            'name': 'Weld A Pin-End', 'condition': {'id': '2'}}
    return an_inspection(change)


def the_visit_before():
    """
    The same joint a visit earlier: graded the other way round at the box
    end, and with nothing recorded against its riser hardware.
    """
    def change(body):
        box = body['components']['box']['subComponents']
        box['chokeLine']['condition'] = {'id': '1'}
        box['chokeLine']['attachments'] = [
            {'id': 'old-box-choke', 'originalFilename': 'old-box.jpg'}]
        box.pop('ariserHardware')
        box['bumper'] = {'name': 'Bumper', 'condition': {'id': '5'}}
        body['components']['pin']['subComponents']['chokeLine'] = {
            'name': 'Choke Line', 'condition': {'id': '3'},
            'attachments': [{'id': 'old-pin-choke',
                             'originalFilename': 'old-pin.jpg'}]}
    return an_inspection(change)


SUBJECT = record_window.Subject(joint='AMS-106', serial='S1', rig='Rig A',
                                kind='Annual', state='CONFIRMED')
NEWER = PaneFacts(when='06 Aug 2026', kind='Annual', state='Confirmed',
                  inspector='Newer Inspector', approved_by='Newer Approver')
OLDER = PaneFacts(when='12 Mar 2024', kind='Major', state='Confirmed',
                  inspector='Older Inspector')
FACTS_ROWS = (('Inspector', 'Somebody'), ('Approved by', '-'),
              ('Dated', '06 Aug 26'), ('Rig', 'Rig A'))


def window(**kw):
    kw.setdefault('subject', SUBJECT)
    return drawn(lambda: record_window.show(**kw))


def a_pair(**kw):
    kw.setdefault('held', two_ended())
    kw.setdefault('older', the_visit_before())
    kw.setdefault('facts', NEWER)
    kw.setdefault('older_facts', OLDER)
    return window(**kw)


def pane(made, side):
    found = made.with_prop('data-rec-pane', side)
    assert len(found) == 1, side
    return found[0]


def card_names(made, under):
    """The part each card in a pane is about, in the order drawn."""
    out = []
    for card in made.with_class('rec-part', under):
        named = re.search(r'class="rec-part-name">([^<]*)<', made.markup(card))
        out.append((card.props.get('data-rec-card'),
                    named.group(1) if named else None))
    return out


def classes_drawn(made):
    """Every class on an element, and every class written into markup."""
    held = set()
    for one in made.all():
        held.update(one.classes)
    for said in re.findall(r'class="([^"]*)"', made.markup()):
        held.update(said.split())
    return held


def selectors(css: str):
    """The classes and data attributes a stylesheet's rules select on."""
    rules = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    rules = re.sub(r'\{[^}]*\}', '{}', rules)      # selectors only
    return (set(re.findall(r'\.([A-Za-z][\w-]*)', rules)),
            set(re.findall(r'\[(data-[\w-]+)', rules)))


# -- how wide, and which way round --------------------------------------------

def test_the_window_is_built_wide_when_it_holds_two():
    """
    The width is settled before the card is built, because a card cannot be
    widened once it is on the page.
    """
    def width(made):
        return made.of_type(ui.card)[0].style['width']

    assert width(window(held=two_ended())) == f'{inspection_form.ONE_WIDE}px'
    assert width(a_pair()) == f'{inspection_form.PAIR_WIDE}px'
    assert inspection_form.PAIR_WIDE > inspection_form.ONE_WIDE


def test_one_frame_holds_all_three_things_a_record_can_be():
    """
    A single inspection, a pair of them, and an assessment. Two tools open
    an inspection, and for one commit only one of them had a frame, so the
    other grew a smaller window of its own -- two answers to what an
    inspection looks like.
    """
    # As the analytics rail opens an assessment: its own body, and its own
    # line under the title in place of an inspection's overall condition.
    own = window(held=object(),
                 body=lambda: ui.label('what the assessment decided'),
                 under_title=lambda: ui.label('left at 3'))
    assert 'left at 3' in own.text()
    assert 'what the assessment decided' in own.text(), \
        'an assessment brings its own'
    assert not own.with_class('rec-tabs')

    assert 'Asking Merit for this record...' in window(held=None).text()
    assert 'Asking Merit for this record...' in window(held='asking').text()
    trouble = window(held='failed: Merit timed out').text()
    assert 'Could not read it - Merit timed out' in trouble

    one = window(held=two_ended())
    assert one.with_class('rec-tabs') and not one.with_class('rec-pair')
    two = a_pair()
    assert len(two.with_class('rec-pair')) == 1
    assert len(two.with_class('rec-tabs')) == 2


def test_the_older_inspection_is_on_the_left():
    """
    The direction a change is read in: 2 became 4, not 4 came from 2.
    """
    made = a_pair()
    order = [one.props['data-rec-pane'] for one in made.with_prop(
        'data-rec-pane')]
    assert order == ['then', 'now']
    sides = [one.props['data-rec-side'] for one in made.with_prop(
        'data-rec-side')]
    assert sides == ['then', 'now']
    assert OLDER.when in made.words(pane(made, 'then'))
    assert NEWER.when in made.words(pane(made, 'now'))


def test_each_pane_says_which_inspection_it_is():
    made = a_pair()
    heads = made.with_class('rec-pane-head')
    assert len(heads) == 2
    assert 'the newer' in made.words(pane(made, 'now'))
    assert 'the newer' not in made.words(pane(made, 'then'))
    undated = a_pair(older_facts=PaneFacts())
    assert 'undated' in undated.words(pane(undated, 'then')), \
        'and a missing date says so'


def test_a_side_that_could_not_be_read_says_so_rather_than_sitting_empty():
    made = a_pair(older='failed: Merit timed out')
    assert 'That inspection could not be read.' in made.words(
        pane(made, 'then'))
    assert made.with_class('rec-tabs', pane(made, 'now')), \
        'and the side that was read is drawn in full'


# -- keeping step --------------------------------------------------------------

def test_the_pair_script_is_one_guarded_script():
    """
    Contract, not style: `body_html()` is added by every page that can
    open the form, so the script must bind its document handlers once
    however many times it lands -- twice bound, one click on an end
    would be passed across twice.
    """
    assert inspection_form.body_html().count('<script') == 1
    assert re.search(r'if \(window\.\w+\) \{ return; \}',
                     inspection_form.body_html())


def test_every_hook_the_pair_script_and_sheet_reach_for_is_drawn():
    """
    The browser half finds the panes, the cards and the ends by their data
    attributes, and the pair's stylesheet dresses the classes the Python
    half puts on them. Renamed on one side and not the other, the ends stop
    moving together or the columns stop scrolling as one -- and nothing
    fails, which is why it is checked here.
    """
    state = {'records': [NOW, THEN], 'proto_pair': {'i3': THEN}}
    held = two_ended()
    made = a_pair(held=held, foot=lambda dialog: record_view._foot_extras(
        dialog, state, NOW, held))
    props = {key for one in made.all() for key in one.props}
    script = inspection_form.PAIR_JS
    wanted = set(re.findall(r'\[(data-[\w-]+)', script))
    wanted |= {'data-' + re.sub(r'([A-Z])', r'-\1', name).lower()
               for name in re.findall(r'dataset\.(\w+)', script)}
    assert wanted == {'data-rec-pane', 'data-rec-card', 'data-rec-end'}
    assert wanted <= props, wanted - props

    classes, attributes = selectors(inspection_form.PAIR_CSS)
    assert attributes <= props, attributes - props
    missing = classes - classes_drawn(made)
    assert not missing, f'styled but never drawn: {sorted(missing)}'


def test_the_two_columns_share_one_scroller_rather_than_being_kept_in_step():
    """
    Two panes scrolling independently cannot be in step: whichever is
    followed is written a frame after the one that led, and a frame is
    exactly the lag that was reported. So both columns are inside the one
    element that scrolls, and the script passes no scroll across.
    """
    made = a_pair()
    pair = made.one('rec-pair')
    assert set(made.with_prop('data-rec-pane')) <= set(made.all(pair))
    assert set(made.with_prop('data-rec-side')) <= set(made.all(pair))
    assert "addEventListener('scroll'" not in inspection_form.PAIR_JS


def test_the_dates_and_the_ends_stay_put_as_one_block():
    """
    What one scroller costs: the column heads would leave with the content.
    So each column's date, inspector and ends are one block -- three rows
    each sticking at its own offset arrived and left at three different
    moments as the content went under them.
    """
    made = a_pair()
    for side in ('then', 'now'):
        column = pane(made, side)
        tops = made.with_class('rec-pane-top', column)
        assert len(tops) == 1, side
        inside = made.all(tops[0])
        for part in ('rec-pane-head', 'rec-pane-who', 'rec-tabs'):
            assert any(part in one.classes for one in inside), (side, part)
        assert not any('rec-body' in one.classes for one in inside), \
            'the cards scroll under it'


def test_the_two_ends_move_together():
    """
    One pane showing the box end while the other shows the pin is two
    inspections of two different things pretending to be a comparison.
    The script finds the twin of a tab by its end, so both panes have to
    draw the same ends under the same names, opened on the same one.
    """
    made = a_pair()

    def ends(side):
        return [(tab.props['data-rec-end'], 'on' in tab.classes)
                for tab in made.with_class('rec-tab', pane(made, side))]

    assert ends('then') == ends('now')
    assert [name for name, _on in ends('now')] == [
        'box-end', 'main-tube', 'pin-end']
    assert [on for _name, on in ends('now')].count(True) == 1


def test_a_tab_names_its_end_in_an_attribute_not_in_its_label():
    """
    The label carries the worst grade beside the words, so matching on its
    text would have the paired panes hunting for "Box end 4".
    """
    held = two_ended()
    box = [one for one in held.sub_components if one.component == 'Box-End']
    picked = []
    made = drawn(lambda: inspection_form._end_tab(
        'Box end', box, True, picked.append))
    tab = made.one('rec-tab')
    assert tab.props['data-rec-end'] == 'box-end'
    assert made.words(tab) == ['Box end', '4']
    click(tab)
    assert picked == ['Box end']
    assert inspection_form.end_slug('Box end') == 'box-end'
    assert ' ' not in inspection_form.end_slug('Main tube'), \
        'props split on spaces'


def test_only_a_paired_body_is_marked_as_a_side():
    """A single form has nothing to keep up with."""
    one = drawn(lambda: inspection_form.inspection_page(two_ended(), None))
    assert one.with_class('rec-body')
    assert not one.with_prop('data-rec-side')
    assert not one.with_prop('data-rec-card')
    assert len(a_pair().with_prop('data-rec-side')) == 2


def test_every_page_that_opens_the_form_takes_its_whole_head(monkeypatch):
    """
    Three stylesheets and a zoom engine. Added by hand, Gap Analysis got
    two of the three, so a photograph opened onto a viewer with no engine
    behind it and no stage to draw on -- it never loaded. Both pages take
    the lot from one name now.
    """
    from features.analytics import page as analytics
    from features.gap import page as gap

    for module, create in ((analytics, analytics.create_analytics_page),
                           (gap, gap.create_gap_page)):
        made = drawn_page(monkeypatch, module, create)
        for part, said in ((photos.CSS, 'the zoom engine'),
                           (inspection_form.CSS, 'the form'),
                           (inspection_form.PAIR_CSS, 'the pair')):
            assert part in made.head, (module.__name__, said)
        assert inspection_form.PAIR_JS in made.body, module.__name__


# -- built where there is a slot to build in -----------------------------------

def test_the_comparison_is_awaited_by_the_click_not_started_beside_it(
        monkeypatch):
    """
    `step_task` detaches, and a detached task has no slot: ui.dialog()
    raised "the slot stack for this task is empty" and the window never
    appeared. NiceGUI awaits an event handler inside the client's context,
    which is where a dialog can be built.
    """
    state = {'records': [NOW, THEN]}
    made = drawn(lambda: record_view._compare_button(state, NOW, two_ended()))
    button, = made.of_type(ui.html)
    assert 'Compare with previous' in button.content
    go, = handlers(button)
    assert inspect.iscoroutinefunction(go), 'handed over to be awaited'
    assert made.started == [], 'and nothing was started beside it'

    asked, drew = [], []

    async def load(st, record):
        asked.append(record.record_id)

    monkeypatch.setattr(record_view, 'load_record', load)
    monkeypatch.setattr(record_view, 'record_window',
                        lambda st, record, **_k: drew.append(record.record_id))
    asyncio.run(go(None))
    assert state['proto_pair'] == {'i3': THEN}
    assert asked == ['i2'] and drew == ['i3'], \
        'the older one read, then the window rebuilt around both'


def test_comparing_can_be_turned_off_again(monkeypatch):
    state = {'records': [NOW, THEN], 'proto_pair': {'i3': THEN}}
    drew = []
    monkeypatch.setattr(record_view, 'record_window',
                        lambda st, record, **_k: drew.append(record.record_id))
    made = drawn(lambda: record_view._compare_button(state, NOW, two_ended()))
    button, = made.of_type(ui.html)
    assert 'Stop comparing' in button.content
    click(button)
    assert state['proto_pair'] == {} and drew == ['i3']


def test_both_panes_draw_the_same_parts_in_the_same_order():
    """
    Sorted worst-first by each pane, the two started on different parts and
    every card below sat against a different one -- which is the whole of
    what a comparison is for. The older visit grades the box end the other
    way round, so its own sort would put it in a different order.
    """
    made = a_pair()
    now = card_names(made, pane(made, 'now'))
    then = card_names(made, pane(made, 'then'))
    assert now == then
    assert [name for _at, name in now][:2] == ['Choke Line', 'Riser Hardware'], \
        "in the newer inspection's order, worst first"
    assert [at for at, _name in now] == [str(i) for i in range(len(now))]


def test_a_part_one_visit_missed_is_drawn_as_a_gap_not_skipped():
    """Skipped, the rows below it on that side all shift up by one."""
    made = a_pair()
    then = pane(made, 'then')
    gap, = made.with_class('rec-absent', then)
    assert 'Not recorded on this inspection' in made.markup(gap)
    assert 'Riser Hardware' in made.markup(gap)
    twin, = [card for card in made.with_class('rec-part', pane(made, 'now'))
             if 'Riser Hardware' in made.markup(card)]
    assert gap.props['data-rec-card'] == twin.props['data-rec-card']


def test_switching_an_end_watches_the_cards_that_replaced_the_old_ones():
    """
    Switching an end replaces every card, so the cards the observer held
    are gone and the new ones have to be watched and levelled. Python asks
    for that by name, so the names have to be the ones the script exports.
    """
    made = a_pair()
    asked = 'RecPair.watch(); RecPair.level();'
    assert made.ran.count(asked) == 2, 'once a pane as it is drawn'
    pin, = [tab for tab in made.with_class('rec-tab', pane(made, 'then'))
            if tab.props['data-rec-end'] == 'pin-end']
    with made.inside():
        click(pin)
    assert made.ran.count(asked) == 3
    exported = re.search(r'window\.RecPair = \{([^}]*)\}',
                         inspection_form.PAIR_JS).group(1)
    assert {'watch', 'level'} <= set(re.findall(r'(\w+):', exported))

    alone = drawn(lambda: inspection_form.inspection_page(two_ended(), None))
    assert not [one for one in alone.ran if 'RecPair' in one], \
        'a single form has no pair to level'


def test_the_pane_head_is_separate_children_so_its_gap_applies():
    """
    Emitted as one block of markup the spans were one flex child and the
    words ran together: "14 Jun 2026Annualthis one".
    """
    made = drawn(lambda: inspection_form.pane_head(NEWER, True))
    head = made.one('rec-pane-head')
    children = head.default_slot.children
    assert [one.text for one in children] == [
        '06 Aug 2026', 'Annual', 'Confirmed', 'the newer']
    assert not [one for one in children if isinstance(one, ui.html)]


def test_who_inspected_it_is_said_by_the_column_not_by_the_window():
    """
    The window's head carried one set of these, so a pair showed the newer
    inspection's inspector and date above both columns and the older one's
    above neither -- the head describing one of the two records under it.
    """
    made = a_pair(facts_rows=FACTS_ROWS)
    then = made.text(made.one('rec-pane-who', pane(made, 'then')))
    now = made.text(made.one('rec-pane-who', pane(made, 'now')))
    assert 'Older Inspector' in then and 'Newer' not in then
    assert 'Newer Inspector' in now and 'Newer Approver' in now
    assert 'Older' not in now
    assert not made.with_class('rec-facts'), \
        'the frame is handed no facts rows when it holds two'

    one = window(held=two_ended(), facts_rows=FACTS_ROWS)
    facts = one.one('rec-facts')
    assert one.words(facts) == [word for row in FACTS_ROWS for word in row]


def test_the_compare_button_is_small_and_sits_on_the_far_left():
    """
    It is the thing somebody reaches for while reading the record, where
    the way out of the window is on the right.

    The class that pushes Close right goes on the element, not into the
    markup: `ui.html` wraps what it is given in a div, and the div is the
    flex child. Written inside the button it did nothing, and with one
    thing in the foot -- which is what Gap Analysis had -- Close sat on the
    left.
    """
    held = two_ended()
    styled, _attrs = selectors(inspection_form.CSS + inspection_form.PAIR_CSS)
    for state, said in (({'records': [NOW, THEN]}, 'Compare with previous'),
                        ({'records': [NOW]}, 'disabled'),
                        ({'records': [NOW, THEN], 'proto_pair': {'i3': THEN}},
                         'Stop comparing')):
        made = window(held=held, foot=lambda dialog, st=state:
                      record_view._foot_extras(dialog, st, NOW, held))
        foot = made.one('rec-foot').default_slot.children
        first, last = foot[0], foot[-1]
        assert said in first.content
        assert 'class="rec-btn rec-btn-sm"' in first.content, said
        assert 'Close' in last.content
        assert 'rec-btn-out' in last.classes
        assert 'rec-btn-out' not in last.content
        assert {'rec-btn', 'rec-btn-sm', 'rec-btn-out'} <= styled


def test_the_eyebrow_holds_the_rig_in_a_pair_rather_than_nothing():
    """
    It said the newer inspection's kind and state over both columns, where
    each column already says its own. Emptied it was a band of nothing
    above the joint number, so it holds the one fact both columns share
    and neither has room for.
    """
    made = a_pair()
    eyebrow = made.one('rec-eyebrow')
    assert made.words(eyebrow) == ['Rig', 'Rig A']
    order = made.all()
    assert order.index(eyebrow) < order.index(made.one('rec-title')), \
        'above the joint number'

    nameless = a_pair(subject=record_window.Subject(joint='AMS-106'))
    assert nameless.words(nameless.one('rec-eyebrow')) == ['Rig', 'not named']

    one = window(held=two_ended())
    assert one.words(one.one('rec-eyebrow')) == [
        'Annual inspection', 'Confirmed'], 'one record says its own'


def test_a_pair_puts_nothing_to_the_right_and_leaves_no_room_for_it():
    made = a_pair(facts_rows=FACTS_ROWS)
    head = made.one('rec-head')
    assert 'rec-head-pair' in head.classes
    assert not made.with_class('rec-facts')
    one = window(held=two_ended(), facts_rows=FACTS_ROWS)
    assert 'rec-head-pair' not in one.one('rec-head').classes


def test_a_records_state_reads_as_a_state_rather_than_as_grey_text():
    """Confirmed is the one that is good news, so it is coloured like it."""
    name, tint = inspection_form.state_words('CONFIRMED')
    assert name == 'Confirmed'
    assert tint == inspection_form.CONDITION_COLOURS[1]
    assert inspection_form.state_words('REJECTED')[1] == \
        inspection_form.CONDITION_COLOURS[5]
    assert inspection_form.state_words('SOMETHING NEW')[0] == 'Something New'
    made = drawn(lambda: inspection_form.pane_head(NEWER, False))
    state = made.one('st')
    assert state.text == 'Confirmed'
    assert state.style['color'] == inspection_form.CONDITION_COLOURS[1]


# -- the photographs, both visits at one zoom -----------------------------------

class Person:
    """Whose Merit session fetched a photograph."""


def an_api():
    """Merit's two photograph endpoints, answering with the id asked for."""
    api = mock.Mock()
    api.auth = Person()
    api.fetch_file_thumb.side_effect = lambda name: f'thumb {name}'.encode()
    api.fetch_file.side_effect = lambda name: f'full {name}'.encode()
    return api


@pytest.fixture
def no_photographs_held(monkeypatch):
    photos._PHOTOS.clear()
    photos._PHOTO_IDS.clear()
    monkeypatch.setattr(photos, '_THUMB_BY', None)
    yield
    photos._PHOTOS.clear()
    photos._PHOTO_IDS.clear()


def shots(*names):
    return [{'id': name, 'originalFilename': f'{name}.jpg'} for name in names]


def captions(made):
    """What each stage says it is showing, left first."""
    return [one.text for one in made.of_type(ui.label)
            if ' of ' in one.text or one.text == 'No photographs on this visit']


def engine_names():
    """The functions the zoom engine hands out: per stage, and on `PV`."""
    blocks = re.findall(r'return \{(.*?)\};', photos.CSS, flags=re.S)
    per_stage, on_pv = blocks[0], blocks[-1]
    return (set(re.findall(r'(\w+):', per_stage)),
            set(re.findall(r'(\w+):', on_pv)))


def scripts_on_buttons(made):
    """What each of the viewer's controls runs in the page, by icon."""
    out = {}
    for button in made.of_type(ui.button):
        for go in handlers(button):
            with mock.patch.object(ui, 'run_javascript', out.setdefault(
                    button.props.get('icon'), []).append):
                try:
                    go(None)
                except Exception:                         # noqa: BLE001
                    pass
    return {icon: said for icon, said in out.items() if said}


def compare_window(sides, api, at=0):
    async def draw():
        for _said, mine in sides:
            for shot in mine:
                await photos.photo_token(api, shot, thumb=True)
        await photos.photo_compare(sides, api, at)
    return drawn_async(draw)


def test_the_zoom_engine_is_one_per_stage_not_one_per_page(
        no_photographs_held):
    """
    It was a single closure over `pv-stage`, `pv-img` and `pv-level`, which
    is all a viewer showing one photograph needs. Two stages at once cannot
    share one set of ids or one scale. The engine walks the suffixes Python
    gives the two stages, so those have to agree (a contract, not a style).
    """
    api = an_api()
    made = compare_window((('12 Mar 2024', shots('a1')),
                           ('06 Aug 2026', shots('b1', 'b2'))), api)
    ids = set(re.findall(r'id="(pv-[\w-]+)"', made.markup()))
    assert {'pv-stage-a', 'pv-img-a', 'pv-stage-b', 'pv-img-b'} <= ids
    assert "['-a', '-b'].forEach" in photos.CSS
    assert "getElementById('pv-stage' + suffix)" in photos.CSS
    shown = [one for one in made.ran if one.startswith('PV.show(')]
    assert any(one.endswith('"-a")') for one in shown)
    assert any(one.endswith('"-b")') for one in shown)


def test_the_single_viewer_still_calls_it_the_way_it_always_did(
        no_photographs_held):
    """No suffix is the stage called `pv-stage`, exactly as before."""
    api = an_api()
    mine = shots('s1')

    async def draw():
        token = await photos.photo_token(api, mine[0], thumb=True)
        await photos._photo_viewer([(token, mine[0])], 0, api)

    made = drawn_async(draw)
    assert 'id="pv-stage"' in made.markup()
    assert 'id="pv-img"' in made.markup()
    assert all(re.fullmatch(r'PV\.show\("/riser-photo/\w+"\)', one)
               for one in made.ran if one.startswith('PV.show'))


def test_every_call_python_makes_on_the_engine_is_one_it_defines(
        no_photographs_held):
    """
    Python opens the windows and the engine does everything after, so the
    two meet only at `PV.<name>(...)`. A name the engine does not hand out
    is a control that does nothing and says nothing.
    """
    per_stage, on_pv = engine_names()
    api = an_api()
    one = shots('s1', 's2')

    async def single():
        await photos._photo_viewer([('t', shot) for shot in one], 0, api)

    called = []
    for made in (drawn_async(single),
                 compare_window((('then', one), ('now', [])), api)):
        called += made.ran
        for said in scripts_on_buttons(made).values():
            called += said
    names = set(re.findall(r'PV\.(\w+)\(', ' '.join(called)))
    assert {'show', 'failed', 'each', 'step', 'fit', 'actual'} <= names
    assert names <= on_pv, names - on_pv
    driven = set(re.findall(r"PV\.each\('(\w+)'", ' '.join(called)))
    assert driven and driven <= per_stage, driven - per_stage


def test_the_controls_drive_both_stages(no_photographs_held):
    """
    A seal a year apart is worth looking at at one magnification, and
    driving the two apart is a thing somebody would have to keep undoing.
    """
    made = compare_window((('then', shots('a1')), ('now', shots('b1'))),
                          an_api())
    ran = scripts_on_buttons(made)
    assert ran['zoom_out'] == ["PV.each('step', 1/1.4)"]
    assert ran['zoom_in'] == ["PV.each('step', 1.4)"]
    assert ran['fit_screen'] == ["PV.each('fit')"]
    assert ran['crop_free'] == ["PV.each('actual')"]


def test_the_arrows_are_per_side_because_the_photographs_are_not_pairs(
        no_photographs_held):
    """
    Four shots of a box end and two of the same box end a year later are
    not four pairs.
    """
    api = an_api()
    sides = (('then', shots('a1', 'a2', 'a3')), ('now', shots('b1', 'b2')))

    async def draw(made):
        for _said, mine in sides:
            for shot in mine:
                await photos.photo_token(api, shot, thumb=True)
        await photos.photo_compare(sides, api, 0)
        await made.settle()
        onward = made.with_prop('icon', 'chevron_right')
        assert len(onward) == 2, 'one pair of arrows a side'
        click(onward[0])
        await made.settle()
        made.after_left = captions(made)
        click(onward[1])
        click(onward[1])
        await made.settle()

    made = drawn_async(draw)
    assert made.after_left == ['a2.jpg   2 of 3', 'b1.jpg   1 of 2']
    assert captions(made) == ['a2.jpg   2 of 3', 'b1.jpg   1 of 2'], \
        'and round again on the right, past its end'


def test_a_visit_with_no_photographs_of_that_part_says_so(
        no_photographs_held):
    """A part nobody photographed on one visit is itself worth seeing."""
    made = compare_window((('then', []), ('now', shots('b1'))), an_api())
    assert captions(made) == ['No photographs on this visit', 'b1.jpg   1 of 1']
    assert 'PV.failed("-a")' in made.ran


def test_a_photograph_in_a_pair_opens_beside_the_same_part_a_year_apart(
        no_photographs_held):
    """
    Older on the left whichever pane was clicked: the question is whether
    the pit is deeper than it was.
    """
    api = an_api()
    newer = mock.Mock(photographs=shots('new'))
    older = mock.Mock(photographs=shots('old'))

    def opened_from(part, twin, side):
        async def draw(made):
            await photos.photo_gallery(part, api, twin=twin, side=side,
                                       said=('12 Mar 2024', '06 Aug 2026'))
            figure, = [one for one in made.of_type(ui.html)
                       if 'rec-shot' in one.content]
            for got in click(figure):
                await got
        made = drawn_async(draw)
        return captions(made), made.text()

    for part, twin, side in ((newer, older, 'now'), (older, newer, 'then')):
        said, text = opened_from(part, twin, side)
        assert said == ['old.jpg   1 of 1', 'new.jpg   1 of 1'], side
        assert text.index('12 Mar 2024') < text.index('06 Aug 2026'), side

    alone, _text = opened_from(newer, None, '')
    assert alone == ['new.jpg   1 of 1'], 'outside a pair, the one viewer'


def test_each_card_in_a_pair_is_handed_its_twin_and_the_two_dates():
    """
    Which part on the other visit answers which is worked out once for both
    panes, by where the part sits as well as what it is called -- so the
    box choke opens beside the box choke, not beside the pin's -- and the
    viewer is told the two dates to label its halves with.
    """
    made = a_pair(api=object())
    # Only the end that is open is drawn; open the pin end too, on the
    # left, and the script would pass the click across -- here it is done
    # by hand on both.
    for side in ('then', 'now'):
        pin, = [tab for tab in made.with_class('rec-tab', pane(made, side))
                if tab.props['data-rec-end'] == 'pin-end']
        with made.inside():
            click(pin)
    galleries = [one.args for one in made.started
                 if one.name == '_fill_gallery']
    assert galleries, 'the photographs are fetched after the window'

    def twin_of(side, end):
        found = [one for one in galleries if one['side'] == side
                 and one['part'].name == 'Choke Line'
                 and one['part'].component == end]
        assert len(found) == 1, (side, end)
        return found[0]

    for end, newer_id, older_id in (('Box-End', 'box-choke', 'old-box-choke'),
                                    ('Pin-End', 'pin-choke', 'old-pin-choke')):
        now, then = twin_of('now', end), twin_of('then', end)
        assert [a['id'] for a in now['part'].attachments] == [newer_id]
        assert [a['id'] for a in now['twin'].attachments] == [older_id]
        assert [a['id'] for a in then['twin'].attachments] == [newer_id]
    for one in galleries:
        assert one['pair_said'] == (OLDER.when, NEWER.when)


def test_a_records_facts_are_built_without_reaching_for_a_stranded_name():
    """
    The line that broke it. `_pane_facts` is called on every window open,
    and nothing in the suite called it -- so when the date formatter moved
    to the frame, five callers were left behind and a click raised
    NameError. Called here, with a record, so it cannot happen quietly.
    """
    facts = record_view._pane_facts(NOW)
    assert facts.when and facts.when != ''
    assert facts.kind == 'Major'
    assert facts.state == 'Confirmed'


def test_a_record_with_no_date_still_builds_its_facts():
    undated = workflow.Record(kind=workflow.INSPECTIONS, record_id='i0',
                              state='PENDING', started=None, riser_id='r1')
    facts = record_view._pane_facts(undated)
    assert facts.state == 'Pending'
    assert isinstance(facts.when, str)


def test_the_facts_rows_the_head_is_handed_are_built_too():
    """The other caller of the same formatter."""
    rows = record_view._record_facts(NOW, None, True)
    labels = [label for label, _value in rows]
    assert labels == ['Inspector', 'Approved by', 'Dated', 'Rig']


# -- a photograph that appears rather than one somebody waits for --------------

def test_the_thumbnail_goes_up_while_the_full_one_is_fetched(
        no_photographs_held):
    """
    Merit sends the real thing at several megabytes, and that was several
    seconds of an empty stage. The strip already holds the thumbnail before
    anything is clicked, so the window has a picture in it at once.
    """
    for opening in ('single', 'compare'):
        api = an_api()
        mine = shots('s1')
        seen_when_asked = []

        async def draw(made, mine=mine, api=api, opening=opening,
                       seen=seen_when_asked):
            # The strip has fetched the thumbnail already.
            token = await photos.photo_token(api, mine[0], thumb=True)

            def full(name):
                seen.append((name, list(made.ran)))
                return f'full {name}'.encode()

            api.fetch_file.side_effect = full
            if opening == 'single':
                await photos._photo_viewer([(token, mine[0])], 0, api)
            else:
                await photos.photo_compare((('then', mine), ('now', [])),
                                           api, 0)

        ran = drawn_async(draw).ran
        small = photos.held_token(mine[0], api=api)
        full_token = photos.held_token(mine[0], thumb=False, api=api)
        name, before = seen_when_asked[0]
        assert name == 's1', opening
        assert any(f'/riser-photo/{small}"' in one for one in before), \
            f'{opening}: the thumbnail was up before the full one was asked for'
        assert any(f'/riser-photo/{full_token}"' in one for one in ran), \
            f'{opening}: and the full one replaced it'


def test_the_cached_address_is_looked_up_without_fetching_anything(
        no_photographs_held):
    assert not inspect.iscoroutinefunction(photos.held_token)
    assert photos.held_token({}) is None, 'no id, no address'
    assert photos.held_token({'id': 'never-seen'}) is None
    api = an_api()
    token = asyncio.run(photos.photo_token(api, {'id': 'f1'}, thumb=True))
    asked = (api.fetch_file.call_count, api.fetch_file_thumb.call_count)
    assert photos.held_token({'id': 'f1'}, api=api) == token
    assert photos.held_token({'id': 'f1'}, thumb=False, api=api) is None
    assert (api.fetch_file.call_count,
            api.fetch_file_thumb.call_count) == asked, 'nothing was fetched'


def test_the_photographs_either_side_are_fetched_once_this_one_is_up(
        no_photographs_held):
    """
    Stepping through a component's photographs is the common thing to do
    here, and each step was a full download somebody waited for.
    """
    api = an_api()
    asyncio.run(photos.warm(api, shots('p0', 'p1', 'p2', 'p3'), 1))
    assert sorted(c.args[0] for c in api.fetch_file.call_args_list) == [
        'p0', 'p2']
    api = an_api()
    asyncio.run(photos.warm(api, shots('p0', 'p1'), 0))
    assert [c.args[0] for c in api.fetch_file.call_args_list] == ['p1'], \
        'and not off either end'

    for opening in ('single', 'compare'):
        api = an_api()
        mine = shots('p0', 'p1', 'p2')

        async def draw(made, api=api, mine=mine, opening=opening):
            if opening == 'single':
                await photos._photo_viewer([('t', one) for one in mine], 1,
                                           api)
            else:
                await photos.photo_compare((('then', mine), ('now', [])),
                                           api, 1)

        made = drawn_async(draw)
        assert 'go' in [one.name for one in made.started], opening
        assert sorted(c.args[0] for c in api.fetch_file.call_args_list) == [
            'p0', 'p1', 'p2'], f'{opening}: this one, then either side'


# -- welds and NDT are not drawn at all ----------------------------------------

def test_the_form_drops_the_parts_the_comparison_drops():
    """
    They are graded from scan results rather than from what an inspector
    can see, so in a visual form they are rows nobody reads -- and the
    comparison beside this one has been dropping them since it was asked
    to. One rule, so the two cannot disagree about what a joint is made of.
    """
    held = two_ended()
    names = [one.name for one in held.sub_components]
    assert 'NDT' in names and 'Weld A Pin-End' in names, 'Merit sends them'

    kept = [one for one in names if not inspection_form.is_skipped(one)]
    assert 'NDT' not in kept
    assert 'Weld A Pin-End' not in kept
    assert 'Riser Hardware' in kept


def test_the_page_reads_the_one_skip_rule_rather_than_its_own():
    from domain import comparison
    assert inspection_form.is_skipped is comparison.is_skipped
    shown = set()
    made = drawn(lambda: inspection_form.inspection_page(two_ended(), None))
    for tab in made.with_class('rec-tab'):
        with made.inside():
            click(tab)
        shown |= {name for _at, name in card_names(made, made.root)}
    assert 'Riser Hardware' in shown and 'Kill Line' in shown
    assert not {one for one in shown if comparison.is_skipped(one)}


def test_a_skipped_part_is_not_in_the_plan_either():
    """
    Left in it, neither pane held the part -- so both drew the placeholder.
    "NDT / Not recorded on this inspection", on every joint, which is worse
    than the row that was being removed.
    """
    plan = inspection_form.pair_plan(two_ended(), two_ended())
    names = [name for parts in plan.values() for _key, name in parts]
    assert 'NDT' not in names
    assert not [one for one in names if 'Weld' in one]
    assert 'Riser Hardware' in names


def test_a_part_is_twinned_by_where_it_sits_as_well_as_what_it_is_called():
    """
    A riser carries a choke line at the box end and a choke line at the pin
    end. Keyed on the name alone one overwrote the other, and a photograph
    of the box choke opened beside the pin choke a year earlier -- two
    different parts presented as one part changing.
    """
    older = two_ended()
    twins = inspection_form._by_plain(older)
    assert ('boxend', 'chokeline') in twins
    assert ('pinend', 'chokeline') in twins

    for part in two_ended().sub_components:
        if part.name != 'Choke Line':
            continue
        twin = twins.get((inspection_form.plain(part.component),
                          inspection_form.plain(part.name)))
        assert twin is not None
        assert twin.component == part.component, 'the same end, both times'
        mine = {a['id'] for a in part.attachments}
        theirs = {a['id'] for a in twin.attachments}
        assert mine == theirs, f'{part.component} paired with the wrong end'


# -- opening at the part that was clicked --------------------------------------

def tabs_of(held):
    """The tabs the form would draw for this inspection."""
    by_end = {}
    for part in held.sub_components:
        if inspection_form.is_skipped(part.name):
            continue
        by_end.setdefault(part.component or 'Other', []).append(part)
    made = []
    for title, keys in inspection_form.END_TABS:
        parts = [one for key in keys for one in by_end.get(key, [])]
        if parts:
            made.append((title, parts))
    return made


def test_a_click_on_one_end_opens_that_end():
    """
    The form opened on the first tab whatever was clicked, so a pin-end
    line landed on the box-end part of the same name -- a different part
    with a different grade -- or on nothing at all.
    """
    made = tabs_of(two_ended())
    assert inspection_form._tab_for(made, ('Choke Line', 'box')) == 'Box end'
    assert inspection_form._tab_for(made, ('Choke Line', 'pin')) == 'Pin end'


def test_with_no_end_named_it_opens_where_the_part_is_worst():
    """
    Which is the reading the drawing's "worst" view was showing, and that
    view names no end.
    """
    made = tabs_of(two_ended())
    hits = [(title, one) for title, parts in made for one in parts
            if one.name == 'Choke Line']
    assert len(hits) == 2, 'a choke line at each end'
    worst = max(hits, key=lambda pair: pair[1].grade or 0)
    best = min(hits, key=lambda pair: pair[1].grade or 0)
    assert worst[1].grade != best[1].grade, 'graded differently'
    assert inspection_form._tab_for(made, ('Choke Line', '')) == worst[0]


def test_a_part_nobody_named_opens_the_first_tab_as_before():
    made = tabs_of(two_ended())
    assert inspection_form._tab_for(made, None) == made[0][0]
    assert inspection_form._tab_for(made, ('', '')) == made[0][0]
    assert inspection_form._tab_for(made, ('Not A Part', '')) == made[0][0]


def test_an_anchor_names_the_end_as_well_as_the_part():
    """
    A riser carries a choke line at the box end and a choke line at the pin
    end. On the name alone the two shared an id, so a click on one scrolled
    to the other.
    """
    box = inspection_form.part_anchor('Choke Line', 'Box-End')
    pin = inspection_form.part_anchor('Choke Line', 'Pin-End')
    assert box != pin
    assert box == 'rec-part-box-end-choke-line'
    assert pin == 'rec-part-pin-end-choke-line'


def test_an_anchor_names_the_side_too_so_a_pair_has_no_duplicates():
    """In a pair both columns draw the same part, and getElementById
    answers with whichever came first."""
    now = inspection_form.part_anchor('Choke Line', 'Box-End', 'now')
    then = inspection_form.part_anchor('Choke Line', 'Box-End', 'then')
    assert now != then
    assert now.endswith('-now') and then.endswith('-then')
    made = a_pair()
    ids = [one.props['id'] for one in made.with_prop('id')
           if str(one.props['id']).startswith('rec-part-')]
    assert len(ids) == len(set(ids)), 'no id is drawn twice'


@pytest.mark.parametrize('side', ['', 'now'])
@pytest.mark.parametrize('end, tab', [('pin', 'Pin end'), ('box', 'Box end'),
                                      ('', 'Box end')])
def test_the_card_and_the_scroll_agree_about_the_anchor(side, end, tab):
    """
    The form scrolls itself. It is the code that drew the card, so it is
    the only place that knows which end and which side the card ended up
    on -- the caller was guessing from the part's name alone. With no end
    named it opens where the part is worst, which is the box end here.
    """
    held = two_ended()
    plan = inspection_form.pair_plan(held, None) if side else None
    made = drawn(lambda: inspection_form.inspection_page(
        held, None, side=side, plan=plan, open_at=('Choke Line', end)))
    opened, = [one for one in made.with_class('rec-tab') if 'on' in one.classes]
    assert made.words(opened)[0] == tab
    scrolled = [re.search(r"getElementById\('([^']+)'\)", one)
                for one in made.ran]
    wanted, = [one.group(1) for one in scrolled if one]
    card, = [one for one in made.with_class('rec-part')
             if one.props.get('id') == wanted]
    assert 'Choke Line' in made.markup(card)
