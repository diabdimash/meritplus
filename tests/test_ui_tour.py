"""
The guided tour: what it puts on the page, and that every page has one.

The engine itself is browser code; here is what the server hands it -- the
button, the steps as data, the colour -- and that no step's words can
reach the page as markup.
"""
import importlib
import json
import re

import pytest

from page_tree import drawn
from tour_check import found, missing
from ui import tour
from ui.tour import Step


def _steps_in(body: str, key: str):
    said = re.search(rf'<script type="application/json" id="merit-tour-{key}"'
                     r'[^>]*>(.*?)</script>', body, re.S)
    assert said, 'the steps are on the page as data'
    return json.loads(said.group(1))


def test_the_steps_cannot_close_the_script_they_are_carried_in():
    steps = [Step(title='</script><b>x</b>', body='a < b',
                  points=('<img src=x onerror=alert(1)>',))]
    carried = tour.as_json(steps)
    assert '<' not in carried
    assert json.loads(carried)[0]['title'] == '</script><b>x</b>'


def test_a_page_key_is_its_path_made_safe():
    assert tour._key('/gap') == 'gap'
    assert tour._key('/') == 'home'
    assert tour._key('/a b"/c') == 'a-b-c'


def test_a_colour_that_is_not_a_colour_is_the_apps_own():
    assert tour._colour('#4a4a8a') == '#4a4a8a'
    assert tour._colour('red;}') == '#1f3a5f'
    assert tour._colour('') == '#1f3a5f'


def test_offering_a_tour_draws_its_button_and_hands_over_its_steps(
        monkeypatch):
    from nicegui import ui
    body = []
    monkeypatch.setattr(ui, 'add_head_html', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'add_body_html', lambda h, *a, **k: body.append(h))
    steps = (Step(title='One', body='First.', target='.x'),
             Step(title='Two', body='Second.'))
    made = drawn(lambda: tour.offer(steps, '/gap', '#4a4a8a'))
    assert found(made, '[data-tour-start="gap"]')
    said = _steps_in(''.join(body), 'gap')
    assert [s['title'] for s in said] == ['One', 'Two']
    assert said[0]['target'] == '.x' and said[1]['target'] == ''
    assert 'data-colour="#4a4a8a"' in ''.join(body)
    assert 'meritTour.offer("gap")' in ''.join(body)


def test_the_shell_draws_the_button_only_for_a_page_with_a_tour(monkeypatch):
    from nicegui import ui
    from ui import layout
    monkeypatch.setattr(ui, 'add_head_html', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'add_body_html', lambda *a, **k: None)
    monkeypatch.setattr(layout, '_nav', lambda current: None)
    monkeypatch.setattr(layout, '_profile', lambda: None)
    # A drawer must sit on a page's own root, which a drawing has not got.
    monkeypatch.setattr(ui, 'left_drawer', lambda **k: ui.element('div'))
    with_tour = drawn(lambda: layout.app_shell(
        'Gap', 'words', current='/gap', tour=(Step(title='A', body='B'),)))
    without = drawn(lambda: layout.app_shell('Gap', 'words', current='/gap'))
    assert found(with_tour, '[data-tour-start]')
    assert not found(without, '[data-tour-start]')
    assert 'Gap' in with_tour.text()


def test_the_check_tells_a_drawn_part_from_a_missing_one():
    from nicegui import ui

    def draw():
        ui.element('div').classes('panel').props('data-tour=here')
        ui.html('<button class="ig-act go" data-ig-read>Read</button>')
    made = drawn(draw)
    assert found(made, '[data-tour="here"]')
    assert found(made, '[data-tour=here]')
    assert found(made, '.ig-act.go')
    assert found(made, '[data-ig-read]')
    assert found(made, '.panel > [data-ig-read]')
    assert not found(made, '.ig-row')
    assert not found(made, '[data-tour="elsewhere"]')
    steps = (Step(title='there', body='.', target='.panel'),
             Step(title='later', body='.', target='.ig-row', absent='After.'),
             Step(title='gone', body='.', target='.ig-row'),
             Step(title='hidden', body='.', target='.ig-row',
                  elsewhere='In the other mode.'))
    assert missing(made, steps) == ['gone', 'hidden'], \
        'a part hidden by a mode is still looked for; one drawn later is not'


def test_a_step_that_opens_a_window_needs_its_opener_on_the_page():
    from nicegui import ui

    def draw():
        ui.html('<button data-codes-open>Codes</button>')
    made = drawn(draw)
    steps = (Step(title='opens', body='.', target='.codes-dialog',
                  show='[data-codes-open]', hide='.codes-close'),
             Step(title='no opener', body='.', target='.codes-dialog',
                  show='[data-gone]'))
    assert missing(made, steps) == ['no opener']


def test_where_a_sample_is_drawn_must_be_on_the_page():
    from nicegui import ui

    def draw():
        ui.element('div').classes('ig-col')
    made = drawn(draw)
    steps = (Step(title='here', body='.', target='.ig-row', absent='After.',
                  sample='<div class="ig-row"></div>', sample_at='.ig-col'),
             Step(title='nowhere', body='.', target='.ig-row', absent='After.',
                  sample='<div class="ig-row"></div>', sample_at='.gone'))
    assert missing(made, steps) == ['nowhere']


def test_a_note_for_a_hidden_part_reaches_the_browser():
    said = json.loads(tour.as_json([Step(title='a', body='b', target='.x',
                                         elsewhere='On the Assets side.')]))
    assert said[0]['elsewhere'] == 'On the Assets side.'


# -- every page --------------------------------------------------------------

def _tours():
    from features import registry
    out = [('home', 'features.home.tour')]
    for feature in registry.built():
        package = feature.build.__module__.rsplit('.', 1)[0]
        out.append((feature.title, package + '.tour'))
    return out


@pytest.mark.parametrize('name, module', _tours())
def test_every_page_has_a_tour(name, module):
    steps = importlib.import_module(module).STEPS
    assert len(steps) >= 3, f'{name}: a tour of under three steps'
    for step in steps:
        assert step.title.strip() and step.body.strip(), name
        assert len(step.title) <= 60, f'{name}: {step.title!r} is long'
        if step.target:
            assert re.fullmatch(r'[\w\s.#>\[\]="\'\-:(),*]+', step.target), \
                f'{name}: {step.target!r}'
    assert not steps[0].target, f'{name}: the first step is an opening word'
    for step in steps:
        # A sample is the page's own markup with made-up data, to look at.
        assert not re.search(r'<script|\son\w+\s*=|javascript:',
                             step.sample_html(), re.I), \
            f'{name}: {step.title!r}'
        assert not step.hide or step.show, f'{name}: hide without show'
        assert step.sample_how in ('inside', 'after'), f'{name}: {step.title!r}'
        assert not step.sample_at or step.sample, \
            f'{name}: {step.title!r} has a place for a sample and no sample'
