"""
The campaign's girth weld report: which file it is, and a way to say so.

It is the one file in the drop that goes onto every welded joint rather than
onto any one, which is why it has a slot of its own under the table.
"""

from collections import Counter
from typing import Dict

from nicegui import ui

from features.ndt import answer, gather, markup, pieces
from features.ndt.pagestate import Page
from ui.controls import hint


def weld_slot(state: Page, found: gather.Gathering):
    """
    The campaign's girth weld report: which file it is, and a way to say so.

    Under the table because that is what it is about. It is the one file in
    the drop that is filed more than once -- it goes onto every joint that
    has a weld, so a campaign with fourteen welded joints sends it fourteen
    times -- and it belongs to all of them rather than to any one, which is
    why it cannot be a row in the table itself.

    Always drawn, even with nothing in it. A slot standing empty says the
    tool looked and found nothing, and offers the fix; no slot at all says
    the tool never thought about it, and leaves somebody wondering whether
    the report went up.
    """
    shown = answer.shown_joints(state)
    welded = sum(1 for m in shown if m.joint.welds)
    reports = found.weld_reports

    with ui.element('div').classes('panel w-full').style('min-width: 0'):
        ui.html(head_html(reports, welded, len(shown)))

        with ui.element('div').style('padding: 12px 16px 16px'):
            if not reports:
                hint('Nothing in the drop is named like a girth weld report. '
                     'If the campaign has one, choose it and it goes on every '
                     'joint that has a weld. Files nothing else could read '
                     'are what you can choose from.')
                return
            ui.html(rows_html(reports))
            if not welded:
                hint('No joint here has a girth weld, so this goes nowhere '
                     'as things stand.')


def head_html(reports, welded: int, joints: int) -> str:
    """The slot's heading, with the way to choose or change the file."""
    return ('<div class="ndt-panel-head">'
            '<span class="ndt-panel-name">Girth weld report</span>'
            f'<span class="ndt-panel-note">'
            f'{markup.escape(weld_note(reports, welded, joints))}'
            '</span>'
            '<span class="ndt-panel-acts">'
            '<button type="button" class="ndt-only" data-ndt-weldpick>'
            + ('Change' if reports else 'Choose a file')
            + '</button></span></div>')


def rows_html(reports) -> str:
    """Each report in the slot, where it came from, and "Not it"."""
    return ''.join(
        f'<div class="ndt-weld-row">'
        f'<span class="ndt-weld-name">{markup.escape(a.shown)}</span>'
        f'<span class="ndt-weld-where">{markup.escape(weld_where(a))}'
        f'</span>'
        f'<button type="button" class="ndt-weld-off" '
        f'data-ndt-weldoff="{markup.escape(a.filename)}">Not it</button>'
        f'</div>' for a in reports)


def weld_note(reports, welded: int, joints: int) -> str:
    """What the slot says on its own head, shut or open."""
    if not reports:
        return 'none found'
    if not welded:
        return 'no joint has a weld'
    many = f'{len(reports)} files, each ' if len(reports) > 1 else ''
    return f'{many}on {welded} of {joints} joints'


def weld_where(one) -> str:
    """The folder it came out of, which is how two of them are told apart."""
    path = one.filename.replace(chr(92), '/')
    head = path.rpartition('/')[0]
    return head or 'the top of the drop'


def weld_choices(state: Page) -> Dict[str, str]:
    """
    What may be named as the report: the files nothing else could read.

    Not every file in the drop. A scan named as the report would be taken off
    its joint and the joint reported unfinished, which is a worse mistake
    than the one this is here to fix -- and a report that was named like a
    scan would have been read as one, so it would not be missing in the
    first place.
    """
    found = state.gathering
    if not found:
        return {}
    offer = sorted(found.review + found.weld_reports,
                   key=lambda x: x.shown.lower())
    # Two yards send two reports and they are usually the same filename. The
    # leaf alone would draw the choice twice with nothing to tell the two
    # apart, so where a name is not its own the path stands in for it.
    seen = Counter(a.shown for a in offer)
    return {a.filename: (a.shown if seen[a.shown] == 1
                         else a.filename.replace(chr(92), '/'))
            for a in offer}


def ask_weld(state: Page):
    """Which of the set-aside files is the report."""
    choices = weld_choices(state)
    found = state.gathering
    now = ([a.filename for a in found.weld_reports] if found else [])
    state.work.picking = {'weld': now[0] if len(now) == 1 else ''}

    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Which file is the girth weld '
            'report</div>'
            '<p class="ndt-dlg-said">It goes on every joint that has a girth '
            'weld. Only files nothing else could read are offered: a scan '
            'named as the report would be taken off its joint.</p>'
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a file" aria-label="Find a file">'
               if len(choices) > 8 else '')
            + (pieces.picks(choices, state.work.picking['weld'], 'weld', rows=True)
               if choices else
               '<p class="ndt-dlg-said">There is nothing to choose from: '
               'every file in the drop was read as a scan or an export.</p>')
            + '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
               'data-ndt-welddo="none">Take the current one off</button>'
               if now else '')
            + '<button type="button" class="ndt-top-btn" '
            'data-ndt-welddo="cancel">Cancel</button>'
            + ('<button type="button" class="ndt-top-btn go" '
               'data-ndt-welddo="use">Use this file</button>'
               if choices else '')
            + '</div>')
    state.weld_dialog = dialog
    dialog.open()


def weld_done(state: Page, what):
    """Apply what the dialog was told, and shut it."""
    dialog = state.weld_dialog
    if dialog is not None:
        dialog.close()
        state.weld_dialog = None
    said = str(what or '')
    if said == 'cancel':
        return
    fixes = state.work.edits
    if said == 'none':
        for one in list((state.gathering or gather.Gathering())
                        .weld_reports):
            fixes.weld_report[one.filename] = False
        answer.rematch(state)
        return
    picked = str((state.work.picking or {}).get('weld') or '')
    if not picked:
        return
    # One report unless somebody says otherwise: choosing a second while a
    # first stands is how a campaign ends up filing two reports it does not
    # have. The one being replaced is given back to the set-aside pile.
    for one in list((state.gathering or gather.Gathering())
                    .weld_reports):
        if one.filename != picked:
            fixes.weld_report[one.filename] = False
    fixes.weld_report[picked] = True
    answer.rematch(state)


def weld_off(state: Page, filename):
    """Take one file back off the slot."""
    name = str(filename or '')
    if not name:
        return
    state.work.edits.weld_report[name] = False
    answer.rematch(state)
