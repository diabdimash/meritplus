"""
Everything that counted towards nothing, in one section with a tab each.

Joints no chosen rig has, calibration runs, and files nothing could read --
with what was put right by hand kept in view, so it can be taken back.
"""

from nicegui import ui

from features.ndt import (answer, correcting, filing, gather, markup, pieces,
                          report)
from features.ndt import edits as corrections
from features.ndt.pagestate import Page


def _corrections_note(state: Page):
    """
    How many corrections stand, and the way to take them all back off.

    It sat under the figures, where it read as a fact about the campaign
    rather than as something somebody had done, and its label and its button
    were a paragraph and a Quasar link that never lined up. It belongs with
    the corrections themselves.
    """
    made = state.work.edits.count
    if not made:
        return
    ui.html('<div class="ndt-doing">'
            f'<span class="ndt-doing-said">{made} correction'
            f'{"" if made == 1 else "s"} applied by hand. They are kept apart '
            'from the files, so undoing one changes the counts back.</span>'
            '<span class="ndt-doing-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-undoall>'
            'Undo all</button></span></div>')


#: The three reasons a file did not count, in the order somebody works
#: through them: the ones that are probably a joint, the ones that are
#: probably not, and the ones nothing could read.
TABS = (('lost', 'Not on this rig'),
        ('cal', 'Calibration runs'),
        ('aside', 'Set aside'))


WHY = {
    'lost': 'Either a joint the roster does not have, which wants a joint '
            'chosen for it, or not a joint at all. A name read wrongly can '
            'invent one.',
    'cal': 'Kept because they were in the folder. A calibration proves the '
           'kit was working, not that a joint was scanned, so none of these '
           'count towards a joint.',
    'aside': 'Nothing here was thrown away. Each says why it could not be '
             'read. Put one right and the counts above change.',
}


def did_not_count(state: Page, found: gather.Gathering):
    """
    Everything that counted towards nothing, in one section with a tab each.

    Three sections competing with each other and with the answer was three
    scrolls past reference material. One section says how much of it there is
    on its own shut summary, and the tabs say what kind without opening
    anything.

    The lists are all put in `asides` whatever tab is showing, so the index a
    "put it right" button carries means the same thing from one draw to the
    next. Only the chosen one is drawn.
    """
    lost = sorted((m for m in answer.shown_joints(state)
                   if not getattr(m, 'placed', False)),
                  key=lambda m: report.natural(m.joint.id)) \
        if state.matches else []
    # A file left out by hand is gone from the piles, because leaving it out
    # is exactly what the correction did. It is put back here so it can be
    # seen and taken back: a decision you cannot find is a decision you
    # cannot undo, and the only way back was an "undo all" that took every
    # other decision with it.
    known = ({a.filename for a in found.calibrations}
             | {a.filename for a in found.review}
             | {a.filename for a in found.weld_reports})
    by_hand = [gather.Aside(filename=f, why='left out by hand')
               for f in sorted(state.work.edits.dropped) if f not in known]
    piles = {'lost': lost, 'cal': found.calibrations,
             'aside': list(found.review) + by_hand}
    total = sum(len(v) for v in piles.values())
    # A file put right leaves this section: it is read as a scan now, or it
    # was left out on purpose. So how far through the work somebody is cannot
    # be counted from what is still here, which is what made the progress bar
    # sit at nothing however many corrections were made. The ones that have
    # gone are counted from the corrections themselves, and the section stays
    # up while any stand, so the record of what was done does not vanish with
    # the last file it applied to.
    done = state.work.edits.count
    if not total and not done:
        return

    # Fixed order, always, so an index is stable. Only the files have one; an
    # unplaced joint is corrected by its own row.
    held = state.asides = []
    offsets = {}
    for key, _ in TABS:
        offsets[key] = len(held)
        if key != 'lost':
            held.extend(piles[key])

    tab = state.work.tab or next((k for k, _ in TABS if piles[k]),
                                   TABS[0][0])
    if not piles.get(tab):
        tab = next((k for k, _ in TABS if piles[k]), tab)

    # Everything that ever needed a decision: what is still waiting, plus
    # what has been dealt with and left.
    waiting = sum(1 for a in held
                  if not state.work.edits.touched(a.filename, a.joint))
    waiting += sum(1 for m in lost
                   if m.joint.id not in state.work.edits.riser)
    asked = done + waiting

    with pieces.fold(state, 'aside', 'Did not count', aside_note(total, done),
                     shut_by_default=False, flush=True):
        if done:
            # How far through the correcting somebody is. Forty files to put
            # right with nothing saying how many are left is forty files with
            # no end in sight.
            ui.html('<div class="ndt-progress">'
                    f'<span class="ndt-progress-said">{done} of {asked} put '
                    f'right</span><span class="ndt-progress-bar">'
                    f'<i style="width:{round(done / asked * 100)}%"></i>'
                    '</span></div>')

        with ui.element('div').classes('ndt-tabs'):
            for key, label in TABS:
                if not piles[key]:
                    continue
                ui.html(tab_html(key, label, len(piles[key]), key == tab))

        with ui.element('div').classes('ndt-aside-body'):
            ui.html(said_html(tab))
            if not piles[tab]:
                ui.html('<div class="ndt-aside-list"><div class="ndt-aside-'
                        'none">Nothing left here. Every one has been put '
                        'right.</div></div>')
            elif tab == 'lost':
                unplaced_list(state, lost)
            else:
                report.aside_table(list(piles[tab]), state.work.edits,
                                   offsets[tab], state.work.sizes)
            _corrections_note(state)


def tab_html(key: str, label: str, many: int, on: bool) -> str:
    return (f'<button class="ndt-tab{" on" if on else ""}" '
            f'type="button" data-ndt-tab="{key}">{markup.escape(label)}'
            f'<span>{many}</span></button>')


def said_html(tab: str) -> str:
    """What the list under a tab is, over it."""
    return f'<p class="ndt-aside-said">{markup.escape(WHY[tab])}</p>'


def aside_note(total: int, done: int) -> str:
    """What the section says while it is shut."""
    said = f'{total} file{"" if total == 1 else "s"} did not count'
    return f'{said} · {done} put right' if done else said


def tab_chosen(state: Page, key):
    state.work.tab = str(key or '') or None
    answer.draw(state)


def unplaced_list(state: Page, lost) -> None:
    """
    The joints no chosen rig has, in the same list as the files beside them.

    Markup, like the other two tabs and for the same reason: this was a row of
    Quasar widgets per joint, and a select of every joint on the rig is four
    hundred options drawn once per unplaced joint. That is the shape that
    stalled the renderer and lost a campaign.
    """
    rows = []
    for placed in lost:
        joint = placed.joint
        chosen = state.work.edits.riser.get(joint.id)
        said = (correcting.riser_choices(state).get(chosen, chosen) if chosen
                else placed.how)
        rows.append(
            f'<div class="ndt-aside-row{" done" if chosen else ""}">'
            f'<div class="ndt-aside-line">'
            f'<span class="ndt-aside-what">'
            f'<span class="ndt-aside-name">{markup.escape(joint.id)}</span>'
            f'<span class="ndt-aside-where">{joint.files} file'
            f'{"" if joint.files == 1 else "s"}</span></span>'
            f'<span class="ndt-aside-size"></span>'
            f'<span class="ndt-aside-why" title="{markup.escape(said)}">'
            f'{markup.escape(said)}</span>'
            f'<button type="button" class="ndt-act quiet" '
            f'data-ndt-disown="{markup.escape(joint.id)}" '
            f'title="Its files go to the set-aside list, where this can be '
            f'undone">Not a joint</button>'
            f'<button type="button" class="ndt-act'
            f'{" undo" if chosen else ""}" '
            f'data-ndt-riser="{markup.escape(joint.id)}">'
            f'{"Change it" if chosen else "Which joint is it?"}</button>'
            f'</div>' + files_of(joint) + '</div>')
    ui.html('<div class="ndt-aside-list">' + ''.join(rows) + '</div>')


def files_of(joint, at_most: int = 6) -> str:
    """
    What a joint that could not be placed actually holds, under its row.

    Before assigning, not after: whether NOB-VAK-DDS2-083 is Merit's 083 or
    a typo for 038 is answered by what its files are called, and that was
    a count. The first few are shown and the rest are in the tooltip.
    """
    names = [n for _p, n in filing.to_file(joint, '').files]
    if not names:
        return ''
    shown = ', '.join(markup.escape(n) for n in names[:at_most])
    more = len(names) - at_most
    return (f'<div class="ndt-aside-files" title="{markup.escape(", ".join(names))}">'
            + shown + (f' and {more} more' if more > 0 else '') + '</div>')


def disown(state: Page, joint_id: str):
    """
    Somebody said this is not a joint.

    Its files are not thrown away: they go to the set-aside list saying
    "X is not a joint", where an undo owns the joint again. A name read
    wrongly can invent a joint -- B0X read as a joint number until a zero
    typed for an O was understood -- and somebody who can see that should
    be able to say so without hunting down each of its files.
    """
    if not joint_id:
        return
    state.work.edits.not_a_joint.add(joint_id)
    answer.rematch(state)


def undo_one(state: Page, at):
    """
    Take one correction back off, by the index the button carried.

    Guarded rather than trusted, like the fix button beside it: the row was
    drawn against a list a redraw may since have replaced, so a stale click
    has to do nothing rather than undo whichever file now holds that place.
    """
    held = state.asides or []
    try:
        which = held[int(at)]
    except (TypeError, ValueError, IndexError):
        return
    state.work.edits.clear(which.filename)
    # A file set aside because its joint was disowned is put back by owning
    # the joint again: the decision was about the joint, and undoing it for
    # one file while the joint stays disowned would be no undo at all.
    if getattr(which, 'joint', ''):
        state.work.edits.own(which.joint)
    answer.rematch(state)


def undo_all(state: Page):
    state.work.edits = corrections.Edits()
    answer.rematch(state)
