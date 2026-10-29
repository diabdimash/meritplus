"""
The app shell: what every page shares, asserted rather than assumed.

What went wrong here was not that a width was wrong -- each of the four was
defensible on its own page -- but that there were four of them and nothing
said so. So two kinds of test live here. The shell itself is drawn and
looked at: its heading sits in the page's own block, its drawer asks the
browser nothing. And a handful of checks run across every page or every
stylesheet at once, because "this belongs in exactly one place" is a
property of the whole codebase that no single rendered page can show.
"""
# -- one width, in one place ----------------------------------------------
#
# There were four: 1080 on disposition, 1180 on databook, 1320 on analytics,
# 1360 on COS, none written down as a reason. None was shared with the heading
# above it either, so app_shell laid the title out against the full content
# area while the page centred its body inside it, and on a wide screen the
# title floated left of the card it named -- 204px of it on disposition.

import ast
import pathlib
import re

import pytest
from nicegui.client import Client
from nicegui.page import page as a_page

from page_tree import drawn

FEATURE_PAGES = sorted(pathlib.Path('features').glob('*/page.py'))


def rule(css: str, selector: str) -> dict:
    """One rule's declarations, by property, comments stripped."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    found = re.search(re.escape(selector) + r'\s*\{([^}]*)\}', css)
    assert found, f'no rule for {selector}'
    return {name.strip(): value.strip() for name, value in
            re.findall(r'([\w-]+)\s*:\s*([^;]+)', found.group(1))}


@pytest.fixture
def shell(monkeypatch):
    """
    The shell drawn into a client of its own, as a page would draw it.

    At the top level rather than inside a test container: the drawer is a
    layout element and NiceGUI will only put one directly on the page. The
    profile at the foot of the sidebar reads the signed-in session, which a
    test has none of, so it is left out.
    """
    from ui import layout
    monkeypatch.setattr(layout, '_profile', lambda: None)
    client = Client(a_page(''), request=None)
    client.run_javascript = lambda code, timeout=1.0: None
    with client:
        layout.app_shell('Disposition', 'What came off the rig',
                         current='/disposition')
    return list(client.elements.values())


# The checks across every page read the pages' source, on purpose: the
# property wanted is that a page does not have its own width at all, and a
# page that is never rendered in a test can still carry one.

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


def test_the_heading_is_laid_out_in_the_same_block(shell):
    """Which is what stops it drifting from the body it names."""
    titles = [one for one in shell
              if '<h1 class="page-title">Disposition</h1>'
              in (getattr(one, 'content', '') or '')]
    assert len(titles) == 1, 'the page title is not an h1'
    blocks = [one for one in shell if 'page-width' in one.classes]
    assert len(blocks) == 1
    assert titles[0] in blocks[0].descendants(), 'the title is outside it'
    assert 'What came off the rig' in [getattr(one, 'text', '') for one in
                                       blocks[0].descendants()]


def test_the_width_is_defined_once():
    """
    One variable, set once, and the block every page uses reads it. Two
    definitions is two widths again, whichever one happens to win.
    """
    from ui import theme
    css = re.sub(r'/\*.*?\*/', '', theme.CSS, flags=re.S)
    assert css.count('--page-width:') == 1
    assert 'var(--page-width)' in rule(theme.CSS, '.page-width')['max-width']


def test_the_width_is_a_floor_and_not_a_flat_cap():
    """
    A flat cap is the thing making the margin on a large monitor: 1320px of
    content in 1608px of room is 144px of nothing down each side, and it grows
    with the screen. Above the floor the block takes a share of the room --
    and it is still centred while it does.
    """
    from ui import theme
    said = rule(theme.CSS, '.page-width')
    assert re.fullmatch(r'max\(var\(--page-width\),\s*\d+%\)',
                        said['max-width']), said['max-width']
    assert said['margin-left'] == said['margin-right'] == 'auto'


def test_no_stylesheet_caps_a_card_at_a_page_width():
    """
    The page owns the width; a card fills what it is given.

    .ws-card held max-width: 1320px and centred itself, so when --page-width
    became a floor and the column grew past it the card went on drawing at
    1320 inside it -- and a measurement of the column said the change had
    worked while the screenshot showed it had not.
    """
    sheets = [pathlib.Path('ui/theme.py'),
              *pathlib.Path('features').rglob('style.py')]
    guilty = []
    for sheet in sheets:
        css = re.sub(r'/\*.*?\*/', '', sheet.read_text(encoding='utf-8'), flags=re.S)
        # Not preceded by "(": that is @media (max-width: ...), which is a
        # breakpoint rather than a cap, and is exactly how a page should
        # respond to a narrow screen.
        for hit in re.finditer(r'(?<!\()max-width:\s*(\d{4})px', css):
            if int(hit.group(1)) < 2200:          # .nicegui-content's own guard
                guilty.append(f'{sheet}: {hit.group(0)}')
    assert not guilty, f"page-sized caps outside .page-width: {guilty}"


# -- the sidebar asks the browser nothing ----------------------------------

def test_the_drawer_is_given_a_value_so_it_never_probes_the_browser(shell):
    """
    A drawer built with no `value` has an unknown open state, so NiceGUI
    asks the browser for it as soon as the websocket connects, allowing one
    second flat. A reply that comes late raises TimeoutError in a task
    nobody awaits, and the whole traceback lands in the log -- in
    production, where the probe fires again on every reconnect and a
    reconnect is when the browser is busiest.

    Nothing in the shell toggles the drawer, so the answer was never used.
    `show-if-above` is what decides whether it shows, and it stays.
    """
    drawers = [one for one in shell if one.tag == 'q-drawer']
    assert len(drawers) == 1
    drawer = drawers[0]
    assert drawer.value is False, 'an unset value costs a round trip on connect'
    assert drawer.props.get('show-if-above') is True, \
        'and the drawer still shows on a wide page'


# -- the page does not move when a scrollbar arrives ---------------------------

def test_room_is_kept_for_the_scrollbar_whether_or_not_there_is_one():
    """
    The page block is `max-width: max(1320px, 84%)` centred with auto
    margins, so between about 1320 and 1570 of window width it is a fixed
    1320 in whatever room there is. Taking the scrollbar's fifteen pixels
    out of that room moves it seven and a half to the left -- measured at
    1400 wide, where the left edge went from 52 to 44.5.

    That is what made the Bolts & Inserts site picker shift the page
    sideways: opening its list makes a short page tall enough to scroll.
    Any page that grows past the window did the same; the picker is just
    the one that grows a page that was short.
    """
    from ui import theme
    assert rule(theme.CSS, 'html')['scrollbar-gutter'] == 'stable', \
        'on the element that actually scrolls'
    fallback = re.search(
        r'@supports not \(scrollbar-gutter: stable\)\s*\{(.*?)\}\s*\}',
        theme.CSS, re.S)
    assert fallback, 'and a way out for a browser without it'
    assert rule(fallback.group(1) + '}', 'html')['overflow-y'] == 'scroll'


# -- one step number, drawn one way --------------------------------------------

def test_the_step_circle_is_in_the_theme_every_page_gets():
    """
    It was in ui/blocks.py, which COS, Databook and Disposition do not
    load -- and all three number their sections. A page drawing a step
    number with no rule for it draws a bare digit.

    Checked from what `step_html` draws: each class it puts on the circle
    has its rule in the theme, and only there.
    """
    from ui import blocks, controls, theme
    for done in (True, False):
        circle = controls.step_html(1, done)
        classes = re.search(r'class="([^"]+)"', circle).group(1).split()
        selector = '.' + '.'.join(classes)
        rule(theme.CSS, selector + ' ')
    plain = re.sub(r'/\*.*?\*/', '', theme.CSS, flags=re.S)
    assert len(re.findall(r'\.ndt-step\s*\{', plain)) == 1
    assert not re.search(r'\.ndt-step\s*\{', blocks.CSS), 'and only in one place'


def section_drawn(*args, **kw):
    from ui import controls
    held = {}
    made = drawn(lambda: held.setdefault('spot', controls.section(*args, **kw)))
    return made, held['spot']


def test_a_band_heading_draws_its_number_rather_than_spelling_it():
    """
    `section('1  Which rig')` put the digit in the words, where the NDT
    rail and Gap Analysis put it in a circle. Two renderings of one idea is
    what made these pages read as a different generation of the app.
    """
    from ui import controls
    made, spot = section_drawn('Which rig', 1)
    band = made.one('section-label')
    words = [one.text for one in band.descendants()
             if type(one).__name__ == 'Label']
    assert words == ['Which rig'], 'the number is in the words'
    assert spot.content == controls.step_html(1, False), \
        'drawn as the circle, grey until answered'
    assert list(band.descendants())[0] is spot, 'and before the words'

    unnumbered, nothing = section_drawn('Notes')
    assert nothing is None
    assert not [one for one in unnumbered.all()
                if 'ndt-step' in (getattr(one, 'content', '') or '')]


def test_a_band_answered_is_drawn_filled():
    from ui import controls
    _made, spot = section_drawn('Which rig', 2, True)
    assert spot.content == controls.step_html(2, True)


def test_a_step_number_is_grey_until_its_band_has_been_answered():
    """
    The filled circle means the band has been answered. Drawn filled
    regardless -- which is how the numbering first went on to these three
    pages -- every band said "done" from the moment the page opened.
    """
    from ui import controls
    assert 'todo' in controls.step_html(1, False)
    assert 'todo' not in controls.step_html(1, True)
    assert '>1</span>' in controls.step_html(1, True)


def test_a_section_heading_reads_as_the_newer_pages_panel_names_do():
    """
    Beside the same circle, a size smaller and a weight heavier read as a
    different generation of the app. Compared rule against rule, so either
    can change as long as both do.
    """
    from ui import blocks, theme
    heading = rule(theme.CSS, '.section-label')
    newer = rule(blocks.CSS, '.ndt-panel-name')
    for prop in ('font-size', 'font-weight', 'letter-spacing',
                 'text-transform', 'color'):
        assert heading.get(prop) == newer.get(prop), prop


# -- how the pages call it -----------------------------------------------------
#
# Read from the syntax tree rather than matched as text, the way
# test_architecture.py reads imports: what is wanted is a property of every
# call in the codebase, and a page nobody renders in a test still has them.

def section_calls():
    """Every call to `section` or `_section` under features/, with its file."""
    found = []
    for path in sorted(pathlib.Path('features').rglob('*.py')):
        if '__pycache__' in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, 'id', getattr(node.func, 'attr', ''))
            if name in ('section', '_section'):
                found.append((path, node))
    return found


def step_of(call):
    if len(call.args) > 1:
        return call.args[1]
    return next((kw.value for kw in call.keywords if kw.arg == 'step'), None)


def test_no_page_puts_a_step_number_in_the_words_any_more():
    spelled = []
    for path, call in section_calls():
        label = call.args[0] if call.args else None
        if (isinstance(label, ast.Constant) and isinstance(label.value, str)
                and re.match(r'\s*\d', label.value)):
            spelled.append(f'{path}:{call.lineno} {label.value!r}')
    assert not spelled, spelled


def test_every_numbered_page_counts_its_bands_from_one_without_a_gap():
    """
    The number is handed over separately, and on each page the bands run
    1, 2, 3 -- a page that skips one has a band it forgot to number.
    """
    by_page = {}
    for path, call in section_calls():
        step = step_of(call)
        if isinstance(step, ast.Constant) and isinstance(step.value, int):
            by_page.setdefault(path, []).append(step.value)
    assert len(by_page) >= 3, f'three pages number their bands: {by_page}'
    for path, steps in by_page.items():
        assert sorted(set(steps)) == list(range(1, max(steps) + 1)), (
            f'{path}: {sorted(steps)}')
