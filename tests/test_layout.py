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
    assert 'max(var(--page-width)' in css


def test_the_width_is_a_floor_and_not_a_flat_cap():
    """
    A flat cap is the thing making the margin on a large monitor: 1320px of
    content in 1608px of room is 144px of nothing down each side, and it grows
    with the screen. Above the floor the block takes a share of the room.
    """
    css = pathlib.Path('ui/theme.py').read_text(encoding='utf-8')
    rule = css[css.index('.page-width {'):]
    rule = rule[:rule.index('}')]
    assert 'max(' in rule and '%' in rule, rule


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

def test_the_drawer_is_given_a_value_so_it_never_probes_the_browser():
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
    source = pathlib.Path('ui/layout.py').read_text(encoding='utf-8')
    call = source[source.index('ui.left_drawer('):]
    call = call[:call.index('.classes(')]
    assert 'value=False' in call, 'an unset value costs a round trip on connect'
    assert 'show-if-above' in call, 'and the drawer still shows on a wide page'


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
    css = theme.CSS
    assert 'scrollbar-gutter: stable' in css
    at = css.index('scrollbar-gutter: stable')
    said = css[max(0, at - 400):at]
    assert 'html {' in said, 'on the element that actually scrolls'
    assert '@supports not (scrollbar-gutter: stable)' in css, \
        'and a way out for a browser without it'
    assert 'html { overflow-y: scroll; }' in css


def test_the_page_block_is_still_centred_and_still_grows():
    """The gutter is reserved; nothing about the block's own sizing moved."""
    from ui import theme
    assert 'max-width: max(var(--page-width), 84%);' in theme.CSS
    assert 'margin-left: auto;' in theme.CSS


# -- one step number, drawn one way --------------------------------------------

def test_the_step_circle_is_in_the_theme_every_page_gets():
    """
    It was in ui/blocks.py, which COS, Databook and Disposition do not
    load -- and all three number their sections. A page drawing a step
    number with no rule for it draws a bare digit.
    """
    from ui import blocks, theme
    assert theme.CSS.count('.ndt-step {') == 1
    assert blocks.CSS.count('.ndt-step {') == 0, 'and only in one place'
    assert '.ndt-step.todo' in theme.CSS


def test_a_band_heading_draws_its_number_rather_than_spelling_it():
    """
    `section('1  Which rig')` put the digit in the words, where the NDT
    rail and Gap Analysis put it in a circle. Two renderings of one idea is
    what made these pages read as a different generation of the app.
    """
    import inspect
    from ui import controls
    body = inspect.getsource(controls.section)
    assert 'def section(label: str, step=None, done: bool = False):' in body
    assert 'section-label' in body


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
    different generation of the app.
    """
    from ui import blocks, theme

    def rule(css: str, selector: str) -> str:
        at = css.index(selector)
        return css[at:css.index('}', at)]

    heading = rule(theme.CSS, '.section-label {')
    newer = rule(blocks.CSS, '.ndt-panel-name {')
    for said in ('font-size: .8rem', 'font-weight: 600',
                 'letter-spacing: .03em', 'text-transform: uppercase'):
        assert said in heading, said
        assert said in newer, said
    assert 'var(--text-muted)' in heading


def test_no_page_puts_a_step_number_in_the_words_any_more():
    import re
    for path in sorted(pathlib.Path('features').rglob('*.py')):
        if '__pycache__' in path.parts:
            continue
        text = path.read_text(encoding='utf-8')
        found = re.findall(r"_?section\('\s*\d", text)
        assert not found, f'{path}: {found}'


def test_every_numbered_section_passes_its_number_separately():
    import re
    calls = []
    for path in sorted(pathlib.Path('features').rglob('*.py')):
        if '__pycache__' in path.parts:
            continue
        text = path.read_text(encoding='utf-8')
        calls += re.findall(r"_?section\(\s*'[^']+',\s*(\d)", text, re.S)
    assert len(calls) == 10, f'ten numbered bands across three pages: {calls}'
    assert set(calls) == {'1', '2', '3'}


def test_the_heading_lays_its_number_out_beside_its_words():
    from ui import theme
    at = theme.CSS.index('.section-label {')
    said = theme.CSS[at:theme.CSS.index('}', at)]
    assert 'display: flex' in said
    assert 'align-items: center' in said
    assert 'gap:' in said
