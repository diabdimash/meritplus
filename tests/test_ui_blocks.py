"""
The house components live in ui/blocks.py, and two pages wear them.

They were born on the NDT File Loader and were lifted out when a second page
was asked to look like it. Nothing was restyled by the lift: every rule the
NDT stylesheet had, it still has, and the Bolts & Inserts page draws no
class that nobody styles.

What is checked of the stylesheets is what the pages depend on -- that a
class drawn is a class styled, that a sheet can be wrapped by its caller,
that a rule is not defined twice -- and not what the rules say.
"""

import json
import pathlib
import re

from bolts_drawn import draw_page
from features.bolts import assets, finder, page
from features.ndt import report
from ui import blocks

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def test_blocks_is_bare_css_like_the_theme():
    """
    A contract with every page that loads it: they wrap it in their own
    `<style>` beside the picker's, and a tag inside it would nest one.
    """
    assert '<style' not in blocks.CSS and '</style' not in blocks.CSS


def _top_level_rules(css: str):
    """The selectors of every rule outside an @-block, as written."""
    out, depth = [], 0
    for line in css.splitlines():
        if depth == 0 and line.rstrip().endswith('{') \
                and not line.lstrip().startswith('@'):
            out.append(line.strip()[:-1].strip())
        depth += line.count('{') - line.count('}')
    return out


def test_no_shared_rule_is_defined_again_by_the_ndt_stylesheet():
    """
    The lift moved rules; it did not copy them. A rule defined twice at the
    top level is a rule whose later copy quietly wins, and the page that
    loads both looks different from the one that loads only blocks. (A
    redefinition inside a media query is a different thing and is allowed.)
    """
    shared = set(_top_level_rules(blocks.CSS))
    assert shared, 'blocks has rules of its own'
    own = report.CSS.replace(blocks.CSS, '')
    again = shared & set(_top_level_rules(own))
    assert not again, f'defined in both: {sorted(again)}'


def _classes_in(markup: str):
    out = set()
    for group in re.findall(r'class="([^"]+)"', markup):
        out.update(group.split())
    return out


def test_every_class_the_bolts_page_draws_is_styled_somewhere(monkeypatch):
    """
    The page first borrowed class names from the NDT stylesheet without
    loading it, so parts of it were unstyled on the real page and looked
    styled only in the tests. Checked now against what the page draws --
    elements and markup, in the states it can be in -- and the styles it
    actually puts in its own head.
    """
    drawn_page = draw_page(monkeypatch)
    made, state = drawn_page.made, drawn_page.state
    state.update(rows=finder.read_all(fixture('search_bolts_inspections.json')
                                      ['inspections']),
                 found=True, whole=True, sites=['s'])
    page._draw_right(state)
    page._draw_facets(state)
    page._draw_find(state)
    page._draw_over(state)
    a = state['assets']
    a.update(read=True, whole=True,
             rows=fixture('search_bolts_inserts.json')['boltsAndInserts'])
    assets._draw_right(state)
    assets._draw_sheet_box(state)

    worn = set()
    for element in made.all():
        worn.update(element.classes)
    worn |= _classes_in(made.markup())
    names = {one for one in worn if one.startswith(('ndt-', 'bi-', 'ba-'))}
    assert {'ndt-panel-head', 'bi-col', 'bi-row'} <= names, \
        'the page was drawn in the states asked for'

    styled = drawn_page.head
    assert blocks.CSS in styled, 'the shared rules are loaded'
    unstyled = sorted(name for name in names
                      if not re.search(rf'\.{re.escape(name)}(?![\w-])',
                                       styled))
    assert not unstyled, f'drawn and styled nowhere on the page: {unstyled}'
