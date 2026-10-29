"""
What the NDT page leaves behind in the session, which lives twelve hours.

The work is held on the session so a reconnect finds it. The same dict once
held the page's own elements -- the rail, the answer column, dialogs -- and
NiceGUI 2.22 does not clear a deleted element's children, so each reload
left another page's subtree alive in the session. The work is a dataclass of
its own now, which refuses an element, and the page keeps its elements on a
Page that goes when it does. The inspection bodies the filing panel reads
were kept without end as well.
"""
import asyncio
import dataclasses

import pytest
from nicegui import Client, ui
from nicegui.element import Element
from nicegui.page import page as nicegui_page

from core import session
from features.ndt import page, tofile
from features.ndt.pagestate import Page, Work


@pytest.fixture
def client():
    made = Client(nicegui_page('/ndt-memory-test'), request=None)
    try:
        yield made
    finally:
        Client.instances.pop(made.id, None)


def _elements_in(value, seen=None):
    """Every element reachable from a value, through containers and objects."""
    seen = set() if seen is None else seen
    if id(value) in seen:
        return []
    seen.add(id(value))
    if isinstance(value, Element):
        return [value]
    if isinstance(value, dict):
        items = list(value.keys()) + list(value.values())
    elif isinstance(value, (list, tuple, set, frozenset)):
        items = list(value)
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        items = [getattr(value, f.name) for f in dataclasses.fields(value)]
    else:
        return []
    out = []
    for one in items:
        out += _elements_in(one, seen)
    return out


@pytest.fixture
def one_browser(monkeypatch):
    """The page's way in, with one session behind it and no sign-in."""
    mine = session.UserSession('ndt-memory-test')
    monkeypatch.setattr(session, 'current', lambda: mine)
    monkeypatch.setattr(page, 'require_sign_in', lambda: True)
    monkeypatch.setattr(page, 'app_shell', lambda *a, **k: None)
    return mine


def test_a_built_page_leaves_only_work_on_the_session(one_browser):
    made = Client(nicegui_page('/ndt-memory-built'), request=None)
    try:
        with made:
            page.create_ndt_page()
        kept = one_browser.notes['ndt']
        assert isinstance(kept, Work)
        assert kept.owner == one_browser.id
        # The page drew a rail, an answer column, notes to write into: none
        # of them is reachable from what the session keeps.
        assert any(isinstance(e, ui.html) for e in made.elements.values())
        assert _elements_in(kept) == [], 'no element reached the session'
    finally:
        Client.instances.pop(made.id, None)


def test_the_next_page_is_built_from_the_same_work(one_browser):
    first = Client(nicegui_page('/ndt-memory-one'), request=None)
    second = Client(nicegui_page('/ndt-memory-two'), request=None)
    try:
        with first:
            page.create_ndt_page()
        kept = one_browser.notes['ndt']
        kept.filenames.append('AMS-001-MW.scn')
        with second:
            page.create_ndt_page()
        assert one_browser.notes['ndt'] is kept, 'the work carried across'
        drawn = ' '.join(str(getattr(e, 'content', '') or '')
                         for e in second.elements.values())
        assert '1 files read' in drawn, 'and the new page drew it'
    finally:
        for one in (first, second):
            Client.instances.pop(one.id, None)


def test_the_work_refuses_an_element(client):
    with client:
        stale = ui.element('div')
    work = Work()
    with pytest.raises(TypeError):
        work.fixing = stale
    with pytest.raises(TypeError):
        Work(running=stale)
    # The page holds it, and a page goes with its browser.
    state = Page(work=work, answer=stale)
    assert state.answer is stale and _elements_in(work) == []


def test_a_name_misspelt_is_an_error_rather_than_none():
    state = Page()
    with pytest.raises(AttributeError):
        state.work.filenamez
    with pytest.raises(AttributeError):
        state.work.filenamez = []
    with pytest.raises(AttributeError):
        state.anwser = None
    with pytest.raises(TypeError):
        Page.of(filenamez=[])


def test_a_page_is_built_by_fields_from_either_half():
    state = Page.of(filenames=['a.scn'], shown=['x'])
    assert state.work.filenames == ['a.scn'] and state.shown == ['x']
    kept = Work(sites=['s-1'])
    assert Page.of(work=kept).work is kept
    with pytest.raises(TypeError):
        Page.of(work=kept, sites=['s-2'])


# -- the inspections the filing panel reads ---------------------------------

def test_bodies_nothing_is_headed_for_are_let_go_past_a_few(monkeypatch):
    monkeypatch.setattr(tofile, 'headed_for', lambda state: ['n1', 'n2'])
    held = {f'old-{n}': {'n': n} for n in range(40)}
    held.update(n1={}, n2={})
    tofile._let_go(Page.of(), held, keep=['old-0'])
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
    state = Page.of()
    for rig in range(10):              # somebody moves through ten rigs
        on_screen['ids'] = [f'r{rig}-{n}' for n in range(8)]
        asyncio.run(tofile.read_some(state, on_screen['ids']))
    held = state.work.detail
    assert all(i in held for i in on_screen['ids'])
    assert len(held) <= 8 + tofile.KEEP_OTHERS
