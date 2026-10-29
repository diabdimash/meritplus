"""
The shared site picker: chips for what is chosen, a box, a list.

Born on the NDT File Loader and lifted so other pages could have the same
one; NDT now draws it too. What is checked is the split that makes it work --
only the chips are the server's, the box and the list are drawn once -- and
that its browser code answers only its own attributes, so it never takes a
click meant for a page's own handlers.
"""

import re
import shutil
import subprocess

import pytest

from page_tree import drawn
from ui import sitepicker

NODE = shutil.which('node')
ROSTER = {'r-1': 'Diamond BlackRhino - Offshore',
          'r-2': 'Diamond BlackRhino - Onshore',
          'r-3': 'Noble Vanguard - Offshore'}


def picker(chosen=(), counts=None):
    told = []
    p = sitepicker.Picker(ROSTER, list(chosen), told.append, counts)
    return p, told


# -- what the server draws -------------------------------------------------

def test_chips_say_what_is_chosen_and_offer_to_remove_each():
    p, _ = picker(['r-2', 'r-1'])
    html = p.chips_html()
    assert html.index('Onshore') < html.index('Offshore'), 'in the order chosen'
    assert html.count('data-sp-unpick=') == 2
    assert 'data-sp-unpick="r-2"' in html


def test_no_rig_chosen_says_so_rather_than_showing_nothing():
    p, _ = picker()
    assert 'No rig chosen. Nothing can be found.' in p.chips_html()


def test_the_words_on_screen_are_rig_however_the_code_says_site():
    """CONTEXT.md: site is Merit's word and the code's; rig is the page's."""
    p, _ = picker()
    shown = p.chips_html() + p._list_html()
    assert 'Add a rig' in shown
    assert 'site' not in shown.lower().replace('data-sp-', '')


def test_the_list_has_every_site_once_with_the_chosen_ticked():
    p, _ = picker(['r-3'], counts={'r-3': 1038})
    html = p._list_html()
    assert html.count('data-sp-opt=') == 3
    assert 'class="ndt-rig-opt on" data-sp-opt="r-3"' in html
    assert '1,038' in html
    assert 'data-name="noble vanguard - offshore"' in html
    assert '1 chosen of 3 rigs' in html
    assert 'data-sp-filter' in html and 'data-sp-shut' in html


def test_at_most_so_many_chips_then_a_count_that_opens_the_list():
    """A bar that holds the picker on one line keeps its size."""
    p = sitepicker.Picker(ROSTER, ['r-1', 'r-2', 'r-3'], lambda _: None,
                          most=2)
    html = p.chips_html()
    assert html.count('data-sp-unpick=') == 2
    assert 'data-sp-unpick="r-3"' not in html
    assert '+1 more' in html and 'data-sp-open' in html
    assert '+' not in sitepicker.Picker(ROSTER, ['r-1'], lambda _: None,
                                        most=2).chips_html()


def test_unlimited_chips_unless_asked():
    p, _ = picker(['r-1', 'r-2', 'r-3'])
    assert p.chips_html().count('data-sp-unpick=') == 3
    assert 'data-sp-open' not in p.chips_html()


def test_compact_opens_from_a_button_with_the_box_inside_the_list():
    p = sitepicker.Picker(ROSTER, [], lambda _: None, add_label='Add rig',
                          compact=True)
    html = p._list_html()
    assert html.index('ndt-rig-add') < html.index('ndt-rig-list')
    assert html.index('ndt-rig-list') < html.index('data-sp-filter'), \
        'the box to type in is inside the list'
    assert 'Add rig' in html and 'data-sp-shut' in html
    plain, _ = picker()
    assert 'ndt-rig-add' not in plain._list_html(), 'other pages unchanged'


def test_a_page_can_say_what_it_lists_and_counts_in_its_own_words():
    """NDT's picker counts joints beside each rig; another could list wells."""
    p = sitepicker.Picker(ROSTER, [], lambda _: None, counts={'r-1': 147},
                          noun='well', unit=' joints')
    html = p._list_html()
    assert '147 joints' in html
    assert 'No well matches that.' in html
    assert '0 chosen of 3 wells' in html
    plain, _ = picker()
    assert 'No rig matches that.' in plain._list_html(), 'others unchanged'
    made = drawn(p.draw)
    assert [box.props['data-sp-noun'] for box in
            made.with_prop('data-sp-picker')] == ['well']
    # The count the browser keeps as ticks move reads its word off that
    # attribute: the contract between this markup and `sitepicker.JS`.
    assert 'dataset.spNoun' in sitepicker.JS, \
        'the count the browser keeps uses the same word'


def test_counts_learned_later_are_put_in_place_not_redrawn(monkeypatch):
    """Drawing the list again would take the caret out of the box."""
    ran = []
    monkeypatch.setattr(sitepicker.ui, 'run_javascript', ran.append)
    p = sitepicker.Picker(ROSTER, [], lambda _: None, unit=' joints')
    p.show_counts({'r-2': 1038, 'r-3': 0})
    assert len(ran) == 1
    assert '"r-2": "1,038 joints"' in ran[0]
    assert 'r-3' not in ran[0], 'nothing known, nothing said'
    assert p.name in ran[0], 'only this picker\'s list'
    assert '1,038 joints' in p._list_html(), 'and a later draw agrees'


def test_a_site_not_on_the_roster_is_not_chosen():
    p, _ = picker(['r-1', 'nowhere'])
    assert p.chosen == ['r-1']


# -- what the browser tells it ---------------------------------------------

def test_a_pick_is_kept_in_order_and_the_page_is_told():
    p, told = picker()
    p.chips = None                                   # nothing to redraw here
    p._picked('r-2', True)
    p._picked('r-1', True)
    assert p.chosen == ['r-2', 'r-1']
    assert told == [['r-2'], ['r-2', 'r-1']]


def test_an_unpick_removes_it_and_a_repeat_says_nothing():
    p, told = picker(['r-1', 'r-2'])
    p.chips = None
    p._picked('r-1', False)
    assert p.chosen == ['r-2'] and told == [['r-2']]
    p._picked('r-1', False)
    assert told == [['r-2']], 'already gone: nothing to tell'
    p._picked('nowhere', True)
    assert told == [['r-2']], 'not on the roster: nothing to tell'


def test_set_from_the_server_does_not_tell_the_page():
    p, told = picker(['r-1'])
    p.chips = None
    p.set([])
    assert p.chosen == [] and told == []


# -- its browser code --------------------------------------------------------

def everything_a_picker_draws(monkeypatch):
    """Every way the picker can be drawn, and what it listens for."""
    listened = {}
    monkeypatch.setattr(sitepicker.ui, 'on', lambda name, handler, *a, **k:
                        listened.setdefault(name, []).append(handler))
    pickers = [sitepicker.Picker(ROSTER, ['r-1', 'r-2', 'r-3'],
                                 lambda _: None, most=2),
               sitepicker.Picker(ROSTER, [], lambda _: None,
                                 add_label='Add rig', compact=True),
               sitepicker.Picker(ROSTER, ['r-1'], lambda _: None,
                                 counts={'r-1': 3})]
    made = drawn(lambda: [one.draw() for one in pickers])
    return made, pickers, listened


def test_the_browser_code_answers_only_its_own_attributes(monkeypatch):
    """
    Every attribute the picker draws is one its browser code listens for,
    and every event that code sends is answered by the picker in Python --
    the contract between the three ends, read off the script only for the
    names it uses.

    And only its own: a page keeps its own handlers for its own `data-ndt-*`
    buttons, and two handlers on one document that both answered the same
    click would tick a site twice.
    """
    made, pickers, listened = everything_a_picker_draws(monkeypatch)
    markup = made.markup() + ''.join(one.chips_html() for one in pickers)
    worn = set(re.findall(r'data-sp-([a-z]+)', markup))
    worn |= {key[len('data-sp-'):] for one in made.all()
             for key in one.props if key.startswith('data-sp-')}
    assert {'opt', 'unpick', 'shut', 'filter', 'count', 'picker', 'open',
            'noun'} <= worn
    heard = set(re.findall(r'\[data-sp-([a-z]+)', sitepicker.JS))
    heard |= {one.lower() for one in
              re.findall(r'dataset\.sp([A-Z][a-z]*)', sitepicker.JS)}
    assert worn <= heard, f'drawn and never listened for: {worn - heard}'

    sent = set(re.findall(r"'(sp_[a-z]+)'", sitepicker.JS))
    assert sent == {'sp_pick', 'sp_unpick'}
    assert set(listened) == sent
    assert all(len(handlers) == len(pickers)
               for handlers in listened.values()), 'every picker answers'

    assert 'data-ndt-' not in sitepicker.JS
    assert 'ndt_rig' not in sitepicker.JS


def test_every_class_the_picker_draws_is_in_its_own_stylesheet(monkeypatch):
    """
    The stylesheet is what makes the markup a picker, and a page loading
    the picker loads only this one for it. Bare, too: pages wrap it in their
    own `<style>` beside the house blocks.

    The plain picker, as every page but Reports draws it. The compact one
    and the "+N more" chip are Reports' own, and dressed by
    features/reports/look.py.
    """
    plain = sitepicker.Picker(ROSTER, ['r-1'], lambda _: None,
                              counts={'r-1': 3})
    empty = sitepicker.Picker(ROSTER, [], lambda _: None)
    monkeypatch.setattr(sitepicker.ui, 'on', lambda *a, **k: None)
    pickers = [plain, empty]
    made = drawn(lambda: [one.draw() for one in pickers])
    markup = made.markup() + ''.join(one.chips_html() for one in pickers)
    worn = set()
    for group in re.findall(r'class="([^"]+)"', markup):
        worn.update(group.split())
    for one in made.all():
        worn.update(one.classes)
    ours = {name for name in worn if name.startswith('ndt-')}
    assert {'ndt-rigs', 'ndt-rig-list', 'ndt-rig-opt', 'ndt-tick'} <= ours
    unstyled = sorted(name for name in ours if not re.search(
        rf'\.{re.escape(name)}(?![\w-])', sitepicker.CSS))
    assert not unstyled, unstyled
    assert '<style' not in sitepicker.CSS


@pytest.mark.skipif(NODE is None, reason='node is not installed here')
def test_the_browser_code_parses(tmp_path):
    where = tmp_path / 'sp.js'
    where.write_text(re.sub(r'</?script[^>]*>', '', sitepicker.JS),
                     encoding='utf-8')
    done = subprocess.run([NODE, '--check', str(where)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


# -- one picker, not two ------------------------------------------------------

def test_no_page_keeps_a_copy_of_the_picker():
    """
    The markup, the stylesheet and the handlers live here and only here. A
    page may still dress the picker for where it sits (`.rp-runbar .ndt-rig`)
    but not define it again.

    The NDT page used to carry its own copy, and the copy had no
    outside-click close: the same-looking control stayed open on one page
    and closed by itself on the others. A rule over the whole of features/,
    like the import rules in test_architecture.py, rather than a reading of
    any one function: it holds however the picker itself is written.
    """
    import pathlib
    root = pathlib.Path(sitepicker.__file__).resolve().parent.parent
    for path in (root / 'features').rglob('*.py'):
        text = path.read_text(encoding='utf-8')
        for copy in ('\n.ndt-rig {', 'data-ndt-rig', 'ndtRigCount'):
            assert copy not in text, f'{path.name} carries {copy!r}'
