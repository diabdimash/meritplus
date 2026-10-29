"""
The Bolts & Inserts page drawn whole, without a browser, for the tests that
ask what it puts on the page and what it listens for.

Signing in, the shell and the site roster are stood in for; everything else
is the page's own code. What `ui.on`, `ui.add_head_html` and
`ui.add_body_html` were handed is written down beside the element tree, and
the state dict the page built is caught on its way into the assets half.
"""

import re
from types import SimpleNamespace

from nicegui import ui

from features.bolts import assets, page
from page_tree import drawn

ROSTER = {'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62': 'Rig One',
          'c220e420-3c7c-11ea-91fd-0e6ba5b74c62': 'Rig Two'}


def draw_page(monkeypatch):
    listened, head, body, held = {}, [], [], {}
    monkeypatch.setattr(page, 'require_sign_in', lambda: True)
    monkeypatch.setattr(page, 'app_shell', lambda *a, **k: None)
    monkeypatch.setattr(page.sites, 'options', lambda: dict(ROSTER))
    monkeypatch.setattr(ui, 'on', lambda name, handler, *a, **k:
                        listened.setdefault(name, []).append(handler))
    monkeypatch.setattr(ui, 'add_head_html', lambda h, *a, **k: head.append(h))
    monkeypatch.setattr(ui, 'add_body_html', lambda h, *a, **k: body.append(h))
    real_build = assets.build

    def build(state, told=None):
        held['state'] = state
        return real_build(state, told)

    monkeypatch.setattr(assets, 'build', build)
    made = drawn(page.create_bolts_page)
    return SimpleNamespace(made=made, state=held['state'], listened=listened,
                           head=''.join(head), body=''.join(body))


def data_attributes(markup: str, prefix: str):
    """Every `data-<prefix>-name` attribute in some markup, by name."""
    return set(re.findall(rf'data-{prefix}-([a-z]+)', markup))


def emitted(script: str, prefix: str):
    """
    Every event a page's script sends to Python: the ones named outright,
    and the ones built from the `pairs` table it walks for plain buttons.
    """
    names = set(re.findall(rf"emitEvent\('({prefix}_[a-z]+)'", script))
    table = re.search(r'var pairs = \[(.*?)\];', script, re.S)
    if table:
        cells = re.findall(r"'([a-z_-]+)'", table.group(1))
        if any('-' in one for one in cells):        # [['bi-find', 'bi_find']]
            names |= {one for one in cells if '_' in one}
        else:                                       # ['read', 'blank', ...]
            names |= {f'{prefix}_{one}' for one in cells}
    return names


def listened_for(script: str, prefix: str):
    """
    Every `data-<prefix>-name` the script looks for on a click or input, or
    reads off an element it found (`el.dataset.<prefix>Name`).
    """
    named = set(re.findall(rf"\[data-{prefix}-([a-z]+)", script))
    named |= {one.lower() for one in
              re.findall(rf"dataset\.{prefix}([A-Z][a-z]*)", script)}
    table = re.search(r'var pairs = \[(.*?)\];', script, re.S)
    if table:
        for one in re.findall(r"'([a-z_-]+)'", table.group(1)):
            if one.startswith(f'{prefix}-'):
                named.add(one[len(prefix) + 1:])
            elif '-' not in one and '_' not in one:
                named.add(one)
    return named
