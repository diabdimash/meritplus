"""
The answer column, and the redraw that fills it.

`rematch` reads the pile again and places it again; `draw` puts the result on
screen, section by section. Everything that changes what the page knows ends
in one of the two.
"""

from types import SimpleNamespace
from typing import List

from nicegui import ui

from core.logger import logger
from features.ndt import (asides, gather, grid, layout, markup, match, pieces,
                          rail, reading, report, table, tofile, tomerit,
                          welds)
from features.ndt.pagestate import Page


def rematch(state: Page):
    """
    Read the pile again and place it again. Cheap: it is all strings.

    Read from the filenames every time, with the corrections applied on the
    way through, rather than edited in place. That is what lets a correction
    be undone, and what lets the same folder be dropped again without losing
    the work somebody has done on it.
    """
    names = state.work.filenames
    # The joints are about to change, so anything worked out from them is
    # stale. Cleared here as well as at the top of a draw, because a caller
    # may read the new joints before the draw that follows.
    tofile.forget_suggestions(state)
    fixes, plan = state.work.edits, state.work.plan
    # Twice, and the order is the point. Everything, so a folder that has
    # been left out is still offered to put back; then only what is kept, so
    # the levels describe the campaign rather than the campaign plus whatever
    # was excluded from it. Surveying once over everything let an ignored
    # folder change which level looked like the joints.
    state.shape = layout.survey(names) if names else None
    state.tree = layout.tree(names) if names else None
    state.survey = (layout.survey(layout.keep(names, plan))
                       if names else None)
    state.gathering = gather.gather(names, fixes, plan) if names else None
    state.matches = (
        match.merge(match.resolve(state.gathering.joints,
                                  state.work.risers, fixes))
        if state.gathering and state.work.risers else [])
    draw(state)


def shown_joints(state: Page) -> List:
    """
    The joints to draw: matched where a rig is chosen, gathered otherwise.

    Before a rig is chosen there is nothing to match against, so the gathered
    joints stand in with a placed=False shape the tables can read the same way.
    Absorbed joints are left out: they hold no files, having given them to the
    joint they turned out to be.
    """
    if state.matches:
        return state.matches
    found = state.gathering
    return [SimpleNamespace(joint=j, placed=False, riser=None,
                            how='no rig chosen', ambiguous=False)
            for j in (found.joints if found else []) if not j.absorbed]


def draw(state: Page):
    # For a page that is still there. The answer column is the last thing a
    # build makes, so it is the one to ask; a build that has not got that far
    # has nothing to draw into yet either.
    if not pieces.alive(state.answer):
        logger.info('Skipped a redraw: the page it was for is gone.')
        return
    # The joints as the tables show them, kept where every section can read
    # the same list. Filing offers exactly what the answer shows, so a joint
    # somebody can see is a joint somebody can file.
    state.shown = shown_joints(state)
    tofile.forget_suggestions(state)
    rail.rail_notes(state)
    setup = state.setup
    if setup is not None:
        setup.clear()
        with setup:
            reading.draw_setup(state)

    # Once there is a rig and a drop, the question is asked without anybody
    # having to find the button. A page holding everything it needs while
    # saying "no inspections" reads as an answer rather than as a question
    # nobody put.
    if state.work.sites and state.work.filenames \
            and not state.work.asked_merit \
            and (state.work.window or 'latest') != 'range':
        tomerit.look_for_inspections(state, again=False, quiet=True)

    # Before the panels are drawn, so the reading state is already set when
    # the filing panel says whether it is reading. After them, the panel
    # would say "not read yet" for the length of the first batch.
    tomerit.read_them(state, quiet=True)

    holder = state.answer
    if holder is None:
        return
    holder.clear()
    state.asides = []
    with holder:
        found = state.gathering
        if not found or not found.seen:
            # Drawn out empty rather than left blank. A page that shows a
            # heading and then stops reads as one that failed halfway through
            # loading; drawn out it reads as one waiting for its data, and it
            # says where every part of the answer will appear.
            _empty(state)
            return
        _headline(state, found)
        table.tables(state, found)
        welds.weld_slot(state, found)
        asides.did_not_count(state, found)
        tomerit.to_merit(state)


def _empty(state: Page):
    """The dashboard and the table before there is anything in them."""
    waiting = ('Choose a rig, then drop the campaign folder in.'
               if not state.work.sites else
               'Drop the campaign folder in. Nothing is uploaded: only the '
               'filenames are read.')

    with ui.element('div').classes('panel w-full ndt-skel') \
            .style('overflow: hidden'):
        with ui.element('div').classes('ndt-figures'):
            _figure_bones('joints complete')
            for what in gather.OWED:
                _figure_bones(grid.HEADS[what])
            _figure_bones('girth welds')
        ui.html('<div class="ndt-acct" style="opacity:.55">'
                'Nothing read yet.</div>')

    with ui.element('div').classes('panel w-full ndt-skel'):
        # The same heading as the real table, and it keeps the export: a
        # workbook written with nothing in it is the template for filling one
        # in by hand, and that is exactly what somebody wants at the moment
        # there is nothing in the table. A button that appears only once you
        # have the answer is no use to somebody trying to describe a campaign
        # they cannot drop.
        ui.html('<div class="ndt-panel-head">'
                '<span class="ndt-panel-name">The joints</span>'
                '<span class="ndt-panel-note">none yet</span>'
                '<span class="ndt-panel-acts">'
                '<button type="button" class="ndt-only" data-ndt-toxl>'
                'Excel template</button>'
                '</span></div>')
        with ui.element('div').classes('panel-body'):
            ui.html('<div class="ndt-grid">'
                    + grid.heading('joint', False)
                    + report.skeleton_rows()
                    + '</div>'
                    + f'<div class="ndt-waiting">{markup.escape(waiting)}</div>')
            # Whatever just happened, said here too. The empty state is the
            # one somebody is looking at when they fetch the template, and a
            # result with nowhere to appear is a button that does nothing as
            # far as anybody can tell.
            tomerit.result_line(state)


def _figure_bones(label: str):
    ui.html('<div class="ndt-fig">'
            '<div class="ndt-fig-n"><span class="ndt-bone"></span></div>'
            f'<div class="ndt-fig-l">{markup.escape(label)}</div>'
            '<div class="ndt-fig-note"><span class="ndt-bone" '
            'style="width:56px"></span></div></div>')


def _headline(state: Page, found: gather.Gathering):
    """
    What is owed, and the proof the counts are worth reading.

    Owed rather than had. "Six main tubes owed" sends somebody to do six
    scans; "sixty main tubes" is a number nobody acts on, and on a finished
    campaign both say the same thing anyway. Colour only where there is work,
    because six amber numbers say no more than one does.
    """
    tally = report.counts(shown_joints(state), found)
    with ui.element('div').classes('panel w-full').style('overflow: hidden') \
            .props('data-tour=ndt-figures'):
        with ui.element('div').classes('ndt-figures'):
            for one in figures(tally):
                ui.html(one)
        ui.html(accounted(found, len(state.work.filenames)))


def figures(tally) -> List[str]:
    """The figures across the top, each as its own markup."""
    out = [figure(f'{tally["complete"]} of {tally["joints"]}',
                  'joints complete',
                  f'{tally["unfinished"]} unfinished'
                  if tally['unfinished'] else 'all of them',
                  'owed' if tally['unfinished'] else '')]
    for what in gather.OWED:
        owed = tally[f'{what}_owed']
        out.append(figure(str(owed) if owed else str(tally[what]),
                          f'{grid.HEADS[what]} owed' if owed
                          else grid.HEADS[what],
                          'scan or export' if owed else 'all in',
                          'owed' if owed else ''))
    out.append(figure(str(tally['welds']), 'girth welds',
                      f'on {tally["welded"]} joint'
                      f'{"" if tally["welded"] == 1 else "s"}'))
    return out


def accounted(found: gather.Gathering, dropped: int) -> str:
    """The line under the figures: every file came out somewhere, or not."""
    ok, out = found.accounted
    # What the folder rules left out, and nothing else. `seen` is the
    # pile after both the ignored folders and the files dropped by hand
    # have gone, so subtracting it alone counted the hand-dropped ones
    # here and again in the clause below: three files with one dropped
    # read "2 of 2 accounted for, 1 in folders you left out, 1 left out
    # by hand", which is one file twice and a folder rule nobody made.
    skipped = dropped - found.seen - found.dropped
    note = (f'{out} of {found.seen} files accounted for'
            + (f', {skipped} in folders you left out' if skipped else '')
            + (f', {found.dropped} left out by hand'
               if found.dropped else '') + '.')
    if ok:
        return (f'<div class="ndt-acct">{markup.escape(note)} Every one is '
                f'against a joint, in the calibration list, or set '
                f'aside.</div>')
    return (f'<div class="ndt-acct bad">{markup.escape(note)} '
            f'{found.seen - out} went missing, which is a bug in this '
            f'tool. Do not trust the counts above.</div>')


def figure(number: str, label: str, note: str = '', tone: str = '') -> str:
    """One number, what it counts, and what is left of it."""
    return (f'<div class="ndt-fig {tone}">'
            f'<div class="ndt-fig-n">{markup.escape(number)}</div>'
            f'<div class="ndt-fig-l">{markup.escape(label)}</div>'
            + (f'<div class="ndt-fig-note">{markup.escape(note)}</div>'
               if note else '')
            + '</div>')
