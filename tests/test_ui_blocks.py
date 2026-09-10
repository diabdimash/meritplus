"""
The house components live in ui/blocks.py, and two pages wear them.

They were born on the NDT File Loader and were lifted out when a second page
was asked to look like it. Nothing was restyled by the lift: every rule the
NDT stylesheet had, it still has, and the Bolts & Inserts page draws no
class that nobody styles.
"""

import inspect
import pathlib
import re

from features.bolts import look, page
from features.ndt import report
from ui import blocks

SHARED = ('.ndt-panel-head', '.ndt-panel-name', '.ndt-panel-note',
          '.ndt-panel-acts', '.ndt-only', '.ndt-top-btn', '.ndt-top-btn.go',
          '.ndt-run', '.ndt-run-bar', '.ndt-run-stop', '.ndt-dlg',
          '.ndt-dlg-title', '.ndt-dlg-said', '.ndt-dlg-acts', '.ndt-warn',
          '.ndt-busy', '.ndt-spinner', '.ndt-figures', '.ndt-fig',
          '.ndt-look', '.ndt-picks', '.ndt-pick', '.ndt-step', '.ndt-chip')


def test_the_shared_components_are_in_blocks():
    for selector in SHARED:
        assert selector + ' ' in blocks.CSS or selector + ',' in blocks.CSS \
            or selector + ':' in blocks.CSS or selector + '[' in blocks.CSS, \
            selector


def test_blocks_is_bare_css_like_the_theme():
    assert '<style' not in blocks.CSS


def test_the_ndt_stylesheet_still_has_every_shared_rule_once():
    """
    The lift moved rules; it did not copy them. A rule defined twice at the
    top level is a rule whose later copy quietly wins. (A redefinition inside
    a media query is a different thing and is allowed.)
    """
    own = report.CSS.replace(blocks.CSS, '')
    for selector in ('.ndt-top-btn {', '.ndt-panel-head {', '.ndt-dlg-title {',
                     '.ndt-run {', '.ndt-figures {', '.ndt-look {'):
        assert '\n' + selector in blocks.CSS, selector
        assert '\n' + selector not in own, selector


def test_the_ndt_stylesheet_keeps_what_is_its_own():
    for selector in ('.ndt-jrow', '.ndt-file-row', '.ndt-aside-row',
                     '.ndt-weld-row', '.ndt-where-list'):
        assert selector in report.CSS, selector
        assert selector not in blocks.CSS, selector


def test_every_class_the_bolts_page_draws_is_styled_somewhere():
    """
    The page first borrowed class names from the NDT stylesheet without
    loading it, so parts of it were unstyled on the real page and looked
    styled only in the tests. Now it loads blocks for the shared ones and
    carries its own for the rest, and this says so.
    """
    source = inspect.getsource(page)
    worn = set(re.findall(r'class="([^"{]+)"', source))
    names = set()
    for group in worn:
        for name in group.split():
            if name.startswith(('ndt-', 'bi-')):
                names.add(name)
    names |= set(re.findall(r"classes\('((?:ndt|bi)-[a-z-]+)", source))
    assert names
    from ui import sitepicker
    for name in sorted(names):
        styled = (f'.{name}' in blocks.CSS or f'.{name}' in look.CSS
                  or f'.{name}' in sitepicker.CSS)
        assert styled, name
    assert "'<style>' + blocks.CSS + sitepicker.CSS + '</style>'" in source


def test_ui_imports_no_feature():
    source = pathlib.Path(blocks.__file__).read_text('utf-8')
    assert 'import features' not in source
    assert 'from features' not in source
