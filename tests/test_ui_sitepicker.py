"""
The shared site picker: chips for what is chosen, a box, a list.

Born on the NDT File Loader and lifted so a second page could have the same
one. What is checked is the split that makes it work -- only the chips are
the server's, the box and the list are drawn once -- and that its browser
code answers only its own attributes, so it never takes a click meant for
the NDT page's handler.
"""

import re
import shutil
import subprocess

import pytest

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


def test_no_site_chosen_says_so_rather_than_showing_nothing():
    p, _ = picker()
    assert 'No site chosen. Nothing can be found.' in p.chips_html()


def test_the_list_has_every_site_once_with_the_chosen_ticked():
    p, _ = picker(['r-3'], counts={'r-3': 1038})
    html = p._list_html()
    assert html.count('data-sp-opt=') == 3
    assert 'class="ndt-rig-opt on" data-sp-opt="r-3"' in html
    assert '1,038' in html
    assert 'data-name="noble vanguard - offshore"' in html
    assert '1 chosen of 3 sites' in html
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

def test_the_browser_code_answers_only_its_own_attributes():
    """
    The NDT page still carries its own copy of this behaviour under
    `data-ndt-*`. Two handlers on one document that both answered the same
    click would tick a site twice.
    """
    assert 'data-ndt-' not in sitepicker.JS
    assert 'ndt_rig' not in sitepicker.JS
    for name in ('data-sp-opt', 'data-sp-unpick', 'data-sp-shut',
                 'data-sp-filter', 'data-sp-count', 'data-sp-picker',
                 'data-sp-open'):
        assert name in sitepicker.JS, name
    for event in ('sp_pick', 'sp_unpick'):
        assert f"'{event}'" in sitepicker.JS, event


def test_the_stylesheet_is_the_ndt_pickers_names():
    for cls in ('.ndt-rig ', '.ndt-rig-in', '.ndt-rig-list', '.ndt-rig-opt',
                '.ndt-tick', '.ndt-rig-foot', '.ndt-rig-empty'):
        assert cls in sitepicker.CSS, cls
    assert '<style' not in sitepicker.CSS


@pytest.mark.skipif(NODE is None, reason='node is not installed here')
def test_the_browser_code_parses(tmp_path):
    where = tmp_path / 'sp.js'
    where.write_text(re.sub(r'</?script[^>]*>', '', sitepicker.JS),
                     encoding='utf-8')
    done = subprocess.run([NODE, '--check', str(where)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


# -- and the copy on the NDT page behaves the same -----------------------------

def _ndt_script() -> str:
    from features.ndt import report
    import pathlib
    return pathlib.Path(report.__file__).read_text(encoding='utf-8')


def test_both_pickers_shut_their_list_on_a_click_outside_it():
    """
    The NDT page carries its own copy of this picker -- same stylesheet,
    its own markup and handlers -- and the copy had no outside-click close.
    So the same-looking control stayed open until somebody found Done on
    one page and closed by itself on the others. Two pickers that look
    identical and behave differently is worse than either behaviour.
    """
    from ui import sitepicker
    assert 'A click outside the picker shuts its list.' in sitepicker.JS
    assert '!p.contains(t)' in sitepicker.JS

    ndt = _ndt_script()
    assert 'A click outside the picker shuts its list' in ndt
    assert '!box.contains(e.target)' in ndt
    assert 'list.hidden = true' in ndt


def test_the_ndt_close_is_its_own_listener():
    """
    The handler it would otherwise live in is a run of `return`s, so a
    click on anything that handler already knows about would never reach a
    close put at the end of it.
    """
    ndt = _ndt_script()
    at = ndt.index('A click outside the picker shuts its list')
    said = ndt[at:at + 900]
    assert "document.addEventListener('click'" in said
    assert 'list.hidden = true' in said


def test_both_pickers_still_shut_on_the_done_button():
    from ui import sitepicker
    assert 'data-sp-shut' in sitepicker.JS
    assert 'data-ndt-riglist' in _ndt_script()
