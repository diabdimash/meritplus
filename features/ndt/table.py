"""
The joints, one row each, tube by tube: the part of the page somebody came for.

The search and the "only unfinished" filter work in the browser; the server
is told afterwards, so a redraw for another reason comes back the same way.
"""

from nicegui import ui

from features.ndt import answer, gather, grid, markup, report
from features.ndt.pagestate import Page
from ui.controls import hint


def toggle_joint(state: Page, joint_id):
    """
    A joint was clicked: show its detail, or put it away again.

    Kept on the session like everything else on this page, so a correction
    made inside an open joint does not close the joint it was made in.
    """
    key = str(joint_id or '')
    if not key:
        return
    opened = state.work.opened
    opened.discard(key) if key in opened else opened.add(key)
    answer.draw(state)


def sorted_by(state: Page, column):
    """
    A heading was clicked: sort by it, or turn it round if it already is.

    Turning it round on a second click is what everybody expects and what
    nothing tells them, so it is the behaviour rather than a tooltip.
    """
    column = str(column or '')
    if not column:
        return
    if state.work.order == column:
        state.work.down = not state.work.down
    else:
        state.work.order, state.work.down = column, False
    answer.draw(state)


def tables(state: Page, found: gather.Gathering):
    """
    The answer: every joint, tube by tube, or weld by weld.

    The one section that does not fold. Everything else on the page is either
    what was put in or reference material; this is what somebody came for.
    """
    every = answer.shown_joints(state)
    shown = looked_for(state, every)
    look = str(state.work.look or '')
    with ui.element('div').classes('panel w-full').style('min-width: 0') \
            .props('data-tour=ndt-joints'):
        # Plain markup, not Quasar controls. Both of these live inside the
        # panel the page redraws, and a control that is destroyed and rebuilt
        # loses the caret in it: typing in the search box moved the focus
        # somewhere else on every character. They filter in the browser now
        # and tell the server after, so a redraw is not on the path at all.
        ui.html(head_html(len(shown), len(every), look,
                          state.work.hide_done))

        with ui.element('div').style('min-width: 0'):
            if not state.matches:
                with ui.element('div').style('padding: 12px 16px 0'):
                    hint('Choose a rig above to place these on the joints '
                         'Merit holds. Until then a joint typed two ways is '
                         'listed twice, because only the roster can say they '
                         'are one.')
            _grid(state, shown)


def head_html(shown: int, every: int, look: str, hide_done: bool) -> str:
    """The table's heading: its count, the search, the filter, the export."""
    return (
        '<div class="ndt-panel-head">'
        '<span class="ndt-panel-name">The joints</span>'
        f'<span class="ndt-panel-note" data-ndt-jcount>'
        f'{joints_note(shown, every)}</span>'
        '<span class="ndt-panel-acts">'
        f'<input class="ndt-look" type="text" data-ndt-look '
        f'placeholder="Find a joint or a file" '
        f'aria-label="Find a joint or a file" '
        f'value="{markup.escape(look)}">'
        f'<button type="button" class="ndt-only'
        f'{" on" if hide_done else ""}" data-ndt-only>'
        'Only unfinished</button>'
        '<button type="button" class="ndt-only" data-ndt-toxl>'
        'To Excel</button>'
        '</span></div>')


def _grid(state: Page, shown):
    """
    Every joint as one row, and the opened ones with their detail under them.

    One block of markup with one delegated handler. Two hundred and twenty-five
    joints is two hundred and twenty-five rows and about fourteen hundred
    badges, which is nothing as markup and would be a page that never draws as
    widgets. This page has been broken that way once already.
    """
    wanted = [m for m in shown
              if not state.work.hide_done or not m.joint.complete]
    ordered = report.in_order(wanted, state.work.order, state.work.down)
    ui.html(grid_html(ordered, state.work.order, state.work.down,
                      state.work.opened))


def grid_html(ordered, order: str, down: bool, opened) -> str:
    """The rows, their heading and the key under them, as one markup."""
    # The empty state is drawn inside the table rather than in place of it, so
    # the search box and the filter that emptied it are still on screen to be
    # undone. Hidden rather than left out when there is something to show:
    # the browser decides which of the two is up, without asking.
    return ('<div class="ndt-scroll"><div class="ndt-grid">'
            + grid.heading(order, down)
            + grid.rows(ordered, opened)
            + '<div class="ndt-nohit"' + ('' if not ordered else ' hidden')
            + '><b>No joint matches</b><span>Clear the search, or turn off '
            '"only unfinished".</span></div>'
            + '</div></div>'
            + '<div class="ndt-foot"><span class="ndt-foot-said">A cell is '
            'one tube. S is the scan and D the data export, each with how '
            'many arrived; a dashed badge is the one that never did. Open a '
            'joint for the filenames.</span>' + grid.LEGEND + '</div>')


def joints_note(shown: int, every: int) -> str:
    """How many joints, and how many of them a filter is letting through."""
    if shown == every:
        return f'{every} joint{"" if every == 1 else "s"}'
    return f'{shown} of {every} joints'


def looked_for(state: Page, matches):
    """
    The joints a search matches, by anything a person might type.

    The joint as the files wrote it, the number Merit holds, the rig, and the
    filenames themselves -- because "which joint was that scan on" is asked at
    least as often as "show me joint 26".
    """
    look = str(state.work.look or '').strip().upper()
    if not look:
        return matches

    def hit(m):
        bits = [m.joint.id, *m.joint.spellings]
        if getattr(m, 'placed', False):
            bits += [m.riser.number, m.riser.serial, m.riser.rig]
        for piece in m.joint.pieces.values():
            bits += [piece.scan or '', piece.data or '', *piece.spares]
        for weld in m.joint.welds:
            bits += [weld.scan or '', weld.data or '']
        return any(look in str(b).upper() for b in bits if b)

    return [m for m in matches if hit(m)]


def noted(state: Page, key: str, value):
    """
    Remember what the browser is already showing, without drawing it again.

    The search and the unfinished filter hide rows in the page. The server is
    told so that the next redraw, for some other reason, comes back filtered
    the same way; redrawing here would undo the very thing that was just
    done, and take the caret with it.

    `key` names a field of the work, as the wiring spells it: a name it does
    not have is an AttributeError rather than a new key nobody reads.
    """
    setattr(state.work, key, value)
