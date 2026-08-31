"""
The app shell: what every page shares, asserted rather than assumed.

These read the source rather than a rendered page, on purpose. What went wrong
here was not that a width was wrong -- each of the four was defensible on its
own page -- but that there were four of them and nothing said so. A test that
renders would have to know which number to expect; one that reads can say the
number belongs in exactly one place, which is the property actually wanted.
"""
# -- one width, in one place ----------------------------------------------
#
# There were four: 1080 on disposition, 1180 on databook, 1320 on analytics,
# 1360 on COS, none written down as a reason. None was shared with the heading
# above it either, so app_shell laid the title out against the full content
# area while the page centred its body inside it, and on a wide screen the
# title floated left of the card it named -- 204px of it on disposition.

import pathlib
import re

FEATURE_PAGES = sorted(pathlib.Path('features').glob('*/page.py'))


def test_there_are_feature_pages_to_check():
    """Guard the guard: a glob that matches nothing passes everything."""
    assert len(FEATURE_PAGES) >= 4


def test_no_page_caps_its_body_with_a_number_of_its_own():
    """
    The width belongs to .page-width, so a page names the class instead.

    A page that needs a different one overrides --page-width on itself rather
    than styling a second container, which keeps the heading with the body.
    """
    guilty = [str(p) for p in FEATURE_PAGES
              if re.search(r"max-width:\s*\{?\w*\}?\s*px", p.read_text(encoding='utf-8'))]
    assert not guilty, f"these cap their body themselves: {guilty}"


def test_every_page_body_asks_for_the_shared_width():
    missing = [str(p) for p in FEATURE_PAGES
               if 'page-width' not in p.read_text(encoding='utf-8')]
    assert not missing, f"these do not use .page-width: {missing}"


def test_the_heading_is_laid_out_in_the_same_block():
    """Which is what stops it drifting from the body it names."""
    shell = pathlib.Path('ui/layout.py').read_text(encoding='utf-8')
    assert "'gap-0 mb-6 w-full page-width'" in shell


def test_the_width_is_defined_once():
    css = pathlib.Path('ui/theme.py').read_text(encoding='utf-8')
    assert '--page-width:' in css
    assert css.count('--page-width:') == 1
    assert 'max-width: var(--page-width)' in css
