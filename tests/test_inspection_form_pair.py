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
from ui import inspection_form, record_window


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
    body = inspect.getsource(record_window.show)
    assert 'paired = older is not None' in body
    assert 'wide = PAIR_WIDE if paired else ONE_WIDE' in body
    assert body.index('wide =') < body.index('ui.card()')
    assert inspection_form.PAIR_WIDE > inspection_form.ONE_WIDE


def test_one_frame_holds_all_three_things_a_record_can_be():
    """
    A single inspection, a pair of them, and an assessment. Two tools open
    an inspection, and for one commit only one of them had a frame, so the
    other grew a smaller window of its own -- two answers to what an
    inspection looks like.
    """
    body = inspect.getsource(record_window.show)
    assert 'if body is not None:' in body, 'an assessment brings its own'
    assert 'elif paired:' in body
    assert 'inspection_page(held, api, open_at=open_at)' in body
    assert '_waiting()' in body and '_record_trouble(held)' in body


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
    assert 'the newer' in head, 'the newer one is marked'
    assert 'undated' in head, 'and a missing date says so'


def test_a_side_that_could_not_be_read_says_so_rather_than_sitting_empty():
    body = inspect.getsource(inspection_form.paired_pages)
    assert '_pane_trouble(' in body


# -- keeping step --------------------------------------------------------------

def test_the_pair_script_is_one_guarded_script():
    assert inspection_form.PAIR_JS.count('<script') == 1
    assert re.search(r'if \(window\.\w+\) \{ return; \}',
                     inspection_form.PAIR_JS)


def test_the_two_columns_share_one_scroller_rather_than_being_kept_in_step():
    """
    Two panes scrolling independently cannot be in step: whichever is
    followed is written a frame after the one that led, and a frame is
    exactly the lag that was reported. So there is nothing to synchronise
    -- both columns are inside the thing that scrolls, and the script that
    passed a scroll across is gone.
    """
    js = inspection_form.PAIR_JS
    assert "addEventListener('scroll'" not in js
    assert 'scrollTop' not in js
    css = inspection_form.PAIR_CSS
    assert '.rec-pair { display: grid' in css
    assert 'overflow-y: auto' in css, 'the pair is the scroller'
    assert '.rec-pair [data-rec-side] { max-height: none; overflow: visible; }'        in css, 'and a body inside it is not'


def test_the_dates_and_the_ends_stay_put_as_one_block():
    """
    What one scroller costs: the column heads would leave with the
    content. Three rows each sticking at its own offset arrived and left at
    three different moments as the content went under them -- frames
    appearing and disappearing -- and the offsets had to be guessed from
    the heights, a number that goes wrong the first time a name wraps.
    """
    css = inspection_form.PAIR_CSS
    assert '.rec-pair .rec-pane-top' in css
    assert 'position: sticky; top: 0;' in css
    for gone in ('.rec-pane-who { top:', '.rec-tabs { top:'):
        assert gone not in css, gone
    body = inspect.getsource(inspection_form.paired_pages)
    assert body.count("classes('rec-pane-top w-full')") == 2
    assert body.count('strip_into=top') == 2, 'the ends go in it too'


def test_both_columns_are_dressed_the_same():
    """
    The older one was given a quieter head to say which was which, and
    what that actually said was that the two halves of one window were two
    different kinds of thing. The words "the newer" mark it.
    """
    css = inspection_form.PAIR_CSS
    assert '.rec-pair > div.then .rec-pane-head {' not in css
    assert '.rec-pair > div.then .rec-pane-who {' not in css


def test_a_columns_dates_start_where_the_joint_number_starts():
    """
    Rather than against the edge of their column. The joint number is
    indented 40px by the window's own head, so the date, the kind, the
    state and the inspector under them take the same indent.
    """
    assert 'padding: 10px 40px 4px;' in inspection_form.PAIR_CSS
    assert 'padding: 0 40px 10px;' in inspection_form.PAIR_CSS,         'and the inspector under them'
    assert 'padding: 26px 40px 24px;' in inspection_form.CSS,         'which is where the joint number sits'


def test_a_columns_head_carries_no_fill_or_rule_of_its_own():
    """It is one sticky block now, and the block draws the rule."""
    css = inspection_form.PAIR_CSS
    at = css.index('.rec-pane-head {')
    said = css[at:css.index('}', at)]
    assert 'background' not in said
    assert 'border-bottom' not in said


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


def test_every_page_that_opens_the_form_takes_its_whole_head():
    """
    Three stylesheets and a zoom engine. Added by hand, Gap Analysis got
    two of the three, so a photograph opened onto a viewer with no engine
    behind it and no stage to draw on -- it never loaded. Both pages take
    the lot from one name now.
    """
    for dotted in ('features.analytics.page', 'features.gap.page'):
        text = inspect.getsource(__import__(dotted, fromlist=['x']))
        assert 'inspection_form.head_html()' in text, dotted
        assert 'inspection_form.body_html()' in text, dotted
        assert 'inspection_form.PAIR_CSS' not in text, dotted
        assert 'inspection_form.PAIR_JS' not in text, dotted


def test_the_pair_falls_to_one_column_on_a_narrow_page():
    assert '@media (max-width: 1100px)' in inspection_form.PAIR_CSS
    assert 'grid-template-columns: 1fr;' in inspection_form.PAIR_CSS


# -- built where there is a slot to build in -----------------------------------

def test_the_comparison_is_awaited_by_the_click_not_started_beside_it():
    """
    `step_task` detaches, and a detached task has no slot: ui.dialog()
    raised "the slot stack for this task is empty" and the window never
    appeared. NiceGUI awaits an event handler inside the client's context,
    which is where a dialog can be built.
    """
    body = inspect.getsource(record_view._compare_button)
    assert 'step_task(' not in body
    assert 'async def go(' in body
    assert "button.on('click', go)" in body
    calls = [one for one in inspect.getsource(record_view).splitlines()
             if 'step_task(' in one and not one.lstrip().startswith('#')]
    assert calls == [], calls


def test_both_panes_draw_the_same_parts_in_the_same_order():
    """
    Sorted worst-first by each pane, the two started on different parts and
    every card below sat against a different one -- which is the whole of
    what a comparison is for.
    """
    body = inspect.getsource(inspection_form.paired_pages)
    assert 'plan = pair_plan(newer, older)' in body
    assert body.count('plan=plan') == 2
    page = inspect.getsource(inspection_form.inspection_page)
    assert 'wanted = (plan or {}).get(name)' in page
    assert '_absent_card(shown, index)' in page


def test_a_part_one_visit_missed_is_drawn_as_a_gap_not_skipped():
    """Skipped, the rows below it on that side all shift up by one."""
    body = inspect.getsource(inspection_form._absent_card)
    assert 'Not recorded on this inspection' in body
    assert 'data-rec-card={index}' in body


def test_twin_cards_are_levelled_so_a_linked_scroll_means_something():
    js = inspection_form.PAIR_JS
    assert 'function level()' in js
    assert 'card.dataset.recCard' in js
    assert "card.style.minHeight = tall[at] + 'px'" in js
    assert 'RecPair' in js


def test_the_browser_says_when_a_card_changes_size():
    """
    Cards do not finish their size when drawn: photographs arrive after,
    a filled strip is taller than the one measured, a note wraps
    differently once its font loads. Waiting on `load` for every image was
    a guess at which of those mattered, and it was wrong -- panels stayed
    ragged until opening a photograph and closing it forced a reflow.
    """
    js = inspection_form.PAIR_JS
    assert 'new ResizeObserver(' in js
    assert "typeof ResizeObserver === 'undefined'" in js, 'and a way out'
    assert 'watching.observe(card)' in js
    assert 'watching.disconnect()' in js, 'the old cards go when a tab does'


def test_the_observer_does_not_wake_itself_for_ever():
    """Its callback changes heights, which is a resize."""
    js = inspection_form.PAIR_JS
    assert 'if (settling) { return; }' in js
    assert 'settling = true' in js
    assert js.count('requestAnimationFrame') >= 2, 'released after the frame'


def test_switching_an_end_watches_the_cards_that_replaced_the_old_ones():
    body = inspect.getsource(inspection_form.inspection_page)
    assert 'RecPair.watch(); RecPair.level();' in body


def test_the_pane_head_is_separate_children_so_its_gap_applies():
    """
    Emitted as one block of markup the spans were one flex child and the
    words ran together: "14 Jun 2026Annualthis one".
    """
    body = inspect.getsource(inspection_form.pane_head)
    assert body.count('ui.label(') >= 3
    head = body[:body.index('rec-pane-who')]
    assert 'ui.html(' not in head


def test_who_inspected_it_is_said_by_the_column_not_by_the_window():
    """
    The window's head carried one set of these, so a pair showed the newer
    inspection's inspector and date above both columns and the older one's
    above neither -- the head describing one of the two records under it.
    """
    body = inspect.getsource(inspection_form.pane_head)
    assert 'facts.inspector' in body and 'facts.approved_by' in body
    # The frame is handed no facts rows at all when it holds two.
    body = inspect.getsource(record_window.show)
    assert 'facts_rows if not paired else ()' in body
    head = inspect.getsource(record_window._head)
    assert 'if facts_rows:' in head


def test_the_compare_button_is_small_and_sits_on_the_far_left():
    """
    It is the thing somebody reaches for while reading the record, where
    the link out to an assessment's inspection is a way out of it.
    """
    body = inspect.getsource(record_view._compare_button)
    assert body.count('rec-btn rec-btn-sm') == 3,         'offered, disabled and turned off again'
    assert 'rec-btn-right' not in body
    extras = inspect.getsource(record_view._foot_extras)
    assert extras.index('_compare_button(') < extras.index(
        '_back_to_inspection(')
    assert '.rec-btn-out { margin-left: auto; }' in inspection_form.PAIR_CSS
    # The class goes on the element, not into the markup: `ui.html` wraps
    # what it is given in a div, and the div is the flex child. Written
    # inside the button it did nothing, and with one thing in the foot --
    # which is what Gap Analysis had -- Close sat on the left.
    body = inspect.getsource(record_window.show)
    assert ".classes('rec-btn-out')" in body
    assert 'rec-btn go rec-btn-out' not in body


def test_the_eyebrow_holds_the_rig_in_a_pair_rather_than_nothing():
    """
    It said the newer inspection's kind and state over both columns, where
    each column already says its own. Emptied it was a band of nothing
    above the joint number, so it holds the one fact both columns share
    and neither has room for.
    """
    head = inspect.getsource(record_window._head)
    assert head.index('rec-eyebrow') < head.index('if paired:')
    assert "ui.label('Rig')" in head
    assert "subject.rig or 'not named'" in head
    assert 'rec-facts' in head
    assert head.index('if facts_rows:') > head.index("ui.label('Rig')")


def test_a_pair_puts_nothing_to_the_right_and_leaves_no_room_for_it():
    body = inspect.getsource(record_window._head)
    assert 'elif paired and subject.rig:' not in body, 'it is the eyebrow now'
    css = inspection_form.PAIR_CSS
    assert '.rec-head-pair { justify-content: flex-start !important; gap: 0;'         in css


def test_a_records_state_reads_as_a_state_rather_than_as_grey_text():
    """Confirmed is the one that is good news, so it is coloured like it."""
    name, tint = inspection_form.state_words('CONFIRMED')
    assert name == 'Confirmed'
    assert tint == inspection_form.CONDITION_COLOURS[1]
    assert inspection_form.state_words('REJECTED')[1] ==         inspection_form.CONDITION_COLOURS[5]
    assert inspection_form.state_words('SOMETHING NEW')[0] == 'Something New'
    body = inspect.getsource(inspection_form.pane_head)
    assert 'name, tint = state_words(facts.state)' in body


# -- the photographs, both visits at one zoom -----------------------------------

def test_the_zoom_engine_is_one_per_stage_not_one_per_page():
    """
    It was a single closure over `pv-stage`, `pv-img` and `pv-level`, which
    is all a viewer showing one photograph needs. Two stages at once cannot
    share one set of ids or one scale.
    """
    from ui import photos
    assert 'function make(suffix)' in photos.CSS
    assert "getElementById('pv-stage' + suffix)" in photos.CSS
    assert 'function of(suffix)' in photos.CSS
    assert 'held[suffix] = make(suffix)' in photos.CSS


def test_the_single_viewer_still_calls_it_the_way_it_always_did():
    """No suffix is the stage called `pv-stage`, exactly as before."""
    from ui import photos
    assert "suffix = suffix || ''" in photos.CSS
    body = inspect.getsource(photos._photo_viewer)
    assert "id=\"pv-stage\"" in body
    assert "PV.show(" in body


def test_the_controls_drive_both_stages():
    """
    A seal a year apart is worth looking at at one magnification, and
    driving the two apart is a thing somebody would have to keep undoing.
    """
    from ui import photos
    assert "function each(what, arg)" in photos.CSS
    body = inspect.getsource(photos.photo_compare)
    for one in ("PV.each('step', 1/1.4)", "PV.each('step', 1.4)",
                "PV.each('fit')", "PV.each('actual')"):
        assert one in body, one


def test_the_arrows_are_per_side_because_the_photographs_are_not_pairs():
    """
    Four shots of a box end and two of the same box end a year later are
    not four pairs.
    """
    from ui import photos
    body = inspect.getsource(photos.photo_compare)
    assert '_step(s, -1)' in body and '_step(s, 1)' in body
    step = body[body.index('def _step('):]
    assert 'held[suffix] = (held[suffix] + by) % len(mine)' in step


def test_a_visit_with_no_photographs_of_that_part_says_so():
    """A part nobody photographed on one visit is itself worth seeing."""
    from ui import photos
    body = inspect.getsource(photos.photo_compare)
    assert 'No photographs on this visit' in body


def test_a_photograph_in_a_pair_opens_beside_the_same_part_a_year_apart():
    from ui import photos
    body = inspect.getsource(photos.photo_gallery)
    assert 'if twin is not None:' in body
    assert 'await photo_compare(' in body
    assert "part.photographs if side == 'then'" in body, \
        'older on the left whichever pane was clicked'


def test_the_twin_of_each_part_is_worked_out_once_for_both_panes():
    body = inspect.getsource(inspection_form.paired_pages)
    assert 'mine = _by_plain(newer)' in body
    assert 'theirs = _by_plain(older)' in body
    assert 'twins=mine' in body and 'twins=theirs' in body
    keyed = inspect.getsource(inspection_form._by_plain)
    assert 'plain(part.name)' in keyed, 'keyed as the plan keys them'


def test_the_two_visits_are_labelled_by_their_dates():
    body = inspect.getsource(inspection_form.paired_pages)
    assert "said = (older_facts.when or 'earlier'" in body
    assert 'pair_said=said' in body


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

def test_the_thumbnail_goes_up_while_the_full_one_is_fetched():
    """
    Merit sends the real thing at several megabytes, and that was several
    seconds of an empty stage. The strip already holds the thumbnail before
    anything is clicked, so the window has a picture in it at once.
    """
    from ui import photos
    for name in ('_photo_viewer', 'photo_compare'):
        body = inspect.getsource(getattr(photos, name))
        assert 'small = held_token(shot, api=api)' in body, name
        assert 'PV.show' in body
        assert body.index('small = held_token(shot, api=api)') < body.index(
            'await photo_token(api, shot, thumb=False)'), name


def test_the_cached_address_is_looked_up_without_fetching_anything():
    from ui import photos
    body = inspect.getsource(photos.held_token)
    assert 'await' not in body
    assert '_PHOTO_IDS.get(' in body
    assert photos.held_token({}) is None, 'no id, no address'
    assert photos.held_token({'id': 'never-seen'}) is None


def test_the_photographs_either_side_are_fetched_once_this_one_is_up():
    """
    Stepping through a component's photographs is the common thing to do
    here, and each step was a full download somebody waited for.
    """
    from ui import photos
    body = inspect.getsource(photos.warm)
    assert 'at + step' in body and 'at - step' in body
    assert '0 <= index < len(attachments)' in body, 'and not off either end'
    for name in ('_photo_viewer', 'photo_compare'):
        assert 'step_task(warm(' in inspect.getsource(getattr(photos, name))


# -- welds and NDT are not drawn at all ----------------------------------------

def test_the_form_drops_the_parts_the_comparison_drops():
    """
    They are graded from scan results rather than from what an inspector
    can see, so in a visual form they are rows nobody reads -- and the
    comparison beside this one has been dropping them since it was asked
    to. One rule, so the two cannot disagree about what a joint is made of.
    """
    import copy
    import json
    import pathlib
    from domain.model import Inspection

    raw = json.loads((pathlib.Path(__file__).parent / 'fixtures'
                      / 'get_inspection_full.json').read_text())
    body = raw.get('data', raw)
    body = body.get('inspection', body)
    body['components']['mainTube']['subComponents']['weldA'] = {
        'name': 'Weld A Pin-End', 'condition': {'id': '2'}}
    held = Inspection.from_merit(copy.deepcopy(raw))

    names = [one.name for one in held.sub_components]
    assert 'NDT' in names and 'Weld A Pin-End' in names, 'Merit sends them'

    kept = [one for one in names if not inspection_form.is_skipped(one)]
    assert 'NDT' not in kept
    assert 'Weld A Pin-End' not in kept
    assert 'Riser Hardware' in kept


def test_the_page_reads_the_one_skip_rule_rather_than_its_own():
    from domain import comparison
    assert inspection_form.is_skipped is comparison.is_skipped
    body = inspect.getsource(inspection_form.inspection_page)
    assert 'if not is_skipped(one.name)' in body


def two_ended():
    """
    An inspection of a riser with a choke line at each end, a photograph
    on each, a weld and an NDT row. The shape that found both faults.
    """
    import copy
    import json
    import pathlib
    from domain.model import Inspection

    raw = json.loads((pathlib.Path(__file__).parent / 'fixtures'
                      / 'get_inspection_full.json').read_text())
    body = raw.get('data', raw)
    body = body.get('inspection', body)
    body['components']['box']['subComponents']['chokeLine']['attachments'] = [
        {'id': 'box-choke', 'originalFilename': 'box.jpg'}]
    body['components']['pin']['subComponents']['chokeLine'] = {
        'name': 'Choke Line', 'condition': {'id': '2'},
        'attachments': [{'id': 'pin-choke', 'originalFilename': 'pin.jpg'}]}
    body['components']['mainTube']['subComponents']['weldA'] = {
        'name': 'Weld A Pin-End', 'condition': {'id': '2'}}
    return Inspection.from_merit(copy.deepcopy(raw))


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


def test_the_card_looks_its_twin_up_by_end_and_name():
    body = inspect.getsource(inspection_form.inspection_page)
    assert 'twin=(twins or {}).get(\n' in body or \
        "(plain(part.component), key)" in body


def test_both_pages_pair_photographs_the_same_way():
    """
    There is one `paired_pages`, so Gap Analysis and the analytics rail
    cannot differ about which photograph answers which.
    """
    for dotted, opener in (('features.analytics.record_view', 'paired_pages'),
                           ('features.gap.page', 'paired_pages')):
        module = __import__(dotted, fromlist=['x'])
        text = inspect.getsource(module)
        assert opener not in text or 'inspection_form' in text
    assert 'paired_pages' in inspect.getsource(record_window.show)


def test_the_inspector_row_is_ruled_off_from_the_ends_below_it():
    css = inspection_form.PAIR_CSS
    assert '.rec-pair .rec-pane-who { border-bottom: 1px solid var(--border); }'\
        in css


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


def test_the_card_and_the_scroll_agree_about_the_anchor():
    """
    The form scrolls itself now. It is the code that drew the card, so it
    is the only place that knows which end and which side the card ended
    up on -- the caller was guessing from the part's name alone.
    """
    card = inspect.getsource(inspection_form._component_card)
    assert 'part_anchor(part.name, part.component, side)' in card
    scroll = inspect.getsource(inspection_form._scroll_to_part)
    assert 'part_anchor(found.name, found.component, side)' in scroll
    page = inspect.getsource(inspection_form.inspection_page)
    assert '_scroll_to_part(open_at, dict(made)[name], side)' in page


def test_the_end_the_drawing_showed_travels_with_the_part():
    from features.analytics.workspace import fleet
    body = inspect.getsource(fleet._open_part)
    assert "side = state.get('proto_side') or 'worst'" in body
    assert "end=side if side in ('box', 'pin') else ''" in body
