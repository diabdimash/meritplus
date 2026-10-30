"""
Step three: how the filenames are read.

How joints are labelled, which folders to leave out, and what each level of
the drop is. Every setting has a working default, so the step starts done.
"""

from nicegui import ui

from features.ndt import answer, layout, markup, pieces, report
from features.ndt.pagestate import Page
from ui.controls import hint, row


#: The words and markup of the section, kept here so the guided tour's
#: example of it says what the section says.
LABELLED = '<div class="ndt-sub">How joints are labelled</div>'
FOUND = '<p class="ndt-found">Found in these files:</p>'
SHAPE_HINT = ('# is a run of digits, * is any run of letters or digits, and '
              'everything else is literal. Leave it empty to work each name '
              'out on its own, which is what happens now.')
IGNORE_HINT = ('Ignoring a folder leaves out everything under it. This happens '
               'before the levels below are worked out, so a folder that is '
               'not part of this campaign cannot change what they look like.')
LEVELS_HINT = ('Only "the joint" and "the scan type" change how a file is '
               'read, and only when the filename cannot say. Everything else '
               'here is a label. The filename always wins over a folder.')


def pattern_html(shape: str) -> str:
    return (f'<input class="ndt-pattern" type="text" placeholder="AMS-###" '
            f'aria-label="Label pattern" data-ndt-shape '
            f'value="{markup.escape(shape or "")}">')


def shapes_html(names, found, chosen: str) -> str:
    """The label shapes found in the drop, each with how many files carry it."""
    return '<div class="ndt-shapes">' + ''.join(
        f'<button type="button" class="ndt-shape'
        f'{" on" if shape == chosen else ""}" '
        f'data-ndt-useshape="{markup.escape(shape)}">{markup.escape(shape)}'
        f'<span>{layout.matching(names, shape)}</span></button>'
        for shape, _times in found) + '</div>'


def sub_row(name: str, note: str) -> str:
    return (f'<div class="ndt-sub-row"><span class="ndt-sub">'
            f'{markup.escape(name)}</span><span class="ndt-sub-note">'
            f'{markup.escape(note)}</span></div>')


def setup_note(state: Page) -> str:
    """
    What the setup section says while it is shut.

    A section that has to be opened to find out whether it is worth opening is
    a section everybody opens, so the three things it decides are written on
    the outside of it.
    """
    plan = state.work.plan
    said = []
    said.append(f'labels like {plan.joint_shape}' if plan.joint_shape
                else 'labels worked out per file')
    if plan.skip:
        said.append(f'{len(plan.skip)} folder'
                    f'{"" if len(plan.skip) == 1 else "s"} ignored')
    named = [d for d, r in plan.roles.items() if r in layout.READ_FROM]
    if named:
        said.append(f'{len(named)} level{"" if len(named) == 1 else "s"} named')
    return ' · '.join(said)


def draw_setup(state: Page):
    """
    What was dropped, which folders to leave out, and what the levels mean.

    In that order, and the order is the whole design. Folders are excluded
    first and the structure is described second, over what is left, because a
    REGATED FILES folder that is still in the drop changes what the levels
    below it look like -- and the level that looks like the joints is the
    thing being worked out.

    Shown rather than asked, throughout. Describing a folder convention in the
    abstract is hard; recognising "AMS-001, AMS-002 and 22 more" is easy.
    """
    shape, found = state.shape, state.survey
    if shape is None or not shape.files or state.tree is None:
        return
    # Filled in as soon as there is a drop to read, rather than waiting for
    # somebody to set a pattern. Every setting in here has a working default,
    # so a step nobody needs to touch must not sit greyed out saying the work
    # is unfinished.
    with pieces.fold(state, 'setup', 'How to read them', setup_note(state),
                     step='3', done=True):
        ui.html(LABELLED)
        _shape(state)
        with ui.element('div').classes('ndt-block'):
            _ignore(state, shape)
        with ui.element('div').classes('ndt-block'):
            _structure(state, found)


def _shape(state: Page):
    """
    How the joints are labelled, which is the one setting that fixes a whole
    campaign at once.

    Everything else on this page is a rule about where to look. This is the
    answer to what to look for, and given it the rest stops mattering: the
    path is searched for the label and nothing else about the name is
    consulted, so a campaign that puts a date in front of some files, the
    joint on a folder for others and a scan number in the middle of the rest
    is read the same way throughout.

    The shapes are counted out of the drop and offered with their evidence,
    because a person who knows the campaign can recognise the right one much
    faster than they can describe it.
    """
    plan = state.work.plan
    names = state.work.filenames

    # A plain field, changed on Enter or on leaving it, rather than a Quasar
    # input reporting every keystroke. Every change re-reads the whole drop,
    # and re-reading three thousand six hundred names per character typed is
    # work nobody asked for on the way to a pattern that is not finished yet.
    ui.html(pattern_html(plan.joint_shape))

    found = layout.shapes(names)
    if found:
        ui.html(FOUND)
        ui.html(shapes_html(names, found, plan.joint_shape))

    hint(SHAPE_HINT)

    if plan.joint_shape:
        hits = layout.matching(names, plan.joint_shape)
        missed = len(names) - hits
        (hint(f'{hits} of {len(names)} files carry a label like that.')
         if not missed else
         ui.label(f'{hits} of {len(names)} files carry a label like that. '
                  f'The other {missed} are set aside, where they can be read.')
         .classes('text-xs').style('color: #9c6329;'))


def use_shape(state: Page, shape: str):
    state.work.plan.joint_shape = str(shape or '')
    answer.rematch(state)


def _ignore(state: Page, shape):
    """
    The drop as a folder tree, with a button on each folder.

    Per folder and not per name, which is what was wanted and what is right:
    two folders called 01022026 under two different projects are two folders,
    and leaving one out must not leave out the other. Ignoring a folder takes
    everything under it, and the number beside each says what that costs.
    """
    skipped = state.work.plan.skip
    left = (f'{len(skipped)} folder{"" if len(skipped) == 1 else "s"} ignored'
            if skipped else 'all folders read')
    ui.html(sub_row('Folders to ignore', left))
    report.tree_html(state.tree, state.work.plan)
    hint(IGNORE_HINT)
    if skipped:
        ui.html('<button type="button" class="ndt-shape" data-ndt-useall>'
                'Use them all again</button>')


def skip_folder(state: Page, path):
    """Toggle one folder, by the path the tree sent."""
    spot = str(path or '')
    if not spot:
        return
    skip = state.work.plan.skip
    if spot in skip:
        skip.discard(spot)
    else:
        skip.add(spot)
    answer.rematch(state)


def use_all(state: Page):
    state.work.plan.skip.clear()
    answer.rematch(state)


def _structure(state: Page, found):
    """
    What each level is, over what is left after the ignoring.

    Only two of the answers change how a file is read: the level that names
    the joint and the level that names the scan type. The others are labels,
    and the panel says so -- a control that looks like it works and does not
    is worse than no control at all.
    """
    plan = state.work.plan
    named = [d for d, r in plan.roles.items() if r in layout.READ_FROM]
    ui.html(sub_row('What the levels are', f'{len(named)} named'))
    if found is None or not found.levels:
        hint('Nothing left to describe.')
        return
    guess = found.joint_depth

    for level in found.levels:
        role = plan.roles.get(level.depth, '')
        if not role and guess == level.depth:
            role = ''                     # left as auto, but named below
        with row(f'Level {level.depth + 1}'):
            with ui.element('div').style(
                    'display: flex; gap: 12px; align-items: center; '
                    'flex-wrap: wrap; width: 100%;'):
                ui.select(options=layout.ROLES, value=role,
                          on_change=lambda e, d=level.depth: _role(
                              state, d, e.value)) \
                    .props('outlined dense options-dense hide-bottom-space') \
                    .style('min-width: 168px')
                ui.label(f'{level.count} folder'
                         f'{"" if level.count == 1 else "s"}: {level.sample}') \
                    .classes('text-xs ndt-dim')
                if guess == level.depth and not plan.roles.get(level.depth):
                    ui.label('looks like the joints') \
                        .classes('text-xs').style('color: #2f7d5f;')

    hint(LEVELS_HINT)


def _role(state: Page, depth: int, value):
    plan = state.work.plan
    if value:
        plan.roles[depth] = value
    else:
        plan.roles.pop(depth, None)
    # A level named as the joint replaces the per-file guess; unnaming it puts
    # the guess back rather than leaving the last answer stuck.
    plan.joint_depth = None
    answer.rematch(state)
