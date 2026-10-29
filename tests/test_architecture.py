"""
The rules that keep the app in layers, checked rather than remembered.

They are written down in README.md ("The layers") and were held to by
hand. Held by hand,
the first import that breaks one is the one nobody notices: it works, the
tests pass, and the next person has a reason to add a second. So they are
checked here, once, and a breach names the file and the line.

    domain/   knows about the business and nothing else
    core/     talks to Merit, holds sessions, logs
    ui/       draws things any page might draw
    features/ one tool each, and no tool knows another exists

The one place allowed to know every feature is features/registry.py, which
is what main.py routes from and what the home page draws its cards from.
"""

import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def modules(where: str):
    """Every module under a directory, with its source."""
    out = []
    for path in sorted((ROOT / where).rglob('*.py')):
        if '__pycache__' in path.parts:
            continue
        out.append((path, path.read_text(encoding='utf-8')))
    return out


def imports(source: str):
    """Every module this one imports, by dotted name."""
    out = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module)
    return out


def named(path: pathlib.Path) -> str:
    return str(path.relative_to(ROOT)).replace('\\', '/')


# -- the layers ---------------------------------------------------------------

def test_domain_knows_nothing_of_the_app_around_it():
    for path, source in modules('domain'):
        for one in imports(source):
            assert not one.startswith(('core', 'ui', 'features')), \
                f'{named(path)} imports {one}'


def test_core_talks_to_merit_and_draws_nothing():
    """
    `nicegui.app` is allowed and `nicegui.ui` is not. The first is where a
    browser's session and its storage live, which core owns; the second is
    the drawing API, which core has no business with.
    """
    for path, source in modules('core'):
        for one in imports(source):
            assert one != 'ui' and not one.startswith(('ui.', 'features')), \
                f'{named(path)} imports {one}'
        assert 'from nicegui import ui' not in source, f'{named(path)} draws'


def test_ui_draws_and_knows_no_feature_but_the_list_of_them():
    """
    What two pages share belongs in ui/, and ui/ must not know which pages
    those are. The exception is the registry itself: the sidebar draws its
    entries from the same list main.py routes from and the home page draws
    its cards from, which is what stops a tool appearing in one and not the
    others.
    """
    for path, source in modules('ui'):
        for one in imports(source):
            if not one.startswith('features'):
                continue
            assert one in ('features', 'features.registry'), \
                f'{named(path)} imports {one}'


def test_no_feature_knows_another_exists():
    """
    The one exception is features/registry.py, which is the list main.py
    routes from and the home page draws from. Everything else two tools
    need belongs in core/ or ui/.
    """
    for path, source in modules('features'):
        if path.name == 'registry.py':
            continue
        mine = path.relative_to(ROOT / 'features').parts[0]
        for one in imports(source):
            if not one.startswith('features.'):
                continue
            theirs = one.split('.')[1]
            assert theirs == mine or theirs == 'registry', \
                f'{named(path)} imports {one}'


def test_the_home_page_is_absent_from_the_registry_it_reads():
    """It draws its cards from that list, so listing it would be circular."""
    source = (ROOT / 'features' / 'registry.py').read_text(encoding='utf-8')
    assert 'features.home' not in source


# -- what a page may not do ----------------------------------------------------

def test_the_bolts_page_runs_no_javascript_from_the_server():
    """
    A background task has no page to run a script in: "the slot stack for
    this task is empty" is what that costs, mid-run, with the rest of the
    handler skipped. This page met it once, updating two panel notes that
    way, and now changes elements it holds instead.

    Scoped to this feature on purpose. The older pages call
    `run_javascript` in several places and whether each is reached from a
    task has not been established here; naming them as safe would be a
    claim this test cannot make.
    """
    for where in ('features/bolts', 'features/gap'):
        for path, source in modules(where):
            assert 'run_javascript' not in source, named(path)


def test_the_ndt_row_patch_survives_having_no_page_to_run_in():
    """
    The NDT page runs scripts in four places. Three are reached from a
    click or a browser event, which have a page under them. One is not:
    `_patch_row` is called from the task that writes a joint's record, and
    a task has no slot to run a script in.

    So that one catches, and says so in the log. Swallowed silently, a
    patch that never landed looked exactly like a joint that was never
    filed; raised, it would take the rest of the handler with it.
    """
    import inspect
    from features.ndt import page
    body = inspect.getsource(page._patch_row)
    assert 'ui.run_javascript(' in body
    assert 'except Exception' in body
    assert 'logger.warning' in body


# -- what the browser half must be ---------------------------------------------

def test_every_browser_script_is_one_script_tag_and_guards_itself():
    """
    Every one of these is added to the body, and a page that is rebuilt
    adds it again. Each guards on a flag of its own so a second copy binds
    no second handler.
    """
    from features.bolts import assets, page as bolts_page
    from features.gap import page as gap_page
    from ui import sitepicker
    for name, source in (('bolts', bolts_page.WIRING),
                         ('assets', assets.WIRING),
                         ('gap', gap_page.WIRING),
                         ('sitepicker', sitepicker.JS)):
        assert source.count('<script') == 1, name
        assert source.count('</script>') == 1, name
        assert re.search(r'if \(window\.\w+\) \{ return; \}', source), name


# -- what two features share lives under them, not in one of them --------------

def test_the_inspection_comparison_is_domain_rather_than_one_feature_s():
    """
    Two tools compare two inspections now: the Gap Analysis page does it for
    every joint on a site, and the inspection form does it for the one on
    screen. Features must not import each other, and a comparison of two
    inspections is not a fact about either page -- it is a fact about the
    risers, so it lives with them.
    """
    assert (ROOT / 'domain' / 'comparison.py').exists()
    assert not (ROOT / 'features' / 'gap' / 'compare.py').exists()
    for path, source in modules('features'):
        assert 'features.gap.compare' not in source, named(path)


def test_the_inspection_form_belongs_to_no_feature():
    """
    Two tools open it: the analytics record window, and Gap Analysis on a
    joint whose condition moved. A feature cannot import another feature, so
    the form and the stylesheet that dresses it live in ui/ and neither tool
    owns them.
    """
    source = (ROOT / 'ui' / 'inspection_form.py').read_text(encoding='utf-8')
    for one in imports(source):
        assert not one.startswith('features'), \
            f'ui/inspection_form.py imports {one}'
    for name in ('inspection_page', 'part_anchor', 'grade_chip', 'CSS'):
        assert f'def {name}' in source or f'{name} = ' in source, name


def test_the_record_window_frame_belongs_to_no_feature_either():
    """
    Two tools open an inspection, and for one commit only one of them had
    the frame -- so the other grew a smaller window of its own. Two windows
    for one record is two answers to what an inspection looks like.
    """
    source = (ROOT / 'ui' / 'record_window.py').read_text(encoding='utf-8')
    for one in imports(source):
        assert not one.startswith('features'), \
            f'ui/record_window.py imports {one}'
    for path, text in modules('features'):
        if 'ui.record_window' not in text and 'record_window.show' not in text:
            continue
        built = [one for one in text.splitlines()
                 if 'ui.dialog()' in one and not one.lstrip().startswith('#')]
        assert built == [], (
            f'{named(path)} builds its own window as well as using the '
            f'shared one: {built}')


# -- a value written once --------------------------------------------------------

def test_a_tool_s_accent_is_written_once():
    """
    Written on the page and again on its card, the two drifted: COS painted
    #3f7a5f and its card showed #2f7d5f. The registry reads a page's ACCENT
    rather than repeating it.
    """
    from features import registry
    from features.analytics import page as analytics
    from features.cos import page as cos
    from features.databook import page as databook
    from features.disposition import page as disposition
    by_slug = {f.slug: f.colour for f in registry.FEATURES}
    for slug, page in (('cos', cos), ('analytics', analytics),
                       ('databook', databook), ('disposition', disposition)):
        assert by_slug[slug] == page.ACCENT, slug
    source = (ROOT / 'features' / 'registry.py').read_text(encoding='utf-8')
    for page in (cos, analytics, databook, disposition):
        assert f"colour='{page.ACCENT}'" not in source


def test_the_two_condition_scales_are_named_apart_in_one_place():
    from features.disposition import statistics
    from ui import palette
    assert statistics.CONDITION_COLOURS == palette.DISPOSITION_CONDITION
    assert palette.DISPOSITION_CONDITION != palette.CONDITION
    assert palette.DISPOSITION_CONDITION[5] == palette.CONDITION[5]
