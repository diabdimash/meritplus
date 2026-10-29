"""
What the NDT page leaves behind in the session, which lives twelve hours.

The work is held on the session so a reconnect finds it. The same dict held
the page's own elements -- the rail, the answer column, dialogs -- and
NiceGUI 2.22 does not clear a deleted element's children, so each reload
left another page's subtree alive in the session. The inspection bodies the
filing panel reads were kept without end as well.
"""
import asyncio
from types import SimpleNamespace

import pytest
from nicegui import Client, ui
from nicegui.page import page as nicegui_page

from features.ndt import pagestate, tofile

@pytest.fixture
def client():
    made = Client(nicegui_page('/ndt-memory-test'), request=None)
    try:
        yield made
    finally:
        Client.instances.pop(made.id, None)


def test_elements_stay_with_the_page_and_the_work_goes_to_the_session(client):
    kept = {'filenames': ['a.scn']}
    state = pagestate.OnePage(kept)
    with client:
        state['answer'] = ui.element('div')
        state['note_rigs'] = ui.label('')
    state['sites'] = ['s1']
    state['gathering'] = object()          # worked out per draw
    assert set(kept) == {'filenames', 'sites'}, 'no element reached the session'
    assert state['answer'] is not None and state['filenames'] == ['a.scn']

    # The next page is built from the session alone.
    again = pagestate.OnePage(kept)
    assert again.get('answer') is None and again.get('gathering') is None
    assert again['sites'] == ['s1']


def test_a_key_that_held_an_element_stays_on_the_page_when_cleared(client):
    kept = {}
    state = pagestate.OnePage(kept)
    with client:
        state['weld_dialog'] = ui.element('div')
    state['weld_dialog'] = None
    assert 'weld_dialog' not in kept
    assert state['weld_dialog'] is None


def test_a_session_saved_with_elements_in_it_lets_them_go(client):
    with client:
        stale = ui.element('div')
    kept = {'filenames': [], 'setup': stale, 'survey': object(),
            '_suggest': {}, 'owner': 'me'}
    pagestate.OnePage(kept)
    assert set(kept) == {'filenames', 'owner'}


def test_the_mapping_behaves_like_the_dict_it_replaced():
    kept = {'detail': {'i-1': {}}}
    state = pagestate.OnePage(kept)
    assert state.setdefault('detail', {}) is kept['detail']
    assert state.setdefault('ticked', set()) == set() and 'ticked' in kept
    state.pop('_suggest', None)
    assert 'detail' in state and len(state) == 2
    del state['ticked']
    assert 'ticked' not in kept
    with pytest.raises(KeyError):
        del state['ticked']


# -- the inspections the filing panel reads ---------------------------------

def test_bodies_nothing_is_headed_for_are_let_go_past_a_few(monkeypatch):
    monkeypatch.setattr(tofile, 'headed_for', lambda state: ['n1', 'n2'])
    held = {f'old-{n}': {'n': n} for n in range(40)}
    held.update(n1={}, n2={})
    tofile._let_go({}, held, keep=['old-0'])
    others = [k for k in held if k.startswith('old-')]
    assert 'n1' in held and 'n2' in held, 'what is on screen is kept'
    assert 'old-0' in held, 'what was just read is kept'
    # The newest of the rest, and no more than the bound.
    assert len(others) == tofile.KEEP_OTHERS + 1
    assert 'old-39' in held and 'old-5' not in held


def test_reading_more_does_not_grow_the_cache_without_end(monkeypatch):
    on_screen = {'ids': []}
    monkeypatch.setattr(tofile, 'headed_for', lambda state: on_screen['ids'])
    monkeypatch.setattr(tofile.session, 'get_auth', lambda: object())

    class Merit:
        def __init__(self, auth):
            pass

        def spread(self, jobs):
            return [job() for job in jobs]

        def get_inspection_detail(self, ident):
            return {'data': {'inspection': {'id': ident}}}

    monkeypatch.setattr(tofile, 'MeritAPIClient', Merit)
    state = {}
    for rig in range(10):              # somebody moves through ten rigs
        on_screen['ids'] = [f'r{rig}-{n}' for n in range(8)]
        asyncio.run(tofile.read_some(state, on_screen['ids']))
    held = state['detail']
    assert all(i in held for i in on_screen['ids'])
    assert len(held) <= 8 + tofile.KEEP_OTHERS
