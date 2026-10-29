"""
The assets mode of the Bolts & Inserts page, as markup.

What a person is told, what stands between them and the write, and that
every button is listened for at both ends.
"""

import json
import pathlib
from types import SimpleNamespace

from bolts_drawn import data_attributes, draw_page, emitted, listened_for
from features.bolts import assets, changes, page
from features.bolts.sheet import Row

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
ASSETS = json.loads((FIXTURES / 'search_bolts_inserts.json').read_text())
RECORD = json.loads((FIXTURES / 'get_bolt_insert.json').read_text())['boltInsert']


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


def grab(fn, state):
    cap = Capture()
    was, assets.ui = assets.ui, cap
    try:
        fn(state)
    finally:
        assets.ui = was
    return ''.join(cap.out)


def a_state(**more):
    a = assets.fresh()
    a.update({'right': Capture(), 'read_el': Capture(), 'sheet_el': Capture(),
              'sites': ['c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'],
              'rows': ASSETS['boltsAndInserts'], 'read': True, 'whole': True})
    a.update(more)
    return {'assets': a}


def a_plan():
    plan = changes.match([Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13'}),
                          Row(3, 'NE 99-99', {'rfid': 'x'})],
                         ASSETS['boltsAndInserts'])
    changes.settle(plan.matched[0], RECORD)
    return plan


# -- what is drawn ----------------------------------------------------------

def test_before_a_read_it_says_what_to_do():
    html = grab(assets._draw_right, a_state(read=False, rows=[]))
    assert 'Nothing read yet' in html
    assert 'Nothing is changed until the number is typed' in html


def test_after_a_read_it_counts_the_assets_and_their_kinds():
    html = grab(assets._draw_right, a_state())
    assert '<span class="bi-big">2</span>' in html
    assert '2 inserts' in html


def test_a_short_read_withholds_everything():
    html = grab(assets._draw_right, a_state(whole=False,
                                            trouble='counts 1,202 and serves 100.'))
    assert 'counts 1,202 and serves 100.' in html
    assert 'nothing can be applied until a read completes' in html


def test_the_plan_lists_every_change_and_what_was_not_used():
    from features.bolts import sheet
    read = sheet.Read(True, rows=[], problems=["line 5, Kind: 'Screw' is not "
                                               "Bolt, Insert, 0 or 1"])
    state = a_state(sheet=read, plan=a_plan())
    html = grab(assets._draw_right, state)
    assert '<span class="f">Marking</span>' in html
    assert '<span class="was" title="NE 42-12">NE 42-12</span>' in html
    assert '<span class="now" title="NE 42-13">NE 42-13</span>' in html
    assert '<div class="ba-head">' in html, 'the list has a heading row'
    assert 'data-ba-tick=' in html and 'data-ba-tickall=' in html
    assert 'data-ba-look' in html, 'and a search over what is drawn'
    assert '1 change on 1 asset, to Marking' in html
    assert 'NE 99-99 is not an asset on these sites' in html
    assert 'Screw' in html and 'is not Bolt, Insert, 0 or 1' in html
    assert 'data-ba-apply' in html and 'Change 1...' in html


def test_apply_is_withheld_without_a_whole_read():
    from features.bolts import sheet
    state = a_state(sheet=sheet.Read(True), plan=a_plan(), whole=False)
    html = grab(assets._draw_right, state)
    assert 'data-ba-apply disabled' in html
    assets._apply(state)
    assert state['assets']['busy'] == ''


def test_the_run_and_the_outcome_say_checked():
    plan = a_plan()
    state = a_state(busy='applying', run={
        'total': 3, 'current': 'NE 25-15', 'halted': '',
        'done': [(plan.matched[0], 'done', ''),
                 (plan.matched[0], 'refused', 'Locked')]})
    html = grab(assets._draw_right, state)
    assert '2 of 3' in html and 'changed and checked' in html
    assert 'data-ba-stop' in html

    state = a_state(outcome={
        'total': 3, 'stopped': False,
        'halted': 'Part number moved without being asked: H460 became empty',
        'done': [(plan.matched[0], 'done', ''),
                 (plan.matched[0], 'drifted',
                  'Part number moved without being asked: H460 became '
                  'empty')]})
    html = grab(assets._draw_right, state)
    assert 'then stopped by the check' in html
    assert 'Merit changed something that was not asked for' in html
    assert 'data-ba-log' in html and 'data-ba-read' in html


# -- the write, checked --------------------------------------------------------

def test_one_asset_is_read_changed_saved_and_read_back():
    plan = a_plan()
    planned = plan.matched[0]
    calls = []
    after = dict(RECORD, markingInformation='NE 42-13')

    class Api:
        def get_bolt_asset(self, ident):
            calls.append(('get', ident))
            return RECORD if len(calls) == 1 else after

        def save_bolt_asset(self, record):
            calls.append(('save', record['markinginformation'],
                          record['partnumber']))
            return True, ''

    got = assets._change_one(Api(), planned)
    assert got[1] == 'done'
    assert calls[0] == ('get', planned.asset_id)
    assert calls[1] == ('save', 'NE 42-13', 'H460-13-303'), \
        'the whole record, with the change on it'
    assert calls[2] == ('get', planned.asset_id)


def test_a_save_that_erased_a_field_is_drift_and_names_the_field():
    plan = a_plan()
    planned = plan.matched[0]
    after = dict(RECORD, markingInformation='NE 42-13', partNumber=None)

    class Api:
        n = 0

        def get_bolt_asset(self, ident):
            self.n += 1
            return RECORD if self.n == 1 else after

        def save_bolt_asset(self, record):
            return True, ''

    got = assets._change_one(Api(), planned)
    assert got[1] == 'drifted'
    assert 'Part number moved without being asked' in got[2]


def test_a_refusal_is_kept_in_merits_words():
    planned = a_plan().matched[0]

    class Api:
        def get_bolt_asset(self, ident):
            return RECORD

        def save_bolt_asset(self, record):
            return False, 'Locked by an inspection'

    assert assets._change_one(Api(), planned) == \
        (planned, 'refused', 'Locked by an inspection')


# -- the wiring ------------------------------------------------------------------

def everything_the_mode_draws(made):
    """The markup of the mode in every state it can be in, joined."""
    from features.bolts import sheet
    plan = a_two_change_plan()
    out = [made.markup()]
    for state in (a_state(read=False, rows=[]),
                  a_state(busy='reading', read=False),
                  a_state(sheet=sheet.Read(True), plan=plan,
                          left_out={changes.mark(plan.matched[0],
                                                 plan.matched[0].changes[0])}),
                  a_state(busy='applying', run={
                      'total': 2, 'current': 'NE 42-12', 'done': []}),
                  a_state(outcome={'total': 1, 'stopped': False, 'halted': '',
                                   'done': [(plan.matched[0], 'refused',
                                             'Locked')]})):
        state['assets']['plan_bar'] = Capture()
        for draw in (assets._draw_read, assets._draw_sheet_box,
                     assets._draw_right, assets._draw_plan_bar):
            out.append(grab(draw, state))
    return ''.join(out)


def test_every_button_the_mode_draws_is_listened_for_at_both_ends(monkeypatch):
    """
    The contract between the three ends of a button: the data attribute the
    markup carries, the delegated handler in `assets.WIRING` that looks for
    it and sends an event, and the `ui.on` in Python that answers. A button
    wired at one end only does nothing, and nothing says so.

    Reading the script for the names it uses is the only way to see the
    browser's end without a browser; nothing else of its text is asserted.
    """
    drawn_page = draw_page(monkeypatch)
    markup = everything_the_mode_draws(drawn_page.made)
    worn = data_attributes(markup, 'ba')
    assert {'read', 'blank', 'filled', 'pick', 'file', 'apply', 'stop', 'log',
            'tick', 'tickall', 'row', 'look'} <= worn
    heard = listened_for(assets.WIRING, 'ba')
    assert worn <= heard, f'drawn and never listened for: {worn - heard}'

    sent = emitted(assets.WIRING, 'ba')
    assert {'ba_read', 'ba_blank', 'ba_filled', 'ba_apply', 'ba_stop',
            'ba_log', 'ba_sheet', 'ba_tick', 'ba_tickall'} <= sent
    answered = set(drawn_page.listened)
    assert sent <= answered, f'sent and never answered: {sent - answered}'
    assert 'ba_reset' not in answered, \
        'Start over belongs to the page, on the switch row'
    assert assets.WIRING in drawn_page.body, 'and the script is on the page'


def test_the_page_has_two_modes_and_builds_both(monkeypatch):
    """
    Both halves are built at once and the switch only shows one or the
    other, so switching back loses nothing -- and nothing is done by running
    a script from the server, which a background task has no page to do.
    """
    from nicegui import ui
    drawn_page = draw_page(monkeypatch)
    state, made = drawn_page.state, drawn_page.made
    assert len(made.with_class('bi-cols')) == 2
    assert state['insp_cols'].visible and not state['assets_cols'].visible
    assert data_attributes(made.markup(), 'bi') >= {'mode'}
    assert 'mode' in listened_for(page.WIRING, 'bi')
    assert 'bi_mode' in emitted(page.WIRING, 'bi')

    for handler in drawn_page.listened['bi_mode']:
        handler(SimpleNamespace(args='assets'))
    assert not state['insp_cols'].visible and state['assets_cols'].visible
    switch = made.markup(state['modes_el'])
    assert 'data-bi-mode="assets"' in switch.split('bi-mode on')[1][:40]

    for handler in drawn_page.listened['bi_mode']:
        handler(SimpleNamespace(args='not-a-mode'))
    assert state['assets_cols'].visible, 'an unknown mode changes nothing'
    assert made.ran == [], 'nothing runs a script from the server'
    assert not [one for one in made.all() if isinstance(one, ui.html)
                and '<script' in one.content]


def test_the_sheet_card_is_three_numbered_steps():
    html = grab(assets._draw_sheet_box, a_state())
    assert html.count('class="ba-step"') == 3
    assert 'Get a sheet' in html and 'Bring it back' in html
    assert 'data-ba-filled' in html and 'data-ba-blank' in html
    assert 'data-ba-pick' in html


def test_the_sheet_card_says_what_came_of_the_sheet():
    from features.bolts import sheet
    read = sheet.Read(True, columns=[__import__(
        'features.bolts.fields', fromlist=['FIELDS']).FIELDS[0]],
        rows=[Row(2, 'NE 42-12', {'assettype': 1})], ignored=['Site'])
    state = a_state(sheet=read, sheet_name='changes.xlsx')
    html = grab(assets._draw_sheet_box, state)
    assert 'changes.xlsx' in html
    assert '1 row with something to change' in html
    assert '<span class="ba-col">Kind</span>' in html, 'the column filled in'
    assert '<span class="ba-col off">Site</span>' in html, 'the one ignored'


def test_an_unreadable_sheet_says_so_in_its_own_colour():
    from features.bolts import sheet
    state = a_state(sheet=sheet.Read(False, 'No Serial column.'),
                    sheet_name='wrong.xlsx')
    html = grab(assets._draw_sheet_box, state)
    assert 'ba-sheet bad' in html and 'No Serial column.' in html


def test_no_control_characters_in_the_stylesheet():
    """
    A CSS escape written into a Python string once came out as an octal
    escape: a control character in the sheet and the digits 92 on screen.
    Not a style snapshot -- any control character is a string mistake,
    whatever the rules around it say.
    """
    from features.bolts import look
    assert not [c for c in look.CSS if ord(c) < 32 and c != chr(10)]


def test_the_caveats_are_drawn_apart_from_the_sentence():
    from features.bolts import sheet
    state = a_state(sheet=sheet.Read(True), plan=a_plan())
    html = grab(assets._draw_right, state)
    assert 'class="bi-sentence"' in html
    assert 'class="ba-asides"' in html
    sentence = html[html.index('bi-sentence'):html.index('ba-asides')]
    assert 'not an asset on these sites' not in sentence


# -- leaving a change out ---------------------------------------------------

def a_two_change_plan():
    """One asset, two changes, so a tick can take one and leave the other."""
    plan = changes.match([Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13',
                                              'rfid': 'E200ABCD'})],
                         ASSETS['boltsAndInserts'])
    changes.settle(plan.matched[0], RECORD)
    return plan


def test_a_change_can_be_left_out_and_the_count_follows():
    plan = a_two_change_plan()
    state = a_state(plan=plan)
    a = state['assets']
    assert len(assets._wanted(a).to_do[0].changes) == 2

    mark = changes.mark(plan.matched[0], plan.matched[0].changes[0])
    a['plan_bar'] = Capture()
    assets._tick(state, mark)
    wanted = assets._wanted(a)
    assert [c.field.key for c in wanted.to_do[0].changes] == ['rfid']
    assets._tick(state, mark)
    assert len(assets._wanted(a).to_do[0].changes) == 2


def test_leaving_every_change_out_leaves_nothing_to_do():
    plan = a_two_change_plan()
    state = a_state(plan=plan)
    state['assets']['plan_bar'] = Capture()
    assets._tick_all(state, 0)
    assert assets._wanted(state['assets']).to_do == []
    assets._tick_all(state, 1)
    assert len(assets._wanted(state['assets']).to_do) == 1


def test_an_asset_emptied_by_hand_is_not_called_already_so():
    """
    "Already says what Merit holds" and "you unticked it" are different
    things, and the first is settled at the diff rather than read off an
    empty list.
    """
    plan = a_two_change_plan()
    state = a_state(plan=plan)
    state['assets']['plan_bar'] = Capture()
    assets._tick_all(state, 0)
    assert assets._wanted(state['assets']).already_so == []


def test_the_bar_says_how_many_were_left_out():
    plan = a_two_change_plan()
    state = a_state(plan=plan)
    a = state['assets']
    a['left_out'] = {changes.mark(plan.matched[0], plan.matched[0].changes[0])}
    a['plan_bar'] = Capture()
    html = grab(assets._draw_plan_bar, state)
    assert '1 change left out by hand' in html
    assert 'Change 1...' in html


def test_the_write_takes_the_ticked_changes_only():
    plan = a_two_change_plan()
    state = a_state(plan=plan)
    a = state['assets']
    a['plan_bar'] = Capture()
    a['left_out'] = {changes.mark(plan.matched[0], plan.matched[0].changes[0])}
    sent = []
    was = assets.asyncio.create_task
    assets.asyncio.create_task = lambda coro: (coro.close(), sent.append(1))
    try:
        assets._apply(state)
    finally:
        assets.asyncio.create_task = was
    assert a['run']['total'] == 1, 'one asset, and only its ticked change'


def planned(monkeypatch, at_a_time):
    """
    Plan a two-row sheet against a client that says how it was asked: how
    many records each `spread` was handed, and which were fetched.
    """
    import asyncio
    from features.bolts import sheet as sheetmod
    asked = {'spread': [], 'fetched': []}

    class Api:
        def __init__(self, _auth):
            pass

        def spread(self, jobs):
            asked['spread'].append(len(jobs))
            return [job() for job in jobs]

        def get_bolt_asset(self, ident):
            asked['fetched'].append(ident)
            return dict(RECORD, id=ident)

    monkeypatch.setattr(assets, 'MeritAPIClient', Api)
    monkeypatch.setattr(assets.session, 'get_auth', lambda: None)
    monkeypatch.setattr(assets, 'AT_A_TIME', at_a_time)
    redrawn = []
    monkeypatch.setattr(assets, '_draw_right', redrawn.append)
    state = a_state(sheet=sheetmod.Read(True, rows=[
        Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13'}),
        Row(3, 'NE 25-15', {'rfid': 'E200'})]))
    asyncio.run(assets._plan(state))
    return state['assets'], asked, redrawn


def test_the_matched_records_are_read_a_batch_at_a_time(monkeypatch):
    """
    One at a time, two hundred and forty rows was two hundred and forty
    round trips end to end, and the column was redrawn every fifth of them.
    """
    assert assets.AT_A_TIME >= 12
    a, asked, redrawn = planned(monkeypatch, assets.AT_A_TIME)
    assert asked['spread'] == [2], 'both records in one parallel batch'
    assert len(asked['fetched']) == 2
    assert len(a['plan'].matched) == 2 and a['planning'] == (2, 2)
    assert redrawn == [], 'one batch, so nothing to redraw part way'


def test_more_matches_than_a_batch_are_read_in_several(monkeypatch):
    a, asked, redrawn = planned(monkeypatch, 1)
    assert asked['spread'] == [1, 1]
    assert a['planning'] == (2, 2)
    assert len(redrawn) == 1, 'the column moves between batches'


def test_the_dialog_says_only_what_is_about_to_happen():
    """
    What the sheet asked for and could not have is on the panel behind it.
    In the moment before typing a number it is somebody else's news.
    """
    import html
    from page_tree import drawn
    plan = changes.match([Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13'}),
                          Row(3, 'NE 25-15', {'rfid': 'x'})],
                         ASSETS['boltsAndInserts'])
    changes.settle(plan.matched[0], RECORD)
    changes.settle(plan.matched[1], dict(RECORD, rfid='x'))
    assert plan.already_so, 'one row asks for what Merit already holds'
    state = a_state(plan=plan)
    asides = changes.asides(plan)
    assert asides
    made = drawn(lambda: assets._confirm(state))
    said = made.markup()
    assert html.escape(changes.sentence(
        plan, assets._site_names(state['assets']))) in said
    for one in asides:
        assert html.escape(one) not in said, one
    assert f'Type <b>{len(plan.to_do):,}</b> to confirm.' in said


# -- what a sheet with no read behind it does -------------------------------

def test_a_sheet_arriving_before_a_read_starts_the_read():
    """
    Nothing can be said about a sheet until the assets are read, and a sheet
    arriving is somebody asking for that. Waiting for a button nobody knows
    is waiting is how a page looks broken.
    """
    import base64
    from features.bolts import sheet as sheetmod
    blob = sheetmod.write(ASSETS['boltsAndInserts'], {})
    state = a_state(read=False, rows=[])
    a = state['assets']
    started = []
    was_read, was_task = assets._read, assets.asyncio.create_task
    assets._read = lambda st: started.append('read')
    assets.asyncio.create_task = lambda coro: coro.close()
    try:
        assets._sheet(state, {'name': 'x.xlsx',
                              'data': 'base64,' + base64.b64encode(blob).decode()})
    finally:
        assets._read, assets.asyncio.create_task = was_read, was_task
    assert started == ['read'], 'the read begins on its own'
    assert a['sheet'].ok


def test_choosing_a_site_with_a_sheet_already_in_hand_starts_the_read():
    from features.bolts import sheet as sheetmod
    state = a_state(read=False, rows=[], sites=[])
    state['assets']['sheet'] = sheetmod.Read(True, rows=[Row(2, 'x', {'rfid': 'y'})])
    started = []
    was = assets._read
    assets._read = lambda st: started.append('read')
    try:
        assets._sites_changed(state, ['s-1'])
    finally:
        assets._read = was
    assert started == ['read']


def test_the_button_says_it_is_reading_while_it_reads():
    html = grab(assets._draw_read, a_state(busy='reading', read=False))
    assert 'Reading the assets...' in html
    assert 'ndt-spinner' in html and 'bi-find busy' in html
    assert 'data-ba-read disabled' in html


def test_with_a_sheet_and_no_site_the_button_says_what_it_wants():
    from features.bolts import sheet as sheetmod
    state = a_state(read=False, rows=[], sites=[])
    state['assets']['sheet'] = sheetmod.Read(True, rows=[Row(2, 'x', {'rfid': 'y'})])
    html = grab(assets._draw_read, state)
    assert 'Choose a site and the assets are read' in html


def test_this_half_tells_the_page_when_it_has_started():
    told = []
    state = {'assets': dict(assets.fresh(), told=lambda: told.append(1))}
    assets._told(state)
    assert told == [1]
    assets._told({'assets': assets.fresh()})          # and nothing without one


def test_the_bar_is_drawn_inside_the_card_not_after_it():
    """
    Written as one block of markup with the panel div left open, the
    browser closed it and the bar element became a sibling: a strip
    floating under the card with the number and the button on it.
    """
    from features.bolts import sheet
    from page_tree import drawn
    state = a_state(sheet=sheet.Read(True), plan=a_two_change_plan())
    made = drawn(lambda: assets._draw_plan(state))
    bar = state['assets']['plan_bar']
    panel = made.one('panel')
    assert bar in made.all(panel), 'the bar is inside the card'
    assert 'data-ba-apply' in made.markup(bar), 'and carries the button'
    for one in made.all(panel):
        markup = getattr(one, 'content', None)
        if isinstance(markup, str):
            assert markup.count('<div') == markup.count('</div>'), \
                'every piece of markup closes what it opens'
