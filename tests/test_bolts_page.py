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
import re
from datetime import datetime

import nicegui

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
    assert "el.dataset.biTickall = on ? '0' : '1'" in page.WIRING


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
    assert 'does not assume the site is clear' in html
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

def test_every_button_the_page_draws_is_listened_for_at_both_ends():
    """
    A button wired at one end only is a button that does nothing, and this
    is not the page to find that out on.
    """
    source = pathlib.Path(page.__file__).read_text('utf-8')
    body = source[source.index('def create_bolts_page'):]
    drawn = set(re.findall(r'data-bi-([a-z]+)', body)) - {'row', 'key',
                                                          'look', 'nomatch',
                                                          'scope', 'rule',
                                                          'serial', 'cancel'}
    for name in drawn:
        assert f"bi-{name}" in page.WIRING, name
    for name in set(re.findall(r"emitEvent\('(bi_[a-z]+)'", page.WIRING)):
        assert f"on('{name}'" in source, name


def test_the_page_imports_no_other_feature():
    source = pathlib.Path(page.__file__).read_text('utf-8')
    assert 'features.ndt' not in source
    assert 'from ui import blocks, sitepicker' in source


def test_nothing_runs_javascript_from_the_server():
    """
    A background task has no page to run a script in: "the slot stack for
    this task is empty" is what the first live find answered with, from a
    note the task tried to update that way. The notes are elements the page
    holds, and a task writes to those.
    """
    source = pathlib.Path(page.__file__).read_text('utf-8')
    assert 'run_javascript' not in source
    for held in ('scope_note', 'rule_note', 'reset_el', 'date_note'):
        assert f"state['{held}']" in source, held


def test_the_page_draws_one_heading_and_one_start_over():
    """
    The shell draws the page's title. And there is one Start over, on the
    switch's row: there is one page and one thing to start over from,
    whichever half of it is showing.
    """
    source = pathlib.Path(page.__file__).read_text('utf-8')
    assert '_draw_head' not in source
    assert 'bi-eyebrow' not in source
    over = source[source.index('def _draw_over'):source.index('def _fresh')]
    assert 'data-bi-reset' in over and 'ndt-only' in over
    assert source.count('data-bi-reset') == 1
    assert 'assets.started(state)' in over


def test_start_over_resets_whichever_half_is_showing():
    source = pathlib.Path(page.__file__).read_text('utf-8')
    body = source[source.index('def _reset'):source.index('def _precount')]
    assert "state.get('mode') == 'assets'" in body
    assert 'assets.reset(state)' in body


def test_the_sites_are_picked_with_the_shared_picker():
    source = pathlib.Path(page.__file__).read_text('utf-8')
    assert 'sitepicker.Picker(' in source
    assert 'ui.select(' not in source
