"""
The ways this page could have deleted or changed the wrong records.

Every test here is a defect two reviews found in the working tool, written
as the thing that must not happen again. They are together rather than
spread through the feature's other test files because they are one subject:
what the page shows and what it writes must be about the same records.
"""

import asyncio
import copy
import json
import pathlib
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Dict

from features.bolts import assets, changes, fields, finder, page
from features.bolts.sheet import Row

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
INSPECTIONS = json.loads(
    (FIXTURES / 'search_bolts_inspections.json').read_text())
ASSETS = json.loads((FIXTURES / 'search_bolts_inserts.json').read_text())
RECORD = json.loads(
    (FIXTURES / 'get_bolt_insert.json').read_text())['boltInsert']

A_SITE = 'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'
B_SITE = 'c220e420-3c7c-11ea-91fd-0e6ba5b74c62'


class Quiet:
    """An element that is alive and draws nothing."""

    client = object()

    def clear(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def a_page(**more) -> Dict:
    state = page._fresh()
    state.update({'sites': [A_SITE], 'rows': finder.read_all(
        INSPECTIONS['inspections']), 'found': True, 'whole': True,
        'right': Quiet(), 'find_el': Quiet(), 'over_el': Quiet(),
        'facets_el': Quiet(), 'date_note': Quiet(), 'bar': Quiet(),
        'form': {'since': Quiet(), 'until': Quiet()},
        'picker': None, 'assets': assets.fresh()})
    state.update(more)
    return state


def hushed(fn, *args, **kw):
    """Run something that draws, with the drawing turned off."""
    was = (page.ui, page._draw_right, page._draw_find, page._draw_reset,
           page._draw_facets, page._draw_bar, page._precount)
    page._draw_right = page._draw_find = page._draw_reset = lambda st: None
    page._draw_facets = page._draw_bar = page._precount = lambda st: None
    try:
        return fn(*args, **kw)
    finally:
        (page.ui, page._draw_right, page._draw_find, page._draw_reset,
         page._draw_facets, page._draw_bar, page._precount) = was


class Merit:
    """A client answering from the fixtures, every read complete."""

    def __init__(self, _auth=None):
        self.last_reading = SimpleNamespace(complete=True, trouble='')
        self.deleted = []

    def search_bolt_inspections(self, sites):
        return INSPECTIONS['inspections']

    def search_bolt_assets(self, sites):
        return ASSETS['boltsAndInserts']

    def delete_bolt_inspection(self, ident):
        self.deleted.append(ident)
        return True, ''

    def spread(self, jobs):
        return [job() for job in jobs]

    def get_bolt_asset(self, ident):
        return dict(RECORD, id=ident)


@contextmanager
def merit(kind):
    """Both halves of the page talk to `kind` rather than to Merit."""
    made = []

    def client(_auth=None):
        made.append(kind())
        return made[-1]

    was = (page.MeritAPIClient, assets.MeritAPIClient,
           page.session.get_auth, assets.session.get_auth)
    page.MeritAPIClient = assets.MeritAPIClient = client
    page.session.get_auth = assets.session.get_auth = lambda: None
    try:
        yield made
    finally:
        (page.MeritAPIClient, assets.MeritAPIClient,
         page.session.get_auth, assets.session.get_auth) = was


def run_to_the_end(start, *args):
    """
    Call something that starts its work with `asyncio.create_task`, on a
    loop, and wait for that work -- and anything it starts -- to finish.
    """
    async def go():
        start(*args)
        while asyncio.all_tasks() - {asyncio.current_task()}:
            await asyncio.gather(
                *(asyncio.all_tasks() - {asyncio.current_task()}))
    asyncio.run(go())


# -- the rows and the sentence must be about the same sites -------------------

def test_changing_the_sites_throws_away_what_was_found_for_the_old_ones():
    """
    Two clicks, no race. Pick site A, find, then pick site B: the table went
    on showing A's inspections while the sentence named B, and the number
    typed into the dialog deleted A's records under B's name.
    """
    state = a_page()
    hushed(page._sites_changed, state, [B_SITE])
    assert state['sites'] == [B_SITE]
    assert state['rows'] == []
    assert state['found'] is False
    assert state['whole'] is False, \
        'and the completeness proved about A does not carry to B'
    assert state['excluded'] == set()


def test_a_search_that_lands_after_the_sites_moved_is_dropped():
    """
    Its answer is about somewhere else, and `whole` would be a completeness
    proof about records nobody is looking at.
    """
    asked = []
    state = a_page(found=False, whole=False, rows=[])

    class Api(Merit):
        def search_bolt_inspections(self, sites):
            asked.append(list(sites))
            # Somebody picks another site while Merit is answering.
            state['sites'] = [B_SITE]
            return INSPECTIONS['inspections']

    with merit(Api):
        hushed(run_to_the_end, page._find, state)
    assert asked == [[A_SITE]], \
        'the sites are taken at the click, not read inside the worker'
    assert state['rows'] == [] and state['found'] is False
    assert state['whole'] is False, 'no completeness proof about site B'
    assert state['busy'] == ''


def test_a_search_that_lands_on_the_same_sites_is_kept():
    state = a_page(found=False, whole=False, rows=[])
    with merit(Merit):
        hushed(run_to_the_end, page._find, state)
    assert len(state['rows']) == 2 and state['found'] and state['whole']


def test_the_delete_is_refused_without_a_whole_list_in_python():
    """The gate is on the path, not only on the button."""
    state = a_page(whole=False)
    page._delete_all(state, page._deletable(state))
    assert state['busy'] == '' and state['run'] is None


# -- a run must be stoppable, and Start over must stop it ---------------------

def test_start_over_stops_a_run_rather_than_freeing_it():
    """
    The loop read its stop flag out of the state dict, and Start over
    cleared that dict: the flag came back False, the page went blank, the
    Stop button went with it, and the deleting carried on with nothing on
    screen saying so.
    """
    state = a_page()
    stopper = state['stopper'] = {'stop': False}
    state['busy'] = 'deleting'
    hushed(page._reset, state)
    assert stopper['stop'] is True, 'the run in flight is told to stop'


def test_stop_reaches_a_run_that_has_already_started():
    state = a_page()
    stopper = state['stopper'] = {'stop': False}
    page._stop(state)
    assert stopper['stop'] is True


def test_the_loop_reads_the_flag_it_was_given_not_the_one_in_state():
    """
    Start over pressed while the first delete is in the air. The loop must
    stop before the second, though Start over has emptied the dict it was
    started from -- including `state['stop']` and `state['stopper']`.
    """
    state = a_page()

    class Api(Merit):
        def delete_bolt_inspection(self, ident):
            self.deleted.append(ident)
            page._reset(state)
            return True, ''

    group = page._deletable(state)
    assert len(group) == 2
    with merit(Api) as made:
        hushed(run_to_the_end, page._delete_all, state, group)
    assert made[0].deleted == [group[0].id], 'and the second is never sent'
    assert state['outcome']['stopped'] is True


# -- two pickers on one page must not answer each other -----------------------

def test_each_picker_answers_only_its_own_clicks():
    """
    NiceGUI calls every handler bound to an event name. Sent a bare site id,
    a pick in the Assets column also ran the Inspections handler: it rewrote
    the other mode's sites, cleared what it had read, and could start a read
    of a site the user never chose there.
    """
    from ui import sitepicker
    roster = {A_SITE: 'A', B_SITE: 'B'}
    one_told, two_told = [], []
    one = sitepicker.Picker(roster, [], one_told.append)
    two = sitepicker.Picker(roster, [], two_told.append)
    assert one.name != two.name
    one.chips = two.chips = None

    one._told({'picker': one.name, 'site': A_SITE}, True)
    assert one.chosen == [A_SITE] and one_told == [[A_SITE]]
    assert two.chosen == [] and two_told == [], 'the other picker is deaf'

    two._told({'picker': two.name, 'site': B_SITE}, True)
    assert two.chosen == [B_SITE]
    assert one.chosen == [A_SITE], 'and stays as it was'


def test_a_pick_carries_which_picker_it_came_from():
    from page_tree import drawn
    from ui import sitepicker
    roster = {A_SITE: 'A', B_SITE: 'B'}
    one = sitepicker.Picker(roster, [], lambda chosen: None)
    two = sitepicker.Picker(roster, [], lambda chosen: None)
    made = drawn(lambda: (one.draw(), two.draw()))
    marked = [box.props['data-sp-picker']
              for box in made.with_prop('data-sp-picker')]
    assert marked == [one.name, two.name], 'each box carries its own name'
    # The browser's half sends back the name it reads off that box; this is
    # the contract `_told` above is checked against, and the only way to see
    # the browser's end without a browser.
    assert 'picker: box.dataset.spPicker' in sitepicker.JS


# -- the read-back must see what the save loses -------------------------------

def test_the_check_catches_a_field_it_does_not_know_the_name_of():
    """
    The save and the check walked the same list of known fields, so a key
    `to_save` does not know is not sent, is erased if the save replaces
    rather than patches, and was then invisible to the very check meant to
    catch that.
    """
    before = dict(RECORD, somethingMeritAdded='keep me')
    after = copy.deepcopy(before)
    del after['somethingMeritAdded']
    wrong = changes.verify(before, after, [])
    assert wrong == ['somethingMeritAdded moved without being asked']


def test_a_field_is_read_by_either_spelling():
    """
    A reader that knew one spelling read the other as blank, which on the
    way in sends a blank and on the way back makes a wipe read as no change
    at all.
    """
    lower = {'serialnumber': 'NE 42-12', 'tagtwo': 'RHI-1',
             'assettype': 1, 'id': 'x'}
    assert fields.current(lower, fields.KEY) == 'NE 42-12'
    assert fields.current(lower, fields.find('Tag two')) == 'RHI-1'
    assert fields.current(lower, fields.find('Kind')) == 1
    # And a wipe of one is seen for what it is.
    wrong = changes.verify(lower, dict(lower, serialnumber=None), [])
    assert wrong == ['Serial moved without being asked: NE 42-12 became empty']


def test_the_check_still_passes_a_save_that_did_only_what_was_asked():
    after = dict(RECORD, markingInformation='NE 42-13')
    asked = [changes.Change(fields.find('Marking'), 'NE 42-12', 'NE 42-13')]
    assert changes.verify(RECORD, after, asked) == []


# -- a stopped run must not poison the next one -------------------------------

def test_a_stop_from_an_earlier_run_does_not_empty_the_next_plan():
    """
    The flag was set by Stop and cleared only when a new run began, so the
    next plan read nothing at all and the page said "nothing on the sheet
    changes anything", which was untrue.
    """
    from features.bolts import sheet
    state = {'assets': dict(assets.fresh(), sites=[A_SITE], read=True,
                            whole=True, rows=ASSETS['boltsAndInserts'],
                            stop=True,      # left by Stop on the last run
                            sheet=sheet.Read(True, rows=[
                                Row(2, 'NE 42-12',
                                    {'markinginformation': 'NE 42-13'})]))}
    with merit(Merit), quiet_assets():
        asyncio.run(assets._plan(state))
    plan = state['assets']['plan']
    assert [p.serial for p in plan.to_do] == ['NE 42-12'], \
        'the matched asset was read and its change found'


@contextmanager
def quiet_assets():
    """The assets half with its drawing turned off."""
    names = ('_draw_read', '_draw_sheet_box', '_draw_right', '_told')
    was = [getattr(assets, name) for name in names]
    for name in names:
        setattr(assets, name, lambda state: None)
    try:
        yield
    finally:
        for name, fn in zip(names, was):
            setattr(assets, name, fn)


def assets_page(**more):
    from features.bolts import sheet
    a = dict(assets.fresh(), sites=[A_SITE],
             sheet=sheet.Read(True, rows=[
                 Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13'})]))
    a.update(more)
    return {'assets': a}


def test_the_assets_read_holds_busy_through_its_planning():
    """
    Cleared between the two, every guard in the module stood open for the
    length of the planning: Apply could be pressed against the plan from
    before the read, and a second read or plan started on top of this one.
    """
    state = assets_page()
    a = state['assets']
    during = []
    real_plan = assets._plan

    async def plan(st):
        during.append(a['busy'])
        assets._read(st)                        # a second read: refused
        await real_plan(st)

    assets._plan = plan
    try:
        with merit(Merit) as made, quiet_assets():
            run_to_the_end(assets._read, state)
    finally:
        assets._plan = real_plan
    assert during == ['planning'], 'still busy while the plan is made'
    assert len(made) == 2, 'one client for the read, one for the plan'
    assert a['busy'] == '' and a['read'] and a['whole']
    assert a['plan'] is not None


def test_an_assets_read_that_lands_after_the_sites_moved_is_dropped():
    state = assets_page()
    a = state['assets']

    class Api(Merit):
        def search_bolt_assets(self, sites):
            a['sites'] = [B_SITE]
            return ASSETS['boltsAndInserts']

    with merit(Api), quiet_assets():
        run_to_the_end(assets._read, state)
    assert a['rows'] == [] and not a['read'] and not a['whole']
    assert a['plan'] is None and a['busy'] == ''


def test_start_over_stops_an_apply_run_too():
    state = {'assets': dict(assets.fresh(), stopper={'stop': False})}
    assets.stop(state)
    assert state['assets']['stopper']['stop'] is True


# -- completeness must not be cleared by a shrinking total --------------------

def test_a_total_that_shrinks_mid_walk_does_not_clear_a_short_read():
    """
    `complete` is the one flag a deletion is gated on. Judged against the
    last page's total, a count that shrinks part-way -- somebody else
    deleting, or this tool on a second pass -- let a short read clear the
    smaller late figure and be stamped whole.
    """
    from core.api_client import MeritAPIClient
    api = MeritAPIClient(SimpleNamespace())
    # Five said on the first page, three on the second: somebody deleted two
    # in between. Three rows in hand is not the five that were there.
    pages = iter([([{'id': 'a'}, {'id': 'b'}], 5, ''),
                  ([{'id': 'c'}], 3, ''),
                  ([], 3, '')])
    api._search = lambda *a, **k: next(pages)
    rows, total, _seen, _twice, why, _failure = api._walk(
        'searchBolts', {'data': {}}, 'bolts', 1, 2)
    assert len(rows) == 3
    assert total == 5, 'the largest total any page reported'
    assert why, 'and the read says it is short rather than complete'
