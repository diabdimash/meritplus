"""
The three panels folded away by default, and the two bars that are not.

Inventory, Merit's own figures and the key to the drawing are all reference:
read once, remembered, in the way afterwards. The busy bar and the trouble bar
are the opposite -- they appear only when there is something to say.
"""
import html
import pathlib
import re
from dataclasses import replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence

from nicegui import background_tasks, ui

from core.logger import logger
from features.analytics import (merit, palette, questions, reconcile, stages,
                                todo, workflow)
from features.analytics.joint_icon import (AUX_LINES, big_flange, flange, ring)
from features.analytics.record_view import show_record
from features.analytics.riser_facts import (buoyant, date, fetch_assessment,
                                            is_pup, learn_shape)
from features.analytics.workspace.common import (KEY_CAP, _again, _caret,
    _chosen, _grade_badge, _html, _state_word)
from features.analytics.workspace.controls import (_out_of_date)


def _disclosures(state: dict, placed):
    """
    Three panels nobody needs open to do the job, and a way back to each.

    The inventory matrix, Merit's own figures and the key to the drawing are
    all reference: read once, remembered, in the way afterwards. Closed by
    default, and each says what it is on its own button.
    """
    with ui.element('div').classes('ws-discs'):
        with ui.element('div').classes('ws-disc-row'):
            _disc(state, 'ws_inventory', 'Inventory by condition')
            _numbers_disc(state)
            if SHOW_PAPERWORK and state.get('draw_paperwork'):
                _disc(state, 'ws_papers', 'Paperwork')
            _disc(state, 'ws_key', 'What the joints show')
            if SHOW_TIMING and state.get('timing') is not None:
                _disc(state, 'ws_timing', 'Where the time went')
            _cell_chip(state)
        if state.get('ws_numbers'):
            _numbers(state)
        if state.get('ws_inventory'):
            _matrix(state, placed)
        if (SHOW_PAPERWORK and state.get('ws_papers')
                and state.get('draw_paperwork')):
            _paperwork_panel(state)
        if state.get('ws_key'):
            _key(state)
        if SHOW_TIMING and state.get('ws_timing'):
            _timing(state)


def _timing(state: dict):
    """
    Where the last read spent itself, measured rather than reasoned about.

    Two numbers are worth more than the rest of the table: how much of the
    read was spent waiting on Merit and how much was spent working here. The
    read has been made faster twice on argument alone -- batching, then
    paging -- and neither change knew which of those two it was shortening.
    """
    ledger = state.get('timing')
    if ledger is None:
        return
    with ui.element('div').classes('ws-timing'):
        verdict = ledger.verdict()
        if verdict:
            ui.label(verdict).classes('ws-timing-verdict')
        _html(f'<pre class="ws-timing-body">'
              f'{html.escape(ledger.report())}</pre>')
        with ui.element('div').classes('ws-timing-foot'):
            ui.label('Timed on the last read. Press Read again to remeasure.'
                     ).classes('ws-timing-note')
            save = _html('<button class="ws-link" type="button">'
                         'save to a file</button>')
            save.tooltip('writes the whole breakdown where it can be sent on')
            save.on('click', lambda: _save_timing(state))


def _save_timing(state: dict):
    """The breakdown on disk, because a screenshot of a table is not data."""
    ledger = state.get('timing')
    if ledger is None:
        return
    where = pathlib.Path('read-timing.txt')
    try:
        where.write_text(
            f'{datetime.now():%Y-%m-%d %H:%M:%S}\n\n'
            + ledger.verdict() + '\n\n' + ledger.report() + '\n',
            encoding='utf-8')
        ui.notify(f'Written to {where.resolve()}', type='positive')
    except OSError as exc:
        ui.notify(f'Could not write it: {exc}', type='negative')


def _paperwork_panel(state: dict):
    """
    Which joints are missing a certificate, a databook or a disposition.

    Drawn by the page rather than here: it is the one part of the old
    analytics page this one does not replace, and it reads the document
    library through `gaps.py`. Kept reachable rather than deleted with the
    rest of that page -- a working report is not something to lose because
    the frame around it changed.

    It carries its own furniture and will not match the card until somebody
    redraws it. That is a job, not a reason to drop it.
    """
    draw = state.get('draw_paperwork')
    if draw is None:
        return
    with ui.element('div').classes('ws-guest'):
        try:
            draw()
        except Exception as exc:                     # noqa: BLE001
            logger.error(f'Could not draw the paperwork report: {exc}')
            ui.label('The paperwork report could not be drawn. '
                     'The rest of the page is unaffected.').classes(
                'ws-trouble-said')


def _numbers_disc(state: dict):
    """
    Merit's numbers, and the rows behind them fetched while they are read.

    The figures come off the status dashboard, which sends counts and no
    rows -- that is what turned six requests into one. So the first click on
    a figure has to search for its joints, and one of those searches is the
    one Merit takes four seconds over. It only ever happened once per figure,
    which is exactly what "slow the first time and instant after" is.

    Opening this panel is the moment somebody has said they are interested,
    and it is several seconds before they can have read six numbers and
    picked one. The rows are fetched during those seconds instead of after
    them. Nothing is fetched on a read nobody opens this on.
    """
    on = bool(state.get('ws_numbers'))
    label = "Merit's numbers" + (' · asking…' if state.get('merit_asking')
                                 else '')
    button = _html(f'<button class="ws-disc{" on" if on else ""}" '
                   f'type="button">{html.escape(label)} '
                   f'{_caret(on)}</button>')

    def toggle():
        warm = state.get('do_warm_merit')
        if not on and warm is not None:
            warm()
        _again(state, ws_numbers=not on)

    button.on('click', toggle)


def _disc(state: dict, key: str, label: str):
    on = bool(state.get(key))
    button = _html(f'<button class="ws-disc{" on" if on else ""}" '
                     f'type="button">{html.escape(label)} '
                     f'{_caret(on)}'
                     f'</button>')
    button.on('click', lambda: _again(state, **{key: not on}))


def _cell_chip(state: dict):
    cell = state.get('ws_cell')
    if not cell:
        return
    kept, grade = cell
    with ui.element('span').classes('ws-cell-chip'):
        ui.label(f'{kept} · {questions.condition_words(grade) or grade}')
        _html('<button class="ws-x" type="button" '
                'aria-label="Clear">×</button>').on(
            'click', lambda: _again(state, ws_cell=None, ws_picked=None))


def _matrix(state: dict, placed):
    """
    Every joint by state and condition, as a block of counts.

    Colour says how bad and weight says how many, because one joint at
    condition 5 must not disappear beside ninety at condition 2.
    """
    counts, states_seen = {}, []
    for one in placed:
        kept = _state_word(one.joint)
        if kept not in states_seen:
            states_seen.append(kept)
        grade = one.joint.condition
        if grade is not None:
            counts[(kept, grade)] = counts.get((kept, grade), 0) + 1
    grades = [g for g in range(1, 6) if any(k[1] == g for k in counts)]
    if not grades or not states_seen:
        return
    most = max([1] + list(counts.values()))

    with ui.element('div').classes('ws-panel'):
        with ui.element('div').classes('ws-panel-head'):
            ui.label('Every joint read from Merit, by state and condition'
                     ).classes('ws-panel-words')
            ui.label('click the cell again to clear' if state.get('ws_cell')
                     else 'click a cell to keep only those joints').classes(
                'ws-panel-hint')
        with ui.element('div').classes('ws-matrix').style(
                f'grid-template-columns: 126px '
                f'repeat({len(grades)}, minmax(0, 1fr));'):
            ui.element('span')
            for grade in grades:
                ui.label(questions.condition_words(grade) or str(grade)
                         ).classes('ws-matrix-col')
            for kept in states_seen:
                ui.label(kept).classes('ws-matrix-row')
                for grade in grades:
                    _matrix_cell(state, kept, grade,
                                 counts.get((kept, grade), 0), most)


def _matrix_cell(state: dict, kept: str, grade: int, count: int, most: int):
    on = state.get('ws_cell') == [kept, grade]
    share = 0.16 + 0.74 * (count / most) if count else 0.0
    tint = palette.condition(grade) + f'{round(share * 255):02x}'
    cell = _html(
        f'<button class="ws-cell{" on" if on else ""}'
        f'{" empty" if not count else ""}" type="button" '
        f'style="background:{tint};'
        f'color:{"var(--ink)" if share > 0.45 else "var(--muted)"}">'
        f'{count if count else "·"}</button>')
    if count:
        cell.tooltip(f'{count} joints · {kept} · '
                     f'{questions.condition_words(grade) or grade}')
        cell.on('click', lambda: _again(
            state, ws_cell=None if on else [kept, grade], ws_picked=None))


def _numbers(state: dict):
    """
    Merit's own six figures, each a way into the joints behind it.

    These are asked for, not worked out. The first version of this panel
    counted the joints on screen and called them Merit's numbers, which is
    the one thing this page must not do: the customer quotes Merit's tiles at
    you, and a figure derived here would disagree with them the moment Merit
    changed a rule.
    """
    tallies = state.get('merit') or {}
    if not tallies:
        # Still on its way, rather than never asked for. The figures are
        # fetched behind the fleet now -- they were 84 per cent of the read
        # and they fill this panel, which is shut until somebody opens it --
        # so "press Read" would be wrong advice for the few seconds it takes.
        with ui.element('div').classes('ws-numbers-none'):
            ui.label('Still asking Merit for its figures…'
                     if state.get('merit_asking')
                     else 'Merit has not been asked yet. Press Read.')
        return

    if _out_of_date(state):
        # Said above the figures rather than beside them, because it is true
        # of all six: they were asked for a different question and none of
        # them answers this one.
        rigs = len(_chosen(state))
        was = len(state.get('read_sites') or ())
        coming = state.get('do_refresh_merit') is not None
        with ui.element('div').classes('ws-numbers-stale'):
            ui.label('These are the figures for the last read'
                     + (f' · {was} rig{"" if was == 1 else "s"}, not the '
                        f'{rigs} shown now' if was != rigs else '')
                     + ('. Asking Merit again…' if coming
                        else '. Read again for the fleet on screen.'))

    with ui.element('div').classes('ws-numbers'):
        for group, keys in (
                ('Assessments', ('assessments_new_draft', 'assessments_pending',
                                 'assessments_due')),
                ('Inspections', ('inspections_draft', 'inspections_pending',
                                 'inspections_due'))):
            with ui.element('div'):
                with ui.element('div').classes('ws-numbers-head'):
                    ui.label(group).classes('ws-eyebrow')
                for key in keys:
                    _merit_row(state, key, tallies.get(key))


UNIT = {'assessments': 'records', 'inspections': 'records',
        'risers': 'joints'}


def _merit_row(state, key, tally):
    """
    One of Merit's figures, and a way into the joints behind it.

    There used to be a second number beside each, captioned "here": how many
    joints this page places at the matching stage. It is gone. Against the
    four figures Merit counts in records it was comparing records with joints
    and neither number answered the other; against the two it counts in
    joints it was a real disagreement, but a bare "31 · 145" is not one
    anybody can act on -- there was no way to see which joints differed, and
    clicking the row opens Merit's list either way, not this page's. This
    page's own reading of the same fleet is on the strip at the top, in
    words, at full size. Two readings of one fleet is worth having; two
    unlabelled numbers touching each other is not.

    What stays on a record row is how many joints its records sit on, which
    is not a second opinion -- it is Merit's own figure in the unit the rest
    of the page counts in, and it is what clicking the row opens.

    A figure of nought is not a way in: there is nothing behind it, and a
    button that looks live and does nothing is worse than one that does not
    look live.
    """
    ask = merit.BY_KEY.get(key)
    words = ask.words if ask else key
    known = tally is not None and tally.known
    said = str(tally.total) if known else '-'
    unit = UNIT.get(ask.source if ask else '', 'joints')
    ids = _merit_joints(tally)
    # A figure off Merit's status dashboard arrives as a count with no rows
    # behind it -- that is what makes it one request instead of six. It is
    # still a way in: opening it searches for that one figure's rows.
    fetch = state.get('do_merit_rows')
    waiting = state.get('merit_opening') == key
    live = bool(ids) or bool(getattr(tally, 'openable', False) and fetch)

    if waiting:
        beside = 'opening…'
    elif ids and unit != 'joints':
        beside = f'on {len(ids)} joint{"s" if len(ids) != 1 else ""}'
    else:
        beside = ''

    row = _html(
        f'<button class="ws-number{"" if live else " flat"}" type="button">'
        f'<span class="ws-number-k">{html.escape(words)}'
        f'<span class="ws-number-u">{html.escape(unit)}</span></span>'
        f'<span class="ws-number-v">{html.escape(said)}'
        f'<span class="ws-number-mine">{html.escape(beside)}</span>'
        f'<span class="ws-number-go">{"›" if live else ""}</span>'
        f'</span></button>')
    row.tooltip(
        (ask.means if ask else '')
        + f' · Merit counts {said} {unit}'
        + (f', on {len(ids)} joints' if ids and unit != 'joints' else '')
        + ('' if live else ' · nothing to open'
           if known else ' · Merit did not answer')
        + (' · click to fetch the joints behind it'
           if live and not ids else ''))

    on = bool(ids) and state.get('ws_only') == ids
    if not live or waiting:
        return

    def open_it():
        if not ids:
            if fetch is not None:
                fetch(key)
            return
        _again(state, ws_job=None, ws_condition=None, ws_month=None,
               ws_within=None, ws_cell=None, ws_unfit=False,
               ws_only=None if on else ids,
               ws_only_words=None if on else words,
               ws_view='table', ws_picked=None)

    row.on('click', open_it)


def _merit_joints(tally):
    """
    The risers behind one of Merit's figures.

    Merit returns the rows as well as the total, so a figure can be opened
    into the joints it counted rather than into this page's guess at which
    they were.
    """
    rows = getattr(tally, 'rows', None) or []
    return {reconcile.riser_id(row) for row in rows
            if reconcile.riser_id(row)}


def _key(state: dict):
    """
    The drawing explained once, using the drawing itself.

    Drawn grey rather than in a stage colour: this is the shape being
    explained, not a joint, and painting it as though it were one invites the
    reader to look up what stage the example is at.
    """
    with ui.element('div').classes('ws-key'):
        with ui.element('div').classes('ws-key-col ws-key-shape'):
            ui.label('The joint').classes('ws-eyebrow')
            _key_glyph()
        with ui.element('div').classes('ws-key-col'):
            ui.label('What it shows').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-lines'):
                # Two columns, so the terms line up and no punctuation has to
                # stand in for the gap between a thing and what it means.
                for term, means in (
                        ('Ring colour', 'what stage the joint is on'),
                        ('Middle number',
                         "the joint's overall condition"),
                        ('Blue collar',
                         'has buoyancy; bare means a pup joint'),
                        ('Dashed red ring',
                         'not fit to return to service')):
                    with ui.element('div').classes('ws-key-pair'):
                        ui.label(term).classes('ws-key-term')
                        ui.label(means).classes('ws-key-means-of')
        with ui.element('div').classes('ws-key-col'):
            ui.label('Condition').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-list'):
                for grade in range(1, 6):
                    with ui.element('span').classes('ws-key-item'):
                        _grade_badge(grade)
                        ui.label(questions.condition_words(grade) or '')
        with ui.element('div').classes('ws-key-col'):
            ui.label('Stage').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-list'):
                for stage in stages.ORDER:
                    if stage == stages.OUT:
                        continue
                    with ui.element('span').classes('ws-key-stage'):
                        _html(f'<span class="ws-dot" style="border-color:'
                              f'{stages.COLOURS[stage]}"></span>')
                        with ui.element('span').classes('ws-key-stage-words'):
                            ui.label(stages.WORDS[stage])
                            ui.label(stages.MEANS.get(stage, '')).classes(
                                'ws-key-means')


KEY_WIDE, KEY_TALL = 250.0, 170.0
KEY_CX, KEY_CY, KEY_SIZE, KEY_TUBE = 125.0, 80.0, 132.0, 33.0

KEY_AWAY = 2.2

def key_marks():
    """
    Where each line's name goes: its text, its point, and which way it grows.

    Separated from the drawing so the geometry can be checked without a
    browser. Every label here has been clipped at some point -- the letters
    at the sides, then "Mud Boost" off the top when a baseline was nudged
    the wrong way -- and each time it took a screenshot to notice.
    """
    import math

    found = []
    for _label, part, _bore, angle in AUX_LINES:
        at = math.radians(angle)
        away = KEY_TUBE * KEY_AWAY
        x = KEY_CX + away * math.cos(at)
        y = KEY_CY - away * math.sin(at)
        across, up = math.cos(at), math.sin(at)

        # Anchored away from the flange, so a name grows outwards into the
        # space rather than back across the drawing it is labelling.
        if across > 0.3:
            anchor, x = 'start', x + 3
        elif across < -0.3:
            anchor, x = 'end', x - 3
        else:
            anchor = 'middle'

        # A baseline is the bottom of the letters, so a name above the flange
        # has to come down by its own cap height or it is drawn off the top.
        y += KEY_CAP if up > 0.8 else (11 if up < -0.5 else 4)
        found.append((_line_name(part), x, y, anchor))
    return found


def _line_name(part: str) -> str:
    """
    What an auxiliary line is called, without saying "Line" five times.

    On a drawing where every label points at a line, the word is the one part
    of each name carrying no information.
    """
    return part.replace(' Line', '')


def _key_glyph():
    """
    The joint at a size where its lines can be named on the drawing itself.

    The names were single letters -- K, C, B, H1, H2 -- with a list beside
    the picture saying what each stood for. That is a legend for a legend:
    the whole point of this panel is to explain the drawing once, and it
    explained it in a code that then had to be explained.

    The box is wider than the flange because the names sit outside it, which
    is where there is room for them. Drawn at the flange's own width they ran
    off both edges and the first and last letters were cut off.

    The same geometry the rack draws, from `ring`, so the key cannot drift
    from the thing it explains.
    """
    grey = palette.FAINT
    body = ring(KEY_SIZE, KEY_CX, KEY_CY, KEY_TUBE,
                 lambda part: grey, True, grey)
    marks = ''.join(
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-size="11.5" font-weight="600" fill="{palette.MUTED}">'
        f'{html.escape(name)}</text>'
        for name, x, y, anchor in key_marks())

    _html(f'<svg class="ws-key-glyph" viewBox="0 0 {KEY_WIDE:.0f} '
          f'{KEY_TALL:.0f}" width="{KEY_WIDE:.0f}" height="{KEY_TALL:.0f}" '
          f'role="img" aria-label="A riser joint and its lines">{body}'
          f'<text x="{KEY_CX}" y="{KEY_CY + 7:.0f}" text-anchor="middle" '
          f'font-size="21" font-weight="700" fill="{palette.MUTED}">3</text>'
          f'{marks}</svg>')


SHOW_PAPERWORK = False


SHOW_TIMING = False


