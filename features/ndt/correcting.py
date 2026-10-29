"""
The two forms: which Merit joint a pile is, and what one file is.

Both are chips under a filter rather than selects, drawn as markup in a
dialog opened for one thing at a time.
"""

from typing import Dict

from nicegui import ui

from features.ndt import (answer, filing, gather, markup, match, naming,
                          pieces, report)


def choose_riser(state: dict, joint_id: str):
    """The rig's joints, as chips under a filter, for one joint."""
    if not joint_id:
        return
    fixes = state['edits']
    choices = riser_choices(state)
    # Lit where it is now, chosen by hand or matched by name. This used to
    # open only for joints the roster could not place, so nothing was ever
    # lit; opened for a placed joint it showed no choice made, and somebody
    # could not tell whether the match had happened at all.
    state['picking'] = {'riser': fixes.riser.get(joint_id)
                        or placed_on(state, joint_id)}
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-title">Which joint is '
            f'{markup.escape(joint_id)}?</div>'
            '<p class="ndt-dlg-said">Every joint on the chosen rigs. '
            'Choosing one files this pile against it, whatever the '
            'filenames suggested. The lit one is where it is now.</p>'
            + _holds_line(state, joint_id)
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a joint" aria-label="Find a joint">'
               if len(choices) > 8 else '')
            + pieces.picks(choices, state['picking']['riser'], 'riser',
                            rows=True)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-riserdo='
            '"clear">Clear</button>'
            '<button type="button" class="ndt-top-btn go" '
            'data-ndt-riserdo="keep">Use this joint</button></div>')
    state['riser_for'] = joint_id
    state['riser_dialog'] = dialog
    dialog.open()


def _holds_line(state: dict, joint_id: str) -> str:
    """The files behind the name, in the chooser, so the choice is informed."""
    for placed in state.get('shown') or []:
        if placed.joint.id == joint_id:
            names = [n for _p, n in filing.to_file(placed.joint, '').files]
            if names:
                return ('<p class="ndt-dlg-said ndt-dlg-files">It holds '
                        + markup.escape(', '.join(names)) + '</p>')
    return ''


def placed_on(state: dict, joint_id: str) -> str:
    """The Merit riser a joint was matched to, if it was."""
    for placed in state.get('shown') or []:
        if placed.joint.id == joint_id and getattr(placed, 'placed', False) \
                and placed.riser is not None:
            return str(placed.riser.id or '')
    return ''


def riser_done(state: dict, what):
    """Keep or clear the joint somebody picked, and shut the dialog."""
    joint_id = state.get('riser_for')
    dialog = state.get('riser_dialog')
    if dialog is not None:
        dialog.close()
    if not joint_id:
        return
    fixes = state['edits']
    picked = (state.get('picking') or {}).get('riser') or ''
    if str(what) == 'keep' and picked:
        fixes.riser[joint_id] = picked
    else:
        fixes.riser.pop(joint_id, None)
    answer.rematch(state)


def riser_choices(state: dict) -> Dict[str, str]:
    """
    Every joint on the chosen rigs, by the number a person would look for.

    The rig is written in when more than one was read, because a joint number
    is only unique within a rig: a list offering "026" twice is a list nobody
    can choose from.
    """
    # Read the way the matching reads them, which is the domain's reading:
    # the list offered and the joints matched cannot disagree about a row.
    risers = [match.Riser.from_row(row) for row in state['risers']]
    rigs = {riser.rig for riser in risers}
    rigs.discard('')
    several = len(rigs) > 1

    out = {}
    for riser in risers:
        if not riser.id:
            continue
        label = (f'{riser.number} - {riser.serial}' if riser.number
                 else riser.serial or riser.id)
        if several:
            label = f'{label}   ({riser.rig})'
        out[riser.id] = label
    # By the number, as a person counts. Merit's roster comes in whatever
    # order it comes, and under the find box it read 1, 10, 100, 101, 102.
    return dict(sorted(out.items(), key=lambda kv: report.natural(kv[1])))


def open_fix(state: dict, at):
    """
    Open the dialog on the file that button belongs to.

    Guarded rather than trusted: the button was drawn against a list that a
    redraw may have replaced, so a stale click has to do nothing instead of
    correcting whichever file now holds that place.
    """
    held = state.get('asides') or []
    try:
        item = held[int(at)]
    except (TypeError, ValueError, IndexError):
        return
    state['fixing'] = item
    show_fix(state)


def show_fix(state: dict):
    """
    What this file is, asked as two questions with the answers on show.

    Two selects in a card, which is the one place on the page that still
    looked like a different tool. The questions are the same; they are chips
    now, under the small headings the rest of the page uses, so what has been
    chosen is readable without opening anything.
    """
    item = state.get('fixing')
    if item is None:
        return
    fixes = state['edits']
    joints = joint_choices(state)
    state['picking'] = {'joint': fixes.joint.get(item.filename, ''),
                        'line': fixes.what.get(item.filename, '')}
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-file">{markup.escape(item.shown)}</div>'
            + (f'<p class="ndt-dlg-said">{markup.escape(item.folder)}</p>'
               if item.folder else '')
            + f'<p class="ndt-dlg-said">{markup.escape(item.why)}</p>'

            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Which joint is it</div>'
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a joint" aria-label="Find a joint">'
               if len(joints) > 8 else '')
            + pieces.picks(joints, state['picking']['joint'], 'joint',
                            rows=True)
            + '</div>'

            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Which line is it</div>'
            + pieces.picks(type_choices(), state['picking']['line'], 'line',
                                 word=True)
            + '</div>'

            '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
                           'data-ndt-fixdo="undo">Undo</button>'
                           if fixes.touched(item.filename) else '')
            + '<button type="button" class="ndt-top-btn" '
            'data-ndt-fixdo="out">Leave it out</button>'
            '<button type="button" class="ndt-top-btn go" '
            'data-ndt-fixdo="keep">Read it anyway</button></div>')
    state['fix_dialog'] = dialog
    dialog.open()


def fix_done(state: dict, what):
    """Apply what the dialog was told, and shut it."""
    item = state.get('fixing')
    dialog = state.get('fix_dialog')
    if dialog is not None:
        dialog.close()
    if item is None:
        return
    fixes = state['edits']
    said = str(what or '')
    if said == 'undo':
        fixes.clear(item.filename)
    elif said == 'out':
        fixes.dropped.add(item.filename)
        fixes.kept.discard(item.filename)
    else:
        picked = state.get('picking') or {}
        joint, line = picked.get('joint') or '', picked.get('line') or ''
        if joint:
            fixes.joint[item.filename] = joint
        if line:
            fixes.what[item.filename] = line
        # Nothing said about either, but "read it anyway" said out loud: the
        # file is kept and read as its own name has it, which is the answer
        # when the parser set it aside over a practice word.
        if not joint and not line:
            fixes.kept.add(item.filename)
        fixes.dropped.discard(item.filename)
    answer.rematch(state)


def chip_picked(state: dict, said):
    """
    Remember a chip, without drawing anything again.

    The browser has already lit it. Redrawing would rebuild the dialog around
    the click that opened it and lose whatever else had been chosen.
    """
    if not isinstance(said, dict):
        return
    field = str(said.get('field') or '')
    if field:
        state.setdefault('picking', {})[field] = str(said.get('value') or '')


def joint_choices(state: dict) -> Dict[str, str]:
    """Every joint already known, so a file is moved onto a real one."""
    found = state['gathering']
    return {j.id: j.id for j in (found.joints if found else [])
            if not j.absorbed}


def type_choices() -> Dict[str, str]:
    out = {w: naming.LINES[w] for w in gather.OWED}
    out[naming.WELD] = 'Girth weld'
    return out
