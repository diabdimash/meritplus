"""
The NDT page built whole, and worked the way the browser works it.

Each button on the page is markup with a data-ndt-* attribute; one delegated
handler in the browser (style.WIRING) turns a click on it into an event, and
the page answers the event. A button wired at one end only does nothing, and
nothing is exactly what it looks like. These build the real page in a NiceGUI
client of its own, send the events the browser would, and look at what the
page drew and what the work now holds -- rather than at the source text of
the functions that do it.
"""
import re
from types import SimpleNamespace

import pytest
from nicegui import ui
from nicegui.client import Client
from nicegui.page import page as a_page

from core import session
from features.ndt import (answer, edits, gather, match, page, style, tofile,
                          tomerit)
from features.ndt.pagestate import Page

WHOLE = [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]
REPORT = 'Girth Weld Report.xls'


class Built:
    """One page, drawn into a client of its own, nothing served."""

    def __init__(self, client, work):
        self.client, self.work = client, work

    def fire(self, kind, args=None):
        heard = [one for one in self.client.layout._event_listeners.values()
                 if one.type == kind]
        assert heard, f'nothing on the page listens for {kind}'
        for one in heard:
            with self.client:
                one.handler(SimpleNamespace(args=args, client=self.client))

    def markup(self) -> str:
        return ''.join(str(getattr(e, 'content', '') or '')
                       for e in self.client.elements.values())

    def heard(self) -> set:
        return {one.type for one in self.client.layout._event_listeners.values()}


@pytest.fixture
def built(monkeypatch):
    mine = session.UserSession('ndt-events')
    monkeypatch.setattr(session, 'current', lambda: mine)
    monkeypatch.setattr(page, 'require_sign_in', lambda: True)
    monkeypatch.setattr(page, 'app_shell', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'run_javascript', lambda *a, **k: None)
    client = Client(a_page('/ndt-events'), request=None)
    try:
        with client:
            page.create_ndt_page()
        yield Built(client, mine.notes['ndt'])
    finally:
        Client.instances.pop(client.id, None)


def drop(built, names):
    built.fire('ndt_names', [{'p': one, 's': 100} for one in names])


# -- the girth weld report's slot ---------------------------------------------

def test_every_button_the_weld_slot_draws_is_answered(built):
    drop(built, WHOLE + [REPORT])
    drawn = set(re.findall(r'data-ndt-(weld\w+)', built.markup()))
    assert drawn == {'weldpick', 'weldoff'}, 'the slot, with the report in it'
    for name in drawn:
        assert f'data-ndt-{name}' in style.WIRING, name

    built.fire('ndt_weldoff', REPORT)
    assert built.work.edits.weld_report == {REPORT: False}

    built.fire('ndt_weldpick')
    chosen = set(re.findall(r'data-ndt-welddo="(\w+)"', built.markup()))
    assert chosen == {'cancel', 'use'}, 'the chooser, with nothing standing'
    assert 'data-ndt-welddo' in style.WIRING
    built.fire('ndt_pick', {'field': 'weld', 'value': REPORT})
    built.fire('ndt_welddo', 'use')
    assert built.work.edits.weld_report == {REPORT: True}


# -- taking files back off -------------------------------------------------------

def test_every_button_the_removal_dialog_draws_is_answered(built):
    drop(built, WHOLE)
    assert 'data-ndt-takeoff' in built.markup()
    built.fire('ndt_takeoff')
    assert 'data-ndt-widen' in built.markup(), 'the narrow scope first'
    built.fire('ndt_widen')
    assert 'data-ndt-narrow' in built.markup(), 'then the wide one'
    built.fire('ndt_narrow')
    assert built.work.remove_wide is False
    # With nothing filed there is nothing to remove, so no button to do it;
    # the event is still answered, and does nothing with nothing offered.
    built.fire('ndt_doremove')
    assert built.work.busy == ''
    for name in ('takeoff', 'widen', 'narrow', 'doremove'):
        assert f"'{name}'" in style.WIRING, name


# -- saying a joint is not one -----------------------------------------------

def test_the_disown_button_is_answered(built):
    drop(built, WHOLE)
    built.fire('ndt_disown', 'AMS-001')
    assert built.work.edits.not_a_joint == {'AMS-001'}
    assert "closest('[data-ndt-disown]')" in style.WIRING
    # Its files are set aside saying why, where an undo can reach them.
    assert 'AMS-001 is not a joint' in built.markup()


# -- the background reader ------------------------------------------------------

def placed(names, riser_id='r-1', number='026'):
    joint = gather.gather(names).joints[0]
    return SimpleNamespace(
        joint=joint, placed=True,
        riser=match.Riser(id=riser_id, number=number, serial='s', rig='Rig'))


def test_the_reader_is_asked_from_every_draw_before_the_panels(monkeypatch):
    """
    It used to run once, after the search, and never again: a joint placed
    afterwards or an inspection picked afterwards sat at "not checked" until
    somebody clicked it. The guard makes asking cheap, so every draw asks --
    and before the panels, so the reading state is set when they draw it.
    """
    said = []
    monkeypatch.setattr(tomerit, 'read_them',
                        lambda st, **k: said.append(('read', k)))
    monkeypatch.setattr(answer, '_headline',
                        lambda st, found: said.append('headline'))
    client = Client(a_page('/ndt-reader'), request=None)
    try:
        with client:
            state = Page.of(filenames=list(WHOLE),
                            answer=ui.element('div'))
            answer.rematch(state)
            answer.draw(state)
    finally:
        Client.instances.pop(client.id, None)
    assert said == [('read', {'quiet': True}), 'headline'] * 2


def test_the_unread_note_says_unread_rather_than_unreadable():
    """
    It counts the ones nobody has read. A read that fails is remembered as
    read so the loop does not come back to it for ever, so "could not be
    read" was never what this measured, and it sent somebody looking for a
    fault in Merit.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[{
        'id': 'i-1', 'type': {'id': 3}, 'riser': {'id': 'r-1'},
        'dateCreated': 1780000000, 'status': {'name': 'CONFIRMED'}}])
    assert tofile.still_to_read(state) == ['i-1']
    client = Client(a_page('/ndt-unread'), request=None)
    try:
        with client:
            tomerit.unread_note(state)
        said = ''.join(str(getattr(e, 'content', '') or '')
                       for e in client.elements.values())
    finally:
        Client.instances.pop(client.id, None)
    assert '1 of the inspections these are headed for has not been read yet' \
        in said
    assert 'could not be' not in said


def test_corrections_made_on_the_page_are_kept_by_the_work(built):
    """What the next page is built from is what this one was told."""
    drop(built, WHOLE + ['odd.txt'])
    built.fire('ndt_fix', 0)
    built.fire('ndt_fixdo', 'out')
    assert isinstance(built.work.edits, edits.Edits)
    assert built.work.edits.dropped == {'odd.txt'}


# -- the guided tour --------------------------------------------------------

def test_the_tour_lights_what_the_page_draws(monkeypatch):
    """Every step said to be on the empty page is on the empty page."""
    from page_tree import drawn_page
    from tour_check import missing
    from features.ndt import tour
    mine = session.UserSession('ndt-tour')
    monkeypatch.setattr(ui, 'run_javascript', lambda *a, **k: None)

    def create():
        # drawn_page stands in a session with no notes; this page keeps
        # its work on a real one.
        monkeypatch.setattr(session, 'current', lambda: mine)
        page.create_ndt_page()

    made = drawn_page(monkeypatch, page, create)
    assert missing(made, tour.STEPS) == []


def test_the_tour_lights_what_a_drop_brings_up(built):
    """
    The steps that wait for a drop find their part once there is one.

    All but one: confirming needs something to have been filed.
    """
    from types import SimpleNamespace as Made
    from tour_check import found
    from features.ndt import tour
    drop(built, WHOLE + ['odd.txt'])
    made = Made(all=lambda: list(built.client.elements.values()))
    later = {'[data-tour="ndt-confirm"]'}
    unlit = [s.title for s in tour.STEPS
             if s.target and s.target not in later
             and not found(made, s.target)]
    assert unlit == []


def test_every_tour_example_builds_from_the_page_s_own_drawing():
    """
    Each example is drawn by the page's code from made-up data, and leaves
    off the attributes the page's scripts find their rows by.
    """
    from features.ndt import tour
    drawn = {s.title: s.sample_html() for s in tour.STEPS if s.sample}
    assert len(drawn) == 9
    for title, html in drawn.items():
        assert html.strip(), title
        assert not re.search(r'\sdata-(?!tour=)', html), title
        assert 'zoom' not in html, title
        # Nothing in an example can be reached from the keyboard.
        for tag in re.findall(r'<(?:button|input|summary)\b[^>]*>', html):
            assert 'tabindex="-1"' in tag, (title, tag)
    assert 'ndt-jrow' in drawn['Every joint, tube by tube']
    assert 'ndt-file-row' in drawn['Where each joint goes']


def test_the_examples_in_the_page_hold_the_part_each_step_lights():
    """
    Drawn where the real part will be, the example has to hold the part:
    the step lights it there, or else lights the whole example. One answer
    column is shared by the steps about its panels and buttons.
    """
    from types import SimpleNamespace as Made
    from tour_check import found
    from features.ndt import tour
    placed = [s for s in tour.STEPS if s.sample_at]
    assert {s.sample_at for s in placed} == {tour.ANSWER, tour.FILES}
    for s in placed:
        drawn = Made(all=lambda h=s.sample_html(): [
            Made(content=h, classes=[], props={})])
        assert found(drawn, s.target), s.title
    shared = {s.sample for s in placed if s.sample_at == tour.ANSWER}
    assert len(shared) == 1
    # The two windows stay in the card: they have no place on the page.
    assert {s.title for s in tour.STEPS if s.sample and not s.sample_at} \
        == {'Put it right', 'Remove NDT files'}
