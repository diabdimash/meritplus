"""
The Bolts & Inserts page, as markup.

The rows, the bar, the run and the outcome are drawn as markup by functions
that call `ui.html` and nothing else, so they are captured and read here
without a browser. What is checked is what a person is told and what stands
between them and the request: the whole-list gate, the sentence, the typed
number, and that every button the page draws is listened for at both ends.
"""

import json
import pathlib
from datetime import datetime

import nicegui

from bolts_drawn import data_attributes, draw_page, emitted, listened_for
from features.bolts import finder, page

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
SEARCH = json.loads((FIXTURES / 'search_bolts_inspections.json').read_text())


class Capture:
    def __init__(self):
        self.out = []

    def html(self, markup):
        self.out.append(markup)
        return self

    def element(self, *_a, **_k):
        return self

    def classes(self, *_a, **_k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def clear(self):
        pass

    @property
    def client(self):
        return object()


def grab(fn, *args):
    cap = Capture()
    was, page.ui = page.ui, cap
    try:
        fn(*args)
    finally:
        page.ui = was
    return ''.join(cap.out)


def a_state(**more):
    state = page._fresh()
    state['rows'] = finder.read_all(SEARCH['inspections'])
    state['found'] = True
    state['whole'] = True
    state['sites'] = ['c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62']
    state.update(more)
    return state


# -- the group -------------------------------------------------------------

def test_the_group_is_the_rows_less_dates_narrowing_and_exclusions():
    state = a_state()
    assert len(page._group(state)) == 2
    state['off']['status'].add('CONFIRMED')
    assert page._group(state) == []
    state['off']['status'].clear()
    state['excluded'] = {state['rows'][0].id}
    assert len(page._deletable(state)) == 1


def test_rows_sort_by_the_column_asked_for():
    rows = finder.read_all(SEARCH['inspections'])
    by_serial = page._ordered(rows, 'serial', False)
    assert [r.serial for r in by_serial] == ['PE 30-018', 'PE 42-015']
    assert [r.serial for r in page._ordered(rows, 'serial', True)] == \
        ['PE 42-015', 'PE 30-018']


# -- the rows ---------------------------------------------------------------

def test_every_row_carries_its_tick_and_what_the_search_reads():
    html = grab(page._draw_rows, a_state())
    assert html.count('data-bi-row=') == 2
    assert html.count('data-bi-tick=') == 2
    assert 'data-bi-tickall="0"' in html, 'all on: a click leaves all out'
    assert 'data-hay="' in html and 'pe 42-015' in html
    assert 'BlackRhino Off' in html
    assert '<span class="bi-status confirmed">Confirmed</span>' in html


def test_a_row_left_out_is_struck_through_not_hidden():
    state = a_state()
    state['excluded'] = {state['rows'][0].id}
    html = grab(page._draw_rows, state)
    assert 'class="bi-row out"' in html
    assert 'Put 1 back' in html
    assert '2 found, 1 still in the group' in html


def test_every_row_is_drawn_however_many():
    """
    Markup rows are cheap; it is a control per row that stalls a page. A cap
    of three hundred hid the rows that would be deleted with the rest.
    """
    rows = finder.read_all(SEARCH['inspections'] * 600)
    state = a_state(rows=rows)
    html = grab(page._draw_rows, state)
    assert html.count('data-bi-row=') == 1200
    assert '1,200 rows, all drawn' in html


def test_the_ticks_are_the_site_pickers_box():
    """So the two lists look like one tool, and the header box can be
    ticked back: the browser flips a class, never a character."""
    state = a_state()
    state['excluded'] = {state['rows'][0].id}
    html = grab(page._draw_rows, state)
    assert html.count('<span class="ndt-tick on"></span>') == 1, 'one row on'
    assert html.count('<span class="ndt-tick"></span>') == 2, \
        'the other row and the header, off'
    assert '&#9745;' not in html and '&#9744;' not in html
    assert 'data-bi-tickall="1"' in html, 'one out: a click puts all back'
    # The convention the drawn markup and the browser's handler share:
    # "1" on the header box means the click puts every row back. Drawn the
    # other way round, the first click would do the opposite of the box.
    assert "dataset.biTickall === '1'" in page.WIRING


# -- the bar and its gate ---------------------------------------------------

def test_the_bar_says_the_number_and_offers_delete_only_when_whole():
    state = a_state()
    state['bar'] = Capture()
    html = grab(page._draw_bar, state)
    assert '<span class="bi-big">2</span>' in html
    assert 'data-bi-delete' in html and 'Delete 2...' in html
    assert 'data-bi-export' in html


def test_a_short_list_withholds_delete_and_offers_to_read_again():
    """
    Deleting a page of the answer and reporting the site clean is the one
    outcome this tool must never produce.
    """
    state = a_state(whole=False, trouble='counts 1,038 and serves 100.')
    state['bar'] = Capture()
    html = grab(page._draw_bar, state)
    assert 'data-bi-delete' not in html
    assert 'Read it again' in html and 'data-bi-find' in html
    assert 'counts 1,038 and serves 100.' in html
    assert 'withheld until a read completes' in html


def test_the_bar_counts_what_was_left_out_by_hand():
    state = a_state()
    state['excluded'] = {state['rows'][0].id}
    state['bar'] = Capture()
    html = grab(page._draw_bar, state)
    assert '<span class="bi-big">1</span>' in html
    assert 'after 1 left out by hand' in html


def test_the_request_is_refused_without_the_whole_list():
    state = a_state(whole=False)
    page._delete_all(state, page._deletable(state))
    assert state['busy'] == '' and state['run'] is None


# -- the run and the outcome ------------------------------------------------

def test_the_run_says_how_far_and_what_was_refused():
    rows = finder.read_all(SEARCH['inspections'])
    state = a_state(busy='deleting', run={
        'total': 40, 'current': 'PE 42-015',
        'done': [(rows[0], True, ''), (rows[1], False, 'Not permitted')]})
    html = grab(page._draw_run, state)
    assert '2 of 40' in html
    assert 'data-bi-stop' in html
    assert 'Refused so far' in html and 'Not permitted' in html
    assert 'PE 30-018' in html


def test_the_outcome_does_not_assume_the_site_is_clear():
    rows = finder.read_all(SEARCH['inspections'])
    state = a_state(outcome={
        'total': 40, 'stopped': True,
        'done': [(rows[0], True, ''), (rows[1], False, 'Not permitted')]})
    html = grab(page._draw_outcome, state)
    assert '1 deleted, 1 refused, then stopped' in html
    assert 'not attempted' in html
    assert 'does not assume the rig is clear' in html
    assert 'data-bi-find' in html
    assert "Refused, in Merit's words" in html


# -- the words --------------------------------------------------------------

def test_the_sentence_is_built_from_the_same_group_as_the_number():
    state = a_state()
    state['excluded'] = {state['rows'][0].id}
    assert page._sentence(state).startswith('1 bolt and insert inspection,')


def test_a_typed_date_is_the_start_of_that_day_or_its_end():
    assert page._day('2026-09-10') == datetime(2026, 9, 10)
    assert page._day('2026-09-10', end=True) == datetime(2026, 9, 10, 23, 59,
                                                          59)
    assert page._day('nonsense') is None and page._day('') is None


# -- the wiring -------------------------------------------------------------

def everything_the_page_draws(made):
    """The inspections half's markup in every state it can be in, joined."""
    rows = finder.read_all(SEARCH['inspections'])
    out = [made.markup()]
    for state in (a_state(), a_state(excluded={rows[0].id}),
                  a_state(whole=False, trouble='short'),
                  a_state(busy='deleting', run={
                      'total': 2, 'current': 'x',
                      'done': [(rows[0], False, 'No')]}),
                  a_state(outcome={'total': 2, 'stopped': True,
                                   'done': [(rows[0], True, '')]})):
        for spot in ('right', 'bar', 'facets_el', 'find_el', 'over_el'):
            state[spot] = Capture()
        for draw in (page._draw_right, page._draw_rows, page._draw_bar,
                     page._draw_facets, page._draw_find, page._draw_over):
            out.append(grab(draw, state))
    return ''.join(out)


def test_every_button_the_page_draws_is_listened_for_at_both_ends(monkeypatch):
    """
    A button wired at one end only is a button that does nothing, and this
    is not the page to find that out on.

    The three ends are the data attribute the markup carries, the handler in
    `page.WIRING` that looks for it and sends an event, and the `ui.on` that
    answers. The script is read only for the names it uses -- that is the
    contract between it and the markup, and there is no browser here to ask.
    """
    drawn_page = draw_page(monkeypatch)
    worn = data_attributes(everything_the_page_draws(drawn_page.made), 'bi')
    assert {'find', 'preset', 'facet', 'key', 'serial', 'sort', 'tick',
            'tickall', 'row', 'look', 'delete', 'export', 'stop', 'reset',
            'mode'} <= worn
    heard = listened_for(page.WIRING, 'bi')
    assert worn <= heard, f'drawn and never listened for: {worn - heard}'
    sent = emitted(page.WIRING, 'bi')
    assert {'bi_find', 'bi_delete', 'bi_export', 'bi_stop', 'bi_reset',
            'bi_mode', 'bi_tick', 'bi_tickall', 'bi_serial'} <= sent
    answered = set(drawn_page.listened)
    assert sent <= answered, f'sent and never answered: {sent - answered}'
    assert page.WIRING in drawn_page.body, 'and the script is on the page'


def test_nothing_runs_javascript_from_the_server(monkeypatch):
    """
    A background task has no page to run a script in: "the slot stack for
    this task is empty" is what the first live find answered with, from a
    note the task tried to update that way. The notes are elements the page
    holds, and a task writes to those.
    """
    import asyncio
    from types import SimpleNamespace
    from nicegui import ui
    from page_tree import drawn_async

    class Api:
        def __init__(self, _auth):
            self.last_reading = SimpleNamespace(complete=True, trouble='')

        def search_bolt_inspections(self, _sites):
            return SEARCH['inspections']

        def count_bolt_inspections(self, _sites):
            return 2

    monkeypatch.setattr(page, 'MeritAPIClient', Api)
    monkeypatch.setattr(page.session, 'get_auth', lambda: None)
    monkeypatch.setattr(page, 'require_sign_in', lambda: True)
    monkeypatch.setattr(page, 'app_shell', lambda *a, **k: None)
    monkeypatch.setattr(page.sites, 'options', lambda: {'s-1': 'Rig One'})
    monkeypatch.setattr(ui, 'on', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'add_head_html', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'add_body_html', lambda *a, **k: None)
    held = {}
    real_build = page.assets.build
    monkeypatch.setattr(page.assets, 'build', lambda state, told=None: (
        held.update(state=state), real_build(state, told))[1])

    async def go():
        page.create_bolts_page()
        state = held['state']
        page._sites_changed(state, ['s-1'])
        page._find(state)
        while asyncio.all_tasks() - {asyncio.current_task()}:
            await asyncio.gather(
                *(asyncio.all_tasks() - {asyncio.current_task()}))

    made = drawn_async(go)
    state = held['state']
    assert state['found'] and len(state['rows']) == 2, 'the find landed'
    assert made.ran == [], 'and nothing was run in the browser to say so'
    for note in ('scope_note', 'rule_note', 'reset_el', 'date_note'):
        assert state[note] in made.all(), note
    assert state['scope_note'].text == '1 rig'
    assert 'data-bi-row=' in made.markup(state['right'])


def test_the_page_draws_one_heading_and_one_start_over(monkeypatch):
    """
    The shell draws the page's title. And there is one Start over, on the
    switch's row: there is one page and one thing to start over from,
    whichever half of it is showing.
    """
    drawn_page = draw_page(monkeypatch)
    made, state = drawn_page.made, drawn_page.state
    assert not made.with_class('bi-eyebrow')
    assert 'bi-eyebrow' not in made.markup()
    assert 'data-bi-reset' not in made.markup(), 'nothing to start over from'

    state['found'] = True
    page._draw_over(state)
    assert made.markup().count('data-bi-reset') == 1
    assert 'data-bi-reset' in made.markup(state['modes_el']), \
        "on the switch's row"

    state['mode'] = 'assets'
    page._draw_over(state)
    assert 'data-bi-reset' not in made.markup(), \
        'the assets half has not started'
    state['assets']['sites'] = ['s-1']
    page._draw_over(state)
    assert made.markup().count('data-bi-reset') == 1


def test_start_over_resets_whichever_half_is_showing(monkeypatch):
    drawn_page = draw_page(monkeypatch)
    state = drawn_page.state
    rows = finder.read_all(SEARCH['inspections'])
    a = state['assets']
    state.update(sites=['s-1'], rows=rows, found=True, whole=True)
    a.update(sites=['s-1'], rows=[{'id': 'x'}], read=True)

    state['mode'] = 'assets'
    page._reset(state)
    assert a['rows'] == [] and not a['read'] and a['sites'] == []
    assert state['rows'] == rows and state['found'], \
        'the inspections half is left as it was'

    state['mode'] = 'inspections'
    a.update(rows=[{'id': 'x'}], read=True)
    page._reset(state)
    assert state['rows'] == [] and not state['found'] and state['sites'] == []
    assert state['assets']['rows'] == [{'id': 'x'}], \
        'and the assets half is left as it was'


def test_the_sites_are_picked_with_the_shared_picker(monkeypatch):
    from nicegui import ui
    made = draw_page(monkeypatch).made
    assert len(made.with_prop('data-sp-picker')) == 2, 'one picker a half'
    assert made.of_type(ui.select) == []


def test_the_tour_lights_what_the_page_draws(monkeypatch):
    from features.bolts import tour
    from tour_check import missing
    made = draw_page(monkeypatch).made
    # The Assets half is built with the page and hidden behind the switch:
    # its steps carry `elsewhere`, which `missing` looks for all the same.
    assert [s for s in tour.STEPS if s.elsewhere == tour.ASSETS]
    assert missing(made, tour.STEPS) == []


def test_the_tour_switches_to_assets_and_back_with_the_switch():
    from features.bolts import tour
    shown = [s for s in tour.STEPS if s.show]
    assert shown and all(s.show == '[data-bi-mode="assets"]'
                         and s.hide == '[data-bi-mode="inspections"]'
                         for s in shown)
    keys = dict(page.MODES)
    assert 'assets' in keys and 'inspections' in keys


def test_every_tour_example_is_drawn_by_the_page_code():
    from features.bolts import tour
    samples = {s.title: s.sample_html() for s in tour.STEPS if s.sample}
    assert len(samples) == 5
    assert all(samples.values())
    # The three results steps share one example of the whole column.
    column = samples['What the group holds']
    assert column == samples['Every row, and the ones to keep'] \
        == samples['The number, and the whole-list check']
    assert all(w in column for w in ('bi-breaks', 'bi-row out', 'bi-bar',
                                     'Delete 4...'))
    assert 'This cannot be undone' in \
        samples['Delete, with the number typed back']
    plan = samples['Check the changes, then apply them']
    assert 'ba-change out' in plan and 'bi-sentence' in plan \
        and 'assets on Northern Kestrel' in plan


def test_tour_examples_drawn_in_the_page_answer_to_none_of_its_hooks():
    from features.bolts import tour
    drawn = [s for s in tour.STEPS if s.sample_at]
    assert {s.sample_at for s in drawn} == {tour.RESULTS, tour.ASSET_RESULTS}
    # On the Assets side the switch has to be over for the column to show.
    assert all(s.show == tour.TO_ASSETS for s in drawn
               if s.sample_at == tour.ASSET_RESULTS)
    for s in drawn:
        markup = s.sample_html()
        assert 'data-bi-' not in markup and 'data-ba-' not in markup
        assert 'data-hay' not in markup
        assert markup.count('<button ') == markup.count('tabindex="-1"') \
            - markup.count('<input ')
