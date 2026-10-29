"""
The page's state machine: what it throws away, and when.

This tool only reads, so nothing here can delete or overwrite anything in
Merit. What it can still do is show one site's joints under another
site's name, or let a workbook be exported from figures that were
gathered under a different rule. Both come from the same mistake -- keeping
what was found after the question changed -- and both are tested for here.
"""

import asyncio
import inspect
from typing import Dict

from domain import comparison as compare
from features.gap import page

A_SITE = 'site-a'
B_SITE = 'site-b'
ROSTER = {A_SITE: 'Deepwater Luanda', B_SITE: 'Constellation Brava Star'}


class Quiet:
    """An element that is alive and draws nothing."""

    client = object()

    def __init__(self):
        self.value = None
        self.text = ''

    def clear(self):
        pass

    def set_value(self, value):
        self.value = value

    def set_text(self, text):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def a_gap(rid: str, worse: bool = True, **kw) -> compare.Gap:
    shift = compare.Shift('Box-End', 'Riser Hardware', 2, 4,
                          compare.WORSE if worse else compare.SAME,
                          notes=kw.get('notes', ''),
                          notes_before=kw.get('notes_before', ''))
    return compare.Gap(riser_id=rid, joint=rid.upper(), serial='S',
                       site='A rig', latest=compare.Seen('i2'),
                       previous=compare.Seen('i1'), shifts=[shift])


class Deaf:
    """A site picker that records what it was set to and draws nothing."""

    def __init__(self):
        self.chosen = [A_SITE]

    def set(self, chosen):
        self.chosen = list(chosen)


def a_page(**more) -> Dict:
    state = page._fresh()
    state.update({
        'sites': [A_SITE], 'found': True, 'picker': Deaf(),
        'gaps': [a_gap('r1'), a_gap('r2', worse=False)],
        'pairing': compare.Pairing([], []),
        'right': Quiet(), 'find_el': Quiet(), 'sites_el': Quiet(),
        'site_note': Quiet(), 'find_note': Quiet(), 'bar': Quiet(),
        'confirmed_box': Quiet(),
    })
    state.update(more)
    return state


def hushed(fn, *args, **kw):
    """Run something that draws, with the drawing turned off."""
    was = (page._draw_right, page._draw_find, page._draw_bar)
    page._draw_right = page._draw_find = page._draw_bar = lambda st: None
    try:
        return fn(*args, **kw)
    finally:
        (page._draw_right, page._draw_find, page._draw_bar) = was


# -- what is shown and what it is about must be the same site -------------

def test_choosing_other_sites_throws_away_what_was_found():
    """
    Two clicks, no race. The table went on showing one rig's joints while
    the panel named another, and the export would have carried the first
    rig's findings under the second one's filename.
    """
    state = a_page()
    hushed(page._sites_changed, state, [B_SITE])
    assert state['sites'] == [B_SITE]
    assert state['gaps'] == []
    assert state['found'] is False
    assert state['pairing'] is None
    assert state['out'] == set()


def test_choosing_no_site_at_all_throws_it_away_too():
    state = a_page()
    hushed(page._sites_changed, state, [])
    assert state['sites'] == [] and state['gaps'] == []


def test_the_house_picker_is_what_chooses_them():
    """
    The same picker as the NDT loader and the bolts page, so a site is
    chosen the same way in every tool. It also means the id is checked
    against the roster there rather than trusted here.
    """
    source = inspect.getsource(page)
    assert 'sitepicker.Picker(' in source
    assert 'sitepicker.JS + WIRING' in source, 'and its script is on the page'


def test_a_read_that_lands_after_the_sites_moved_is_dropped():
    """Its answer is about somewhere else."""
    body = inspect.getsource(page._read)
    assert "asked_for = list(state['sites'])" in body
    assert "if state.get('sites') != asked_for:" in body
    assert 'inspection_rows(asked_for)' in body


# -- and the same rule ---------------------------------------------------------

def test_changing_which_inspections_count_throws_away_the_pairs():
    """
    The rule decides which two inspections each joint is compared by, so
    what is on screen was paired under the old one. In places it is a
    different pair; in places a different joint entirely.
    """
    state = a_page()
    hushed(page._confirmed_changed, state, False)
    assert state['confirmed_only'] is False
    assert state['gaps'] == [] and state['found'] is False


def test_the_rule_cannot_be_changed_part_way_through_a_read():
    """And the box goes back, rather than sitting there describing a read
    it had no part in."""
    state = a_page(busy='reading', confirmed_only=True)
    state['confirmed_box'].value = False
    hushed(page._confirmed_changed, state, False)
    assert state['confirmed_only'] is True
    assert state['confirmed_box'].value is True
    assert state['gaps'] != []


# -- a run must be stoppable, and Start over must stop it ---------------------

def test_start_over_stops_a_read_rather_than_freeing_it():
    state = a_page()
    stopper = state['stopper'] = {'stop': False}
    state['busy'] = 'reading'
    hushed(page._reset, state)
    assert stopper['stop'] is True
    assert state['sites'] == [] and state['gaps'] == []
    assert state['picker'].chosen == [], 'and the picker is emptied with it'


def test_stop_reaches_a_run_that_has_already_started():
    state = a_page()
    stopper = state['stopper'] = {'stop': False}
    page._stop(state)
    assert stopper['stop'] is True


def test_the_loop_reads_the_flag_it_was_handed_not_the_one_in_state():
    """
    Start over empties the state dict. A loop reading its flag from there
    would find False, carry on, and leave nothing on screen saying so.
    """
    body = inspect.getsource(page._read)
    assert "stopper = state['stopper'] = {'stop': False}" in body
    assert "if stopper['stop']:" in body


def test_a_second_read_cannot_start_on_top_of_the_first():
    state = a_page(busy='reading')
    before = dict(state)
    page._read(state)
    assert state['busy'] == before['busy'] and state['stopper'] is None


def test_reading_without_a_site_does_nothing():
    state = a_page(sites=[])
    page._read(state)
    assert state['busy'] == ''


# -- which joints go in the file ----------------------------------------------

def test_a_joint_left_out_is_left_out_of_what_is_counted():
    state = a_page()
    hushed(page._tick, state, 'r1')
    assert state['out'] == {'r1'}
    assert [g.riser_id for g in page._wanted(state)] == ['r2']
    hushed(page._tick, state, 'r1')
    assert page._wanted(state) == state['gaps'], 'and ticking puts it back'


def test_the_header_box_leaves_every_joint_out_or_puts_them_all_back():
    state = a_page()
    hushed(page._tick_all, state, 0)
    assert page._wanted(state) == []
    hushed(page._tick_all, state, 1)
    assert len(page._wanted(state)) == 2


def test_put_them_all_back_does():
    state = a_page(out={'r1', 'r2'})
    hushed(page._put_back, state)
    assert state['out'] == set()


def test_nothing_ticked_writes_no_file():
    """The button is drawn disabled; the path refuses as well."""
    state = a_page(out={'r1', 'r2'})
    wrote = []
    was = page.ui
    page.ui = type('U', (), {'download': staticmethod(
        lambda *a, **k: wrote.append(a))})
    try:
        import asyncio
        asyncio.run(page._export(state))
    finally:
        page.ui = was
    assert wrote == []


def test_the_export_is_handed_exactly_what_is_ticked():
    body = inspect.getsource(page._export)
    assert 'kept = _wanted(state)' in body
    assert 'export.write(site, kept,' in body


# -- what a page may not do ----------------------------------------------------

def test_the_markup_a_row_is_made_of_closes_itself():
    """
    Every row is one string of HTML. A div left open does not fail: the
    browser closes it wherever the chunk ends, and whatever came next --
    the bar, the next row -- silently moves outside the box it was meant to
    be in. It is a bug that only ever shows up on screen, so it is counted
    here instead.
    """
    gap = a_gap('r1')
    for name, markup in (('row', page._row(gap, False)),
                         ('row left out', page._row(gap, True)),
                         ('badges', page._badges(gap)),
                         ('detail', page._detail(gap)),
                         ('chip', page._chip(4)),
                         ('chip, not reached', page._chip(0)),
                         ('chip, absent', page._chip(None))):
        assert markup.count('<div') == markup.count('</div>'), name
        assert markup.count('<span') == markup.count('</span>'), name
        assert markup.count('<button') == markup.count('</button>'), name


def test_a_row_carries_what_the_browser_search_matches_on():
    markup = page._row(a_gap('r1'), False)
    assert 'data-hay="r1 s ' in markup.lower()
    assert 'data-ig-row' in markup and 'data-ig-open' in markup


def test_the_browser_half_is_one_guarded_script():
    assert page.WIRING.count('<script') == 1
    assert 'if (window.igWired) { return; }' in page.WIRING


def test_a_tick_does_not_also_open_the_row_it_is_inside():
    """
    The tick sits inside the row, and the row opens on click. Without the
    handler answering the tick first and stopping, leaving a joint out also
    unfolded it.
    """
    at_tick = page.WIRING.index("data-ig-tick]")
    at_open = page.WIRING.index("data-ig-open]")
    assert at_tick < at_open
    assert 'e.stopPropagation();' in page.WIRING


# -- both inspectors' words, each against its own date ------------------------

def test_the_panel_shows_both_notes_labelled_by_when_they_were_written():
    """
    Two notes with no labels read as one long note somebody has to guess
    the halves of. The dates are what make them then and now.
    """
    gap = a_gap('r1', notes='crack, 40mm, monitored',
                notes_before='slight crack at booster line pocket')
    markup = page._part_line(gap.shifts[0], '12 Mar 24', '08 Jan 26')
    assert 'crack, 40mm, monitored' in markup
    assert 'slight crack at booster line pocket' in markup
    assert '08 Jan 26' in markup and '12 Mar 24' in markup
    assert markup.index('08 Jan 26') < markup.index('12 Mar 24'), (
        'newest first: it is what somebody is looking for')


def test_a_note_copied_forward_unchanged_is_written_once():
    """
    An inspector who copied the note forward is not saying it twice, and
    printing it twice reads as though something had changed.
    """
    same = 'Condition 3: galling on through bore'
    markup = page._part_line(
        a_gap('r1', notes=same, notes_before=same).shifts[0],
        '12 Mar 24', '08 Jan 26')
    assert markup.count('galling on through bore') == 1
    assert 'both' in markup


def test_a_part_nobody_wrote_a_note_against_gets_no_note_block():
    markup = page._part_line(a_gap('r1').shifts[0], 'then', 'now')
    assert 'class="nt"' not in markup


def test_a_note_block_closes_its_own_markup():
    gap = a_gap('r1', notes='one', notes_before='two')
    markup = page._part_line(gap.shifts[0], 'then', 'now')
    assert markup.count('<div') == markup.count('</div>')
    assert markup.count('<span') == markup.count('</span>')


def test_the_detail_labels_the_notes_with_the_two_inspection_dates():
    body = inspect.getsource(page._detail)
    assert 'gap.previous.short_day' in body
    assert 'gap.latest.short_day' in body


# -- the way into the inspection form ------------------------------------------

def test_a_joints_dates_are_the_way_into_the_form():
    """
    The comparison says which parts moved; the form is the rest of the
    answer. It is the same form the analytics record window draws, out of
    ui/, so a joint is not looked at two different ways depending on which
    page found it.
    """
    markup = page._row(a_gap('r1'), False)
    assert 'data-ig-form="r1"' in markup
    assert 'side by side' in markup, 'and says what it will open'
    assert markup.count('<button') == markup.count('</button>')
    assert markup.count('<div') == markup.count('</div>')


def test_opening_the_form_does_not_also_unfold_the_row():
    """
    The dates sit inside the row, and the row opens on click. Answered
    before the row and stopped, or one click would do both.
    """
    at_form = page.WIRING.index('data-ig-form]')
    at_open = page.WIRING.index('data-ig-open]')
    assert at_form < at_open
    assert page.WIRING.count('e.stopPropagation();') >= 3


def test_a_joint_nobody_is_showing_opens_nothing():
    """The id arrives from the browser, so it is looked up rather than used."""
    state = a_page()
    asyncio.run(page._open_form(state, 'not-a-riser'))
    assert state.get('form_busy') in (None, False)


def test_a_second_open_cannot_start_while_the_first_is_reading():
    state = a_page(form_busy=True)
    asyncio.run(page._open_form(state, 'r1'))
    assert state['form_busy'] is True, 'and the first read is left alone'


def test_the_form_is_opened_inside_the_click_rather_than_beside_it():
    """
    A dialog built from a task NiceGUI did not await has no slot to be
    built in: "the slot stack for this task is empty", raised out of
    ui.dialog(), with the window never appearing. An event handler's own
    coroutine keeps the client's context across its awaits.
    """
    assert inspect.iscoroutinefunction(page._open_form)
    body = inspect.getsource(page._open_form)
    assert 'asyncio.create_task' not in body
    assert 'await asyncio.to_thread' in body


def test_the_inspections_are_read_again_rather_than_kept():
    """
    Keeping a hundred joints' worth of inspections -- every reading and
    every attachment on both visits -- to save two requests on the few
    somebody opens is the wrong side of that trade.
    """
    body = inspect.getsource(page._open_form)
    assert 'api.get_inspection_detail(one) for one in wanted' in body
    assert 'asyncio.to_thread' in body


def test_either_inspection_can_be_opened_on_its_own():
    """
    A date opens that inspection; the pair between them opens both. One
    control for all three was a guess at which was wanted.
    """
    body = inspect.getsource(page._open_form)
    assert "rid, _, which = str(said or '').partition('|')" in body
    assert "[gap.latest.id] if which == 'now'" in body
    assert "[gap.previous.id] if which == 'then'" in body
    markup = page._row(a_gap('r1'), False)
    assert 'data-ig-form="r1|then"' in markup
    assert 'data-ig-form="r1|now"' in markup
    assert 'data-ig-form="r1"' in markup


def test_gap_opens_the_same_window_the_analytics_rail_does():
    """
    Two windows for one record is two answers to what an inspection looks
    like. This page had a smaller frame of its own for a commit.
    """
    body = inspect.getsource(page._draw_form)
    assert 'record_window.show(' in body
    assert 'record_window.page_root()' in body
    assert 'ui.dialog()' not in body, 'the frame builds the dialog'
    assert 'rec-bar' not in body, 'and the bar'


def test_a_single_inspection_still_gets_its_facts_in_the_head():
    """
    They belong to a column only when there are two columns. With one
    record under it the head is the place for them.
    """
    body = inspect.getsource(page._draw_form)
    assert 'facts_rows=() if both else (' in body


def test_a_second_window_replaces_the_first_rather_than_stacking():
    """
    Two windows left the one underneath showing a joint somebody had
    stopped looking at.
    """
    body = inspect.getsource(page._draw_form)
    assert "state.pop('form_dialog', None)" in body
    assert 'previous.delete()' in body


def test_the_newer_inspection_is_handed_over_as_the_newer_one():
    body = inspect.getsource(page._draw_form)
    assert 'facts=_facts(gap.latest)' in body
    assert 'older_facts=_facts(gap.previous) if both else None' in body


def test_the_page_carries_everything_the_form_needs():
    """
    Adding its parts by hand is how this page came to have the stylesheet
    and not the zoom engine, so a photograph opened onto a viewer with
    nothing behind it and never loaded.
    """
    source = inspect.getsource(page)
    assert 'inspection_form.head_html()' in source
    assert 'inspection_form.body_html()' in source


def test_the_form_looks_the_same_wherever_it_was_opened_from():
    """
    A form opened from this page and one opened from the analytics rail
    should not differ. Both go through record_window.show, and this page
    hands it the same four facts and the same foot control.
    """
    body = inspect.getsource(page._draw_form)
    assert "('Inspector'" in body and "('Approved by'" in body
    assert "('Dated'" in body and "('Rig'" in body
    assert 'foot=lambda dialog: _form_foot(' in body


def test_a_single_inspection_can_be_paired_and_a_pair_put_back_to_one():
    foot = inspect.getsource(page._form_foot)
    assert 'Show just this one' in foot
    assert 'Compare with previous' in foot
    assert foot.index('if both:') < foot.index('Compare with previous')


def test_the_confirmer_is_carried_as_well_as_the_inspector():
    """
    Who inspected it and who accepted the finding are two questions, and a
    form answering one of them invites the wrong answer to the other. The
    search row has both; only one was being read.
    """
    from domain import comparison
    seen = comparison._seen_of({
        'id': 'i1', 'dateCreated': 100, 'createdBy': 'Dinmukhammed Abdimash',
        'confirmedBy': 'David Alatorre', 'status': {'name': 'CONFIRMED'},
        'type': {'name': 'Annual'}})
    assert seen.by == 'Dinmukhammed Abdimash'
    assert seen.confirmed_by == 'David Alatorre'
    facts = page._facts(seen)
    assert facts.inspector == 'Dinmukhammed Abdimash'
    assert facts.approved_by == 'David Alatorre'


# -- a number that explains itself ---------------------------------------------

def test_every_figure_on_the_panel_says_what_it_counts():
    """
    A number on its own is a number somebody has to guess at, and three of
    these four are easy to guess wrong -- "parts not reached" most of all,
    which reads as good news and is the opposite of it.
    """
    assert set(page.FIGURE_WHY) == {'risers', 'worsened', 'blocked', 'lone'}
    for key, why in page.FIGURE_WHY.items():
        assert len(why) > 40, key
    assert 'not an improvement' in page.FIGURE_WHY['blocked'].lower()
    assert 'Access Not Permitted' in page.FIGURE_WHY['blocked']
    assert 'Higher is worse' in page.FIGURE_WHY['worsened']
    assert 'nothing to compare' in page.FIGURE_WHY['lone']
    body = inspect.getsource(page._figures)
    assert 'title="{html.escape(why)}"' in body
    assert body.count('FIGURE_WHY[') == 4


def test_the_figures_look_like_something_worth_hovering():
    from features.gap import look
    assert '.ig-stat { background: var(--surface); padding: 12px 16px;' \
        ' cursor: help; }' in look.CSS


# -- the actions are in the head, and the foot is empty ------------------------

def test_what_can_be_done_to_the_list_is_in_the_head_of_it():
    """
    It was a strip along the foot. The count said how many joints were
    ticked, which the ticks already say, and the export button sat at the
    bottom of a list somebody had scrolled to the end of to reach it.
    """
    body = inspect.getsource(page._rows)
    assert "state['bar'] = ui.element('div').classes('ig-head-acts')" in body
    assert body.index("ndt-panel-head") < body.index("state['bar']")
    assert 'ig-bar' not in body


def test_the_foot_of_the_table_is_gone_entirely():
    source = inspect.getsource(page)
    for gone in ('ig-bar', 'ig-big', 'ig-bar-words', 'ig-bar-acts'):
        assert gone not in source, gone
    from features.gap import look
    assert 'ig-bar' not in look.CSS


def test_the_search_box_is_not_redrawn_when_a_joint_is_ticked():
    """Rebuilt under the pointer it loses the caret somebody is typing in."""
    rows = inspect.getsource(page._rows)
    bar = inspect.getsource(page._draw_bar)
    assert 'data-ig-look' in rows
    assert 'data-ig-look' not in bar


def test_the_head_carries_the_export_and_the_way_back():
    bar = inspect.getsource(page._draw_bar)
    assert 'data-ig-export' in bar
    assert 'data-ig-putback' in bar
    assert 'ig-act go' in bar, 'the export is the one being offered'
    assert 'joint' in bar, 'and says how many it will write'


def test_there_is_nothing_at_all_under_the_rows():
    """
    The colour key went with the action strip. The chips are the app's own
    now and each carries its wording on hover, so a key was a second
    answer to a question already answered in place.
    """
    body = inspect.getsource(page._rows)
    assert 'ig-legend' not in body
    assert body.rstrip().endswith('_draw_bar(state)')
    from features.gap import look
    assert 'ig-legend' not in look.CSS
    assert 'ig-hint' not in look.CSS


def test_how_to_open_a_thing_is_said_beside_the_panels_name():
    """
    Matched on one line of the source, not on the phrase: the note is
    written across two string literals, so the sentence a reader sees is
    not a substring of the code that writes it.
    """
    body = inspect.getsource(page._rows)
    assert 'ndt-panel-note' in body
    assert 'a date opens that ' in body
    assert 'opens what moved' in body
    assert body.index('ndt-panel-note') < body.index("state['bar']")


# -- how far through somebody is ------------------------------------------------

def test_a_step_is_grey_until_its_step_has_been_done():
    # The same helper the numbered bands on COS, Databook and Disposition
    # draw, so one step number cannot start meaning two things.
    assert 'ndt-step todo' in page.step_html(1, False)
    assert '>1<' in page.step_html(1, False)
    assert 'todo' not in page.step_html(2, True)


def test_the_steps_mark_themselves_off_as_somebody_gets_through_them():
    """
    Numbered because each is gated by the one before it: no read without a
    site, nothing to tick or export without a read. The same test the NDT
    rail and the bolts sheet are numbered by.
    """
    state = a_page(sites=[], found=False)
    state['site_step'] = Quiet()
    state['read_step'] = Quiet()
    page._draw_steps(state)
    assert 'todo' in state['site_step'].content
    assert 'todo' in state['read_step'].content

    state['sites'] = [A_SITE]
    page._draw_steps(state)
    assert 'todo' not in state['site_step'].content, 'a site is chosen'
    assert 'todo' in state['read_step'].content, 'but nothing read yet'

    state['found'] = True
    page._draw_steps(state)
    assert 'todo' not in state['read_step'].content


def test_the_number_is_an_element_the_page_holds():
    """
    A head drawn once with a number written into it stays grey however far
    somebody gets -- which is the fault the NDT rail carries a note about.
    """
    site = inspect.getsource(page._site_panel)
    read = inspect.getsource(page._read_panel)
    assert "state['site_step'] = ui.html(step_html(1, False))" in site
    assert "state['read_step'] = ui.html(step_html(2, False))" in read
    assert site.index("state['site_step']") < site.index('ndt-panel-name')


def test_every_move_forward_marks_the_steps_off():
    """
    A site chosen, a read finished, a start over: all of them come through
    the one place, so the steps are marked there rather than at each.
    """
    body = inspect.getsource(page._draw_find)
    assert '_draw_steps(state)' in body
    assert body.index('_draw_steps(state)') < body.index("state.get('find_el')")


def test_the_two_steps_are_the_two_that_are_gated():
    """
    And no more. Ticking joints has no order -- it is a workspace, like the
    narrowing on the bolts inspections page, which is not numbered for the
    same reason.
    """
    assert page.STEPS == (('site_step', 1), ('read_step', 2))
