"""
The page's state machine: what it throws away, and when.

This tool only reads, so nothing here can delete or overwrite anything in
Merit. What it can still do is show one site's joints under another
site's name, or let a workbook be exported from figures that were
gathered under a different rule. Both come from the same mistake -- keeping
what was found after the question changed -- and both are tested for here.

What the page draws is drawn here too (tests/page_tree.py) and read back,
and the read is run against a fake Merit, so a test says what the page does
rather than how its source happens to be spelt. The browser half (WIRING)
is run in node against a stand-in for the few DOM calls it makes.
"""

import asyncio
import html
import inspect
import json
import pathlib
import re
import shutil
import subprocess
import threading
from datetime import datetime
from types import SimpleNamespace
from typing import Dict

import pytest
from nicegui import ui

from bolts_drawn import data_attributes, emitted, listened_for
from domain import comparison as compare
from features.gap import page
from page_tree import click, drawn, drawn_page
from ui import sitepicker

A_SITE = 'site-a'
B_SITE = 'site-b'
ROSTER = {A_SITE: 'Deepwater Luanda', B_SITE: 'Constellation Brava Star'}
NODE = shutil.which('node')
FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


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


THEN = datetime(2024, 3, 12)
NOW = datetime(2026, 1, 8)


def a_gap(rid: str, worse: bool = True, **kw) -> compare.Gap:
    shift = compare.Shift('Box-End', 'Riser Hardware', 2, 4,
                          compare.WORSE if worse else compare.SAME,
                          notes=kw.get('notes', ''),
                          notes_before=kw.get('notes_before', ''))
    return compare.Gap(
        riser_id=rid, joint=rid.upper(), serial='S', site='A rig',
        latest=compare.Seen('i2', when=NOW, kind='Annual', status='CONFIRMED',
                            by='Newer Inspector', confirmed_by='Newer Approver'),
        previous=compare.Seen(kw.get('previous_id', 'i1'), when=THEN,
                              kind='Major', status='CONFIRMED',
                              by='Older Inspector'),
        shifts=[shift])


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


@pytest.fixture
def the_page(monkeypatch):
    """The whole page drawn, with the state it built."""
    held = {}
    fresh = page._fresh

    def caught():
        held['state'] = fresh()
        return held['state']

    monkeypatch.setattr(page, '_fresh', caught)
    made = drawn_page(monkeypatch, page, page.create_gap_page, ROSTER)
    made.state = held['state']
    return made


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


def test_the_house_picker_is_what_chooses_them(the_page):
    """
    The same picker as the NDT loader and the bolts page, so a site is
    chosen the same way in every tool. It also means the id is checked
    against the roster there rather than trusted here.
    """
    picker = the_page.state['picker']
    assert isinstance(picker, sitepicker.Picker)
    assert sitepicker.JS in the_page.body, 'and its script is on the page'
    assert page.WIRING in the_page.body
    offered = set(re.findall(r'data-sp-pick="([^"]+)"', the_page.markup()))
    assert offered <= set(ROSTER), 'only what the roster holds is offered'


# -- reading, against a Merit that answers --------------------------------------

class Merit:
    """Just enough of the client for the read: rows, then pairs of details."""

    def __init__(self, rows=(), during_rows=None):
        self.rows = list(rows)
        self.during_rows = during_rows
        self.asked_rows = []
        self.details = []

    def inspection_rows(self, sites):
        self.asked_rows.append(list(sites))
        if self.during_rows:
            self.during_rows()
        return self.rows

    def get_inspection_detail(self, rid):
        self.details.append((rid, threading.get_ident()))
        return {'id': rid}

    def spread(self, jobs):
        return [job() for job in jobs]


def run_a_read(monkeypatch, state, api):
    """Start a read as the button does, and let it run to the end."""
    monkeypatch.setattr(page, 'MeritAPIClient', lambda _auth: api)
    monkeypatch.setattr(page.session, 'get_auth', lambda: None)
    monkeypatch.setattr(page, '_this_client', lambda: None)
    monkeypatch.setattr(page, '_draw_right', lambda st: None)
    monkeypatch.setattr(page, '_draw_find', lambda st: None)

    async def go():
        before = asyncio.all_tasks()
        page._read(state)
        started = asyncio.all_tasks() - before
        await asyncio.gather(*started)

    asyncio.run(go())


def some_pairs(count):
    return compare.Pairing(
        [({'id': f'r{at}'}, compare.Seen(f'n{at}', when=NOW),
          compare.Seen(f'o{at}', when=THEN)) for at in range(count)], [])


def test_a_read_that_lands_after_the_sites_moved_is_dropped(monkeypatch):
    """Its answer is about somewhere else."""
    state = a_page(found=False, gaps=[])
    api = Merit(during_rows=lambda: state.update(sites=[B_SITE]))
    run_a_read(monkeypatch, state, api)
    assert api.asked_rows == [[A_SITE]], 'asked about the sites at the click'
    assert state['pairing'] is None and state['gaps'] == []
    assert state['found'] is False
    assert state['busy'] == ''


def test_a_read_whose_sites_held_still_is_kept(monkeypatch):
    state = a_page(found=False, gaps=[])
    run_a_read(monkeypatch, state, Merit())
    assert state['pairing'] is not None and state['found'] is True
    assert state['busy'] == ''


def test_stop_is_heard_between_batches(monkeypatch):
    state = a_page(found=False, gaps=[])
    batches = []
    monkeypatch.setattr(page, 'AT_A_TIME', 1)
    monkeypatch.setattr(compare, 'pair_up', lambda rows, only: some_pairs(3))

    def details(api, group):
        batches.append(group)
        page._stop(state)
        return [a_gap(group[0][0]['id'])]

    monkeypatch.setattr(page, '_details', details)
    run_a_read(monkeypatch, state, Merit())
    assert len(batches) == 1, 'nothing more was asked of Merit'
    assert state['stopped'] is True and state['found'] is True
    assert [g.riser_id for g in state['gaps']] == ['r0']


def test_start_over_stops_the_loop_though_it_empties_the_state(monkeypatch):
    """
    Start over empties the state dict, the flag in it included. A loop
    reading its flag from there would find False, carry on asking Merit for
    every pair on the site, and leave nothing on screen saying so.
    """
    state = a_page(found=False, gaps=[])
    batches = []
    monkeypatch.setattr(page, 'AT_A_TIME', 1)
    monkeypatch.setattr(compare, 'pair_up', lambda rows, only: some_pairs(3))
    monkeypatch.setattr(page, '_draw_bar', lambda st: None)

    def details(api, group):
        batches.append(group)
        page._reset(state)
        state['sites'] = [A_SITE]        # and chose the same site again
        return [a_gap(group[0][0]['id'])]

    monkeypatch.setattr(page, '_details', details)
    run_a_read(monkeypatch, state, Merit())
    assert len(batches) == 1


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
        asyncio.run(page._export(state))
    finally:
        page.ui = was
    assert wrote == []


def test_the_export_is_handed_exactly_what_is_ticked(monkeypatch):
    state = a_page(out={'r2'})
    written, downloaded = [], []
    monkeypatch.setattr(page.sites, 'options', lambda: dict(ROSTER))
    monkeypatch.setattr(page.export, 'write', lambda site, kept, lone, **kw:
                        written.append((site, kept, kw)) or b'workbook')
    monkeypatch.setattr(page.ui, 'download',
                        lambda blob, name: downloaded.append((blob, name)))
    asyncio.run(page._export(state))
    (site, kept, said), = written
    assert [g.riser_id for g in kept] == ['r1']
    assert site == ROSTER[A_SITE], 'filed under the site it was read for'
    assert said['confirmed_only'] is True
    assert downloaded and downloaded[0][0] == b'workbook'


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
    """
    Contract, not style: the page adds WIRING each time it is built, and
    the handlers are on `document`, so bound twice one click would tick a
    joint and untick it again.
    """
    assert page.WIRING.count('<script') == 1
    assert 'if (window.igWired) { return; }' in page.WIRING


def everything_drawn(state):
    """The right column in each of the shapes it takes, as markup."""
    markup = []
    for more in ({}, {'out': {'r1'}}, {'gaps': []}):
        st = dict(state, **more)
        made = drawn(lambda st=st: (page._figures(st), page._rows(st)))
        markup.append(made.markup())
    for more in ({'busy': 'reading'}, {'found': True}, {'sites': []},
                 {'trouble': 'The read failed'}):
        st = dict(state, **more)
        st['find_el'] = None
        made = drawn(lambda st=st: st.update(
            find_el=ui.element('div')) or page._draw_find(st))
        markup.append(made.markup())
    return ''.join(markup)


def test_every_hook_the_browser_half_listens_for_is_drawn_and_answered(
        the_page):
    """
    The page is one delegated handler: the markup marks what a click is
    for with a data attribute, the script turns it into an event, and
    `_wire` answers the event. Renamed in one of the three, a button does
    nothing and nothing says so.
    """
    drawn_hooks = data_attributes(everything_drawn(a_page()), 'ig')
    heard = listened_for(page.WIRING, 'ig')
    assert drawn_hooks == heard, (drawn_hooks ^ heard)
    sent = emitted(page.WIRING, 'ig')
    answered = {name for name in the_page.listened if name.startswith('ig_')}
    assert sent == answered, sent ^ answered


# -- the browser half, run -------------------------------------------------------

HARNESS = r"""
var handlers = {}, sent = [];
function emitEvent(name, arg) { sent.push([name, arg]); }
var window = {};
var document = {
  addEventListener: function (kind, fn) { handlers[kind] = fn; },
  querySelectorAll: function () { return []; },
  querySelector: function () { return null; }
};
function camel(name) {
  return name.replace(/^data-/, '').replace(/-([a-z])/g,
    function (_m, c) { return c.toUpperCase(); });
}
function el(tag, attrs, parent) {
  var made = {tag: tag, attrs: attrs, parent: parent, dataset: {},
              disabled: !!attrs.disabled, title: '', on: {},
              classList: {
                toggle: function (c, force) {
                  var on = force === undefined ? !made.on[c] : force;
                  made.on[c] = on; return on; },
                contains: function (c) { return !!made.on[c]; }}};
  Object.keys(attrs).forEach(function (k) {
    if (k.indexOf('data-') === 0) { made.dataset[camel(k)] = attrs[k]; } });
  made.querySelector = function () { return null; };
  made.closest = function (sel) {
    for (var at = made; at; at = at.parent) {
      if (sel === 'button' ? at.tag === 'button'
          : at.attrs[sel.slice(1, -1)] !== undefined) { return at; }
    }
    return null;
  };
  return made;
}
function press(target) {
  sent = [];
  var stopped = false;
  handlers.click({target: target,
                  stopPropagation: function () { stopped = true; }});
  return {sent: sent, stopped: stopped};
}
/* WIRING */
var row = el('div', {'data-ig-row': ''}, null);
var top = el('div', {'data-ig-open': ''}, row);
var tick = el('button', {'data-ig-tick': 'r1'}, top);
var date = el('button', {'data-ig-form': 'r1|then'}, top);
var said = el('div', {}, top);
var off = el('button', {'data-ig-export': '', disabled: true}, null);
var out = {};
out.tick = press(tick); out.tick.open = row.on.open || false;
out.tick.out = row.on.out || false;
out.date = press(date); out.date.open = row.on.open || false;
out.row = press(said); out.row.open = row.on.open || false;
out.off = press(off);
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope='module')
def clicks(tmp_path_factory):
    if NODE is None:
        pytest.skip('node is not installed here')
    where = tmp_path_factory.mktemp('wiring') / 'wiring.js'
    script = re.sub(r'</?script[^>]*>', '', page.WIRING)
    where.write_text(HARNESS.replace('/* WIRING */', script),
                     encoding='utf-8')
    done = subprocess.run([NODE, str(where)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_tick_does_not_also_open_the_row_it_is_inside(clicks):
    """
    The tick sits inside the row, and the row opens on click. Without the
    handler answering the tick first and stopping, leaving a joint out also
    unfolded it.
    """
    assert clicks['tick']['sent'] == [['ig_tick', 'r1']]
    assert clicks['tick']['out'] is True, 'the row is struck through'
    assert clicks['tick']['open'] is False
    assert clicks['tick']['stopped'] is True


def test_opening_the_form_does_not_also_unfold_the_row(clicks):
    """
    The dates sit inside the row, and the row opens on click. Answered
    before the row and stopped, or one click would do both.
    """
    assert clicks['date']['sent'] == [['ig_form', 'r1|then']]
    assert clicks['date']['open'] is False
    assert clicks['date']['stopped'] is True


def test_the_row_itself_opens_in_the_browser_alone(clicks):
    assert clicks['row']['sent'] == []
    assert clicks['row']['open'] is True


def test_a_disabled_button_does_nothing(clicks):
    assert clicks['off']['sent'] == []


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
    gap = a_gap('r1', notes='crack, 40mm', notes_before='slight crack')
    whens = re.findall(r'class="nt-when[^"]*">([^<]*)<', page._detail(gap))
    assert whens == [gap.latest.short_day, gap.previous.short_day]
    assert whens == ['08 Jan 26', '12 Mar 24']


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


def test_a_joint_nobody_is_showing_opens_nothing():
    """The id arrives from the browser, so it is looked up rather than used."""
    state = a_page()
    asyncio.run(page._open_form(state, 'not-a-riser'))
    assert state.get('form_busy') in (None, False)


def test_a_second_open_cannot_start_while_the_first_is_reading():
    state = a_page(form_busy=True)
    asyncio.run(page._open_form(state, 'r1'))
    assert state['form_busy'] is True, 'and the first read is left alone'


def opening(monkeypatch, state, *said):
    """Open the form as the dates do, against a Merit that answers."""
    api = Merit()
    drew = []
    monkeypatch.setattr(page, 'MeritAPIClient', lambda _auth: api)
    monkeypatch.setattr(page.session, 'get_auth', lambda: None)
    monkeypatch.setattr(page.inspection_form, 'photo_api', lambda: None)
    monkeypatch.setattr(page, '_draw_form', lambda st, gap, which, read, ph:
                        drew.append((which, read, threading.get_ident(),
                                     st.get('form_busy'))))

    async def go():
        loop = threading.get_ident()
        for one in said:
            await page._open_form(state, one)
        return loop

    loop = asyncio.run(go())
    return SimpleNamespace(api=api, drew=drew, loop=loop)


def test_the_form_is_opened_inside_the_click_rather_than_beside_it(
        monkeypatch):
    """
    A dialog built from a task NiceGUI did not await has no slot to be
    built in: "the slot stack for this task is empty", raised out of
    ui.dialog(), with the window never appearing. An event handler's own
    coroutine keeps the client's context across its awaits -- so Merit is
    asked on a worker, and the window is drawn back on the loop before the
    handler returns.
    """
    assert inspect.iscoroutinefunction(page._open_form)
    state = a_page()
    seen = opening(monkeypatch, state, 'r1')
    (which, _read, drawn_on, busy), = seen.drew
    assert drawn_on == seen.loop, 'drawn on the loop, inside the handler'
    assert {thread for _rid, thread in seen.api.details} != {seen.loop}, \
        'Merit is asked on a worker thread'
    assert busy is False, 'and the next one may open'


def test_the_inspections_are_read_again_rather_than_kept(monkeypatch):
    """
    Keeping a hundred joints' worth of inspections -- every reading and
    every attachment on both visits -- to save two requests on the few
    somebody opens is the wrong side of that trade.
    """
    state = a_page()
    seen = opening(monkeypatch, state, 'r1', 'r1')
    assert [rid for rid, _t in seen.api.details] == ['i2', 'i1', 'i2', 'i1']
    assert 'i2' not in str(state.keys())


def test_either_inspection_can_be_opened_on_its_own(monkeypatch):
    """
    A date opens that inspection; the pair between them opens both. One
    control for all three was a guess at which was wanted.
    """
    state = a_page()
    seen = opening(monkeypatch, state, 'r1|now', 'r1|then', 'r1')
    assert [rid for rid, _t in seen.api.details] == ['i2', 'i1', 'i2', 'i1']
    assert [(which, [one['id'] for one in read])
            for which, read, _t, _b in seen.drew] == [
        ('now', ['i2']), ('then', ['i1']), ('', ['i2', 'i1'])]
    markup = page._row(a_gap('r1'), False)
    assert 'data-ig-form="r1|then"' in markup
    assert 'data-ig-form="r1|now"' in markup
    assert 'data-ig-form="r1"' in markup


def an_inspection():
    return json.loads((FIXTURES / 'get_inspection_full.json').read_text())


def a_form(which, read=None, state=None, monkeypatch=None):
    state = state if state is not None else a_page()
    gap = a_gap('r1')
    read = read if read is not None else (
        [an_inspection()] if which else [an_inspection(), an_inspection()])
    made = drawn(lambda: page._draw_form(state, gap, which, read, None))
    made.state = state
    return made


def test_gap_opens_the_same_window_the_analytics_rail_does():
    """
    Two windows for one record is two answers to what an inspection looks
    like. This page had a smaller frame of its own for a commit.
    """
    made = a_form('')
    assert len(made.of_type(ui.dialog)) == 1, 'the frame builds the dialog'
    assert len(made.with_class('rec-bar')) == 1, 'and the bar'
    assert len(made.with_class('rec-pair')) == 1, 'both, side by side'
    assert made.state['form_dialog'] is made.of_type(ui.dialog)[0]
    one = a_form('now')
    assert one.with_class('rec-tabs') and not one.with_class('rec-pair')


def test_merit_not_answering_opens_no_window():
    made = a_form('now', read=[None])
    assert not made.of_type(ui.dialog)


def test_a_single_inspection_still_gets_its_facts_in_the_head():
    """
    They belong to a column only when there are two columns. With one
    record under it the head is the place for them.
    """
    one = a_form('now')
    assert one.words(one.one('rec-facts')) == [
        'Inspector', 'Newer Inspector', 'Approved by', 'Newer Approver',
        'Dated', '08 Jan 2026', 'Rig', 'A rig']
    then = a_form('then')
    assert then.words(then.one('rec-facts'))[:2] == [
        'Inspector', 'Older Inspector'], 'the one that was opened'
    assert not a_form('').with_class('rec-facts')


def test_a_second_window_replaces_the_first_rather_than_stacking():
    """
    Two windows left the one underneath showing a joint somebody had
    stopped looking at.
    """
    gone = []
    state = a_page(form_dialog=SimpleNamespace(delete=lambda: gone.append(1)))
    made = a_form('now', state=state)
    assert gone == [1]
    assert state['form_dialog'] is made.of_type(ui.dialog)[0]


def test_the_newer_inspection_is_handed_over_as_the_newer_one():
    made = a_form('')
    then, = made.with_prop('data-rec-pane', 'then')
    now, = made.with_prop('data-rec-pane', 'now')
    assert '12 Mar 2024' in made.words(then)
    assert 'Older Inspector' in made.text(then)
    assert '08 Jan 2026' in made.words(now) and 'the newer' in made.words(now)
    assert 'Newer Inspector' in made.text(now)


def test_the_form_looks_the_same_wherever_it_was_opened_from():
    """
    A form opened from this page and one opened from the analytics rail
    should not differ: the same frame, and the same control at the far
    left of the foot.
    """
    for which, said in (('now', 'Compare with previous'),
                        ('', 'Show just this one')):
        made = a_form(which)
        foot = made.one('rec-foot').default_slot.children
        assert said in foot[0].content
        assert 'rec-btn rec-btn-sm' in foot[0].content
        assert 'rec-btn-out' in foot[-1].classes


def test_a_single_inspection_can_be_paired_and_a_pair_put_back_to_one(
        monkeypatch):
    asked = []
    monkeypatch.setattr(page, '_open_form',
                        lambda state, said: asked.append(said))
    state = a_page()
    gap = a_gap('r1')
    for both, said, wants in ((True, 'Show just this one', 'r1|now'),
                              (False, 'Compare with previous', 'r1')):
        made = drawn(lambda both=both: page._form_foot(state, gap, '', both))
        button, = made.of_type(ui.html)
        assert said in button.content
        click(button)
        assert asked[-1] == wants
    alone = a_gap('r1', previous_id='')
    assert not drawn(lambda: page._form_foot(state, alone, 'now', False)
                     ).of_type(ui.html), 'nothing before it to compare with'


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
    made = drawn(lambda: page._figures(a_page()))
    titles = re.findall(r'class="ig-stat" title="([^"]*)"', made.markup())
    assert titles == [html.escape(page.FIGURE_WHY[key]) for key in
                      ('risers', 'worsened', 'blocked', 'lone')]


# -- the actions are in the head, and the foot is empty ------------------------

def rows_of(state):
    return drawn(lambda: page._rows(state))


def test_what_can_be_done_to_the_list_is_in_the_head_of_it():
    """
    It was a strip along the foot. The count said how many joints were
    ticked, which the ticks already say, and the export button sat at the
    bottom of a list somebody had scrolled to the end of to reach it.
    """
    state = a_page()
    made = rows_of(state)
    head = made.one('ndt-panel-head')
    assert state['bar'] in made.all(head)
    assert 'data-ig-export' in made.markup(state['bar'])


def test_there_is_nothing_at_all_under_the_rows():
    """
    The action strip and its colour key went: the chips are the app's own
    now and each carries its wording on hover, so a key was a second answer
    to a question already answered in place.
    """
    made = rows_of(a_page())
    panel = made.one('panel')
    last = panel.default_slot.children[-1]
    assert 'class="ig-scroll"' in last.content, 'the rows are the last thing'


def test_the_search_box_is_not_redrawn_when_a_joint_is_ticked():
    """Rebuilt under the pointer it loses the caret somebody is typing in."""
    state = a_page()
    made = rows_of(state)
    look, = [one for one in made.of_type(ui.html)
             if 'data-ig-look' in one.content]
    with made.inside():
        page._tick(state, 'r1')
    assert not look.is_deleted
    assert look in made.all(), 'the same box, still on the page'
    assert 'Write the 1 ticked joint' in made.markup(state['bar']), \
        'while the buttons beside it were redrawn'


def test_the_head_carries_the_export_and_the_way_back():
    state = a_page(out={'r1'})
    made = rows_of(state)
    bar = made.markup(state['bar'])
    assert 'data-ig-putback' in bar
    assert 'class="ig-act go" data-ig-export' in bar, \
        'the export is the one being offered'
    assert 'Write the 1 ticked joint to one sheet' in bar, \
        'and says how many it will write'

    state = a_page()
    bar = rows_of(state).markup(state['bar'])
    assert 'data-ig-putback' not in bar, 'nothing to put back'
    assert 'Write the 2 ticked joints' in bar

    state = a_page(out={'r1', 'r2'})
    made = rows_of(state)
    assert 'data-ig-export disabled' in made.markup(state['bar'])


def test_how_to_open_a_thing_is_said_beside_the_panels_name():
    state = a_page()
    made = rows_of(state)
    head = made.one('ndt-panel-head')
    note, = [one for one in made.of_type(ui.html, head)
             if 'ndt-panel-note' in one.content]
    words = re.sub(r'<[^>]+>', '', html.unescape(note.content))
    assert 'a date opens that inspection' in words
    assert 'the row opens what moved' in words
    order = made.all(head)
    assert order.index(note) < order.index(state['bar'])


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


def test_the_number_is_an_element_the_page_holds(the_page):
    """
    A head drawn once with a number written into it stays grey however far
    somebody gets -- which is the fault the NDT rail carries a note about.
    """
    state = the_page.state
    for key, number, name in (('site_step', 1, 'Which rig'),
                              ('read_step', 2, 'Read and compare')):
        step = state[key]
        assert step.content == page.step_html(number, False)
        head = step.parent_slot.parent
        assert 'ndt-panel-head' in head.classes
        children = head.default_slot.children
        assert children[0] is step and name in children[1].content, \
            'the number first, then the name'
    with the_page.inside():
        page._sites_changed(state, [A_SITE])
    assert state['site_step'].content == page.step_html(1, True), \
        'the same element, marked off'
    assert state['site_step'] in the_page.all()


def test_every_move_forward_marks_the_steps_off():
    """
    A site chosen, a read finished, a start over: all of them come through
    the one place, so the steps are marked there rather than at each --
    even where there is no read panel to redraw.
    """
    state = a_page(found=True, find_el=None)
    state['site_step'] = Quiet()
    state['read_step'] = Quiet()
    page._draw_find(state)
    assert 'todo' not in state['site_step'].content
    assert 'todo' not in state['read_step'].content
    hushed_right = page._draw_right
    page._draw_right = lambda st: None
    try:
        page._reset(state)
    finally:
        page._draw_right = hushed_right
    assert 'todo' in state['site_step'].content
    assert 'todo' in state['read_step'].content


def test_the_two_steps_are_the_two_that_are_gated():
    """
    And no more. Ticking joints has no order -- it is a workspace, like the
    narrowing on the bolts inspections page, which is not numbered for the
    same reason.
    """
    assert page.STEPS == (('site_step', 1), ('read_step', 2))


def test_the_tour_lights_what_the_page_draws(the_page):
    from features.gap import tour
    from tour_check import missing
    assert missing(the_page, tour.STEPS) == []
