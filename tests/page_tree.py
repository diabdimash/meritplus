"""
Drawing a piece of a page without serving it, and reading back what was drawn.

The tests that used to read a function's source to learn what it would put on
the page call it instead, here, and look at the elements it made. Nothing is
served and no browser is involved: a NiceGUI `Client` holds the element tree,
JavaScript the code asks to run is written down rather than sent, and work
handed to the background is caught rather than left to run on its own.

    made = drawn(lambda: some_module.draw_thing(state))
    made.with_class('rec-tab')          # elements carrying a class
    made.text()                         # every label and piece of markup
    made.ran                            # scripts it asked the browser to run
    made.started                        # background work it began, by name

`drawn_async` is the same for a coroutine, and there the background work is
run to the end (`settle`) rather than dropped, so a step that is started
beside a click can be watched to finish.
"""

import asyncio
import inspect
from contextlib import contextmanager
from unittest import mock

from nicegui import background_tasks, ui
from nicegui.client import Client
from nicegui.page import page as a_page


class Started:
    """One piece of background work, by name, with the arguments it was given."""

    def __init__(self, work):
        code = getattr(work, 'cr_code', None)
        self.name = code.co_name if code else getattr(work, '__name__', '')
        frame = getattr(work, 'cr_frame', None)
        self.args = dict(frame.f_locals) if frame is not None else {}

    def __repr__(self):
        return f'Started({self.name})'


class Drawn:
    """What one call drew: the elements, the scripts it ran, the work it began."""

    def __init__(self, root, ran, started, client):
        self.root = root
        self.ran = ran
        self.started = started
        self.client = client
        self.pending = []

    # -- the tree ------------------------------------------------------------

    def all(self, under=None):
        """Every element drawn under `under` (or at all), in reading order."""
        if under is not None:
            return list(under.descendants())
        return [one for top in self.tops
                for one in top.descendants(include_self=top is not self.root)]

    @property
    def tops(self):
        """
        The drawing's own div, and anything hung beside it on the page's
        root -- a dialog built through `record_window.page_root` is.
        """
        content = getattr(self.client, 'content', None)
        beside = [one for one in (content.default_slot.children
                                  if content is not None else ())
                  if one is not self.root]
        return [self.root] + beside

    def with_class(self, name: str, under=None):
        return [one for one in self.all(under) if name in one.classes]

    def one(self, name: str, under=None):
        found = self.with_class(name, under)
        assert len(found) == 1, f'{len(found)} elements carry {name!r}'
        return found[0]

    def with_prop(self, key: str, value=None, under=None):
        return [one for one in self.all(under) if key in one.props
                and (value is None or one.props[key] == value)]

    def of_type(self, kind, under=None):
        return [one for one in self.all(under) if isinstance(one, kind)]

    def words(self, under=None):
        """Every label's text and every piece of markup, in order."""
        return _said(self.all(under))

    def text(self, under=None) -> str:
        return ' | '.join(self.words(under))

    def markup(self, under=None) -> str:
        """The markup handed to `ui.html` under an element, joined."""
        return ''.join(one.content for one in self.all(under)
                       if isinstance(getattr(one, 'content', None), str))

    @contextmanager
    def inside(self):
        """
        Back inside the drawing's client, with background work caught as it
        was while drawing -- for a click made after `drawn` has returned.
        """
        with mock.patch.object(background_tasks, 'create', self.caught):
            with self.client:
                with self.root:
                    yield self

    # -- background work ---------------------------------------------------

    async def settle(self):
        """Run what was started in the background until nothing is left."""
        while self.pending:
            now, self.pending = self.pending, []
            await asyncio.gather(*now)


def words(element):
    return _said(element.descendants())


def _said(elements):
    said = []
    for one in elements:
        text = getattr(one, 'text', None)
        if isinstance(text, str) and text:
            said.append(text)
        content = getattr(one, 'content', None)
        if isinstance(content, str) and content:
            said.append(content)
    return said


def handlers(element, kind: str = 'click'):
    """The Python handlers listening for one kind of event on an element."""
    want = kind.lower()
    return [one.handler for one in element._event_listeners.values()
            if one.type.lower() == want and one.handler is not None]


def click(element, event=None):
    """
    Call an element's click handlers as NiceGUI would, and return what they
    handed back -- a coroutine, where a handler is one, for the caller to await.
    """
    out = []
    for handler in handlers(element):
        try:
            got = handler(event)
        except TypeError:
            got = handler()
        out.append(got)
    return out


def _client(ran):
    client = Client(a_page(''), request=None)
    client.run_javascript = lambda code, timeout=1.0: ran.append(code)
    return client


def drawn(draw) -> Drawn:
    """Run `draw` inside a client of its own and keep everything it made."""
    ran, started = [], []

    def caught(work, *_a, **_k):
        started.append(Started(work))
        if inspect.iscoroutine(work):
            work.close()                # never run, never warned about

    client = _client(ran)
    with mock.patch.object(background_tasks, 'create', caught):
        with client:
            with ui.element('div') as root:
                draw()
    made = Drawn(root, ran, started, client)
    made.caught = caught
    return made


def drawn_page(monkeypatch, module, create, roster=None):
    """
    A whole page drawn, with what a test has none of stood in for: signing
    in, the shell around the page, the session and the rig roster.

    Returns the drawing, with what was put in the page's head and body and
    what `ui.on` was handed beside it, by event name.
    """
    from types import SimpleNamespace

    from core import session, sites

    head, body, listened = [], [], {}
    roster = dict(roster or {'site-a': 'Rig A'})
    monkeypatch.setattr(module, 'require_sign_in', lambda: True)
    monkeypatch.setattr(module, 'app_shell', lambda *a, **k: None)
    monkeypatch.setattr(sites, 'options', lambda: dict(roster))
    monkeypatch.setattr(sites, 'roster', lambda: [
        {'id': key, 'name': name} for key, name in roster.items()])
    monkeypatch.setattr(session, 'current',
                        lambda: SimpleNamespace(id='a-browser', auth=None))
    monkeypatch.setattr(ui, 'add_head_html',
                        lambda h, *a, **k: head.append(h))
    monkeypatch.setattr(ui, 'add_body_html',
                        lambda h, *a, **k: body.append(h))
    monkeypatch.setattr(ui, 'on', lambda name, handler, *a, **k:
                        listened.setdefault(name, []).append(handler))
    made = drawn(create)
    made.head = ''.join(head)
    made.body = ''.join(body)
    made.listened = listened
    return made


def drawn_async(draw) -> Drawn:
    """
    Await `draw()` inside a client of its own, then run whatever it handed
    to the background, and keep everything it made.

    `draw` may take the `Drawn` it is filling, to act on it part way through
    (click something, then settle); otherwise it takes nothing.
    """
    ran, started = [], []

    async def go():
        client = _client(ran)
        with client:
            with ui.element('div') as root:
                made = Drawn(root, ran, started, client)

                def caught(work, *_a, **_k):
                    started.append(Started(work))
                    made.pending.append(asyncio.ensure_future(work))

                with mock.patch.object(background_tasks, 'create', caught):
                    wants = len(inspect.signature(draw).parameters)
                    await (draw(made) if wants else draw())
                    await made.settle()
        return made

    return asyncio.run(go())
