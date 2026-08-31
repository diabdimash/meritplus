"""
The side rail: what the filters add up to, or the one joint somebody picked.

Never both and never empty, so the column earns its width either way. With a
joint picked it fetches what the drawing needs -- length, buoyancy, the
readings -- because none of that is on the riser row.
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
from features.analytics.workspace.common import (_again, _grade_badge,
    _grade_face, _html, _name_of, _owed, _soon, _state_word)
from features.analytics.workspace.strip import (_job_key, _job_words)


def _rail(state: dict, shown, asof: datetime):
    """
    Either what the filters add up to, or the joint somebody has picked.

    Never both, and never empty: with nothing picked this is the summary that
    the filters are changing, so the column earns its width either way.
    """
    found = _picked(state, shown)
    if found is None:
        _fleet_summary(state, shown, asof)
    else:
        _learn_about(state, found.joint.riser_id)
        _picked_joint(state, found, asof)


def _learn_about(state: dict, riser_id: str):
    """
    Fetch what the drawing needs about this joint, if it is not already held.

    The flange reads a length, a buoyancy and an assessment, and none of
    those are on the riser row -- they are a request each. That fetch used to
    hang off the rack's own click, so a joint reached any other way arrived
    with no line conditions and no remaining life: the table, the timeline
    and the rail's own work list all set the joint and none of them asked
    Merit anything.

    Asked here, where the joint is drawn, so every way of picking one gets
    the same answer. Both fetches keep their own caches and return whether
    anything changed, so a joint looked at twice costs one request.
    """
    if not riser_id or state.get('ws_learning') == riser_id:
        return
    known = state.get('proto_shapes') or {}
    if riser_id in known and riser_id in (state.get('proto_assess') or {}):
        return
    state['ws_learning'] = riser_id

    async def learn():
        try:
            changed = await learn_shape(state, riser_id)
            if await fetch_assessment(state, riser_id):
                changed = True
        except Exception as exc:
            logger.error(f"Could not read {riser_id}: {exc}")
            changed = False
        finally:
            state['ws_learning'] = None
        if changed and state.get('ws_picked') == riser_id:
            _again(state)

    background_tasks.create(learn())


def _picked(state: dict, shown):
    wanted = state.get('ws_picked')
    if not wanted:
        return None
    for one in shown:
        if one.joint.riser_id == wanted:
            return one
    return None


def _fleet_summary(state: dict, shown, asof: datetime):
    # The same horizon the strip splits its jobs on. It said "within 30 days"
    # while the strip counted sixty, so two numbers on one screen disagreed
    # about what soon meant and neither said which it was using.
    horizon = _soon(state)
    worst = _worst_shown(state)

    late = sum(1 for one in shown if one.joint.next_inspection is not None
               and one.joint.next_inspection < asof)
    soon = sum(1 for one in shown if one.joint.next_inspection is not None
               and 0 <= (one.joint.next_inspection - asof).days <= horizon)
    bad = sum(1 for one in shown
              if (one.joint.condition or 0) >= worst)
    unfit = sum(1 for one in shown
                if not getattr(one.joint, 'fit_to_return', True))

    with ui.element('div').classes('ws-summary'):
        ui.label('The fleet, as filtered').classes('ws-eyebrow')
        with ui.element('div').classes('ws-summary-count'):
            ui.label(str(_owed(shown))).classes('ws-summary-n')
            ui.label(f'of {len(shown)} owe work').classes('ws-summary-of')
    with ui.element('div').classes('ws-summary-rows'):
        _summary_row('Overdue', late)
        _summary_row(f'Due within {horizon} days', soon)
        _condition_row(state, worst, bad)
        _summary_row('Not fit to return', unfit)
    _what_is_owed(state, shown)
    with ui.element('div').classes('ws-summary-note'):
        ui.label('Pick a joint in the rack or the table to see its record '
                 'here. Every view on this page filters the others.')


def _summary_row(label: str, value: int):
    with ui.element('div').classes('ws-summary-row'):
        ui.label(label).classes('ws-summary-k')
        ui.label(str(value)).classes('ws-summary-v')


def _worst_shown(state: dict) -> int:
    """Which condition this row counts from. Four unless somebody moved it."""
    grade = state.get('ws_worst')
    return grade if isinstance(grade, int) and 1 <= grade <= 5 else 4


def _condition_row(state: dict, worst: int, count: int):
    """
    How many joints are at a condition or worse, with the condition itself
    the control.

    "Condition 4 or worse" answered one question out of five and left the
    other four to be worked out from the inventory. The numeral is the same
    chip the filter bar uses, so a grade means one thing wherever it is
    drawn, and clicking it walks up the scale and back round to 1.
    """
    with ui.element('div').classes('ws-summary-row'):
        with ui.element('span').classes('ws-summary-k ws-summary-cond'):
            ui.label('Condition')
            chip = _html(
                f'<button class="ws-grade ws-grade-step" type="button" '
                f'style="{_grade_face(worst, False)}">{worst}</button>')
            chip.tooltip(f'{questions.condition_words(worst) or worst}'
                         f' · click for condition '
                         f'{worst + 1 if worst < 5 else 1}')
            chip.on('click', lambda: _again(
                state, ws_worst=worst + 1 if worst < 5 else 1))
            ui.label('or worse')
        ui.label(str(count)).classes('ws-summary-v')


RAIL_CAP = 8


def _what_is_owed(state: dict, shown):
    """
    The next few jobs owed, by name, most overdue first.

    This was a second copy of the strip -- the same jobs, the same counts, in
    a narrower column -- which taught nobody anything the strip had not
    already said, and clicking it did the same filtering by a different and
    less obvious route.

    A count is not a job. "Certificate expired 27" is a fact about the fleet;
    "PAR-104 · Certificate expired · 42d overdue" is something somebody can
    go and do, and it reads as work rather than as a chart. So the strip
    keeps the counting and this keeps the naming, and clicking a row here
    opens that joint rather than filtering the page behind it.
    """
    here = {one.joint.riser_id for one in shown}
    at = {one.joint.riser_id: one for one in shown}
    items = [item for item in (state.get('ws_items') or [])
             if item.riser_id in here]
    if not items:
        return

    # `todo.gather` already sorts most overdue first and puts anything
    # without a date last, so nothing without a deadline can push a joint
    # that is forty days late off the bottom of the list.
    with ui.element('div').classes('ws-owed'):
        with ui.element('div').classes('ws-owed-head'):
            ui.label('What needs doing').classes('ws-eyebrow')
            ui.label('most overdue first').classes('ws-owed-note')
        for item in items[:RAIL_CAP]:
            _owed_row(state, item, at.get(item.riser_id))
        if len(items) > RAIL_CAP:
            rest = len(items) - RAIL_CAP
            more = _html(
                f'<button class="ws-owed-more" type="button">'
                f'and {rest} more · open the full list</button>')
            more.tooltip('every job owed on the joints shown, in the table, '
                         'most urgent first')
            more.on('click', lambda: _again(
                state, ws_view='table', ws_sort='urgency', ws_picked=None))


def _owed_row(state: dict, item, one):
    """One job, on one named joint, and a way straight to it."""
    tint = todo.KIND_COLOURS.get(item.kind, palette.FAINT)
    late = item.overdue
    name = _name_of(one) if one is not None else item.label
    row = ui.element('div').classes('ws-owed-row')
    row.tooltip(f'{item.rig} · {item.detail or item.kind}'
                ' · click to open this joint')
    with row:
        _html(f'<span class="ws-dot" style="border-color:{tint}">></span>'
              .replace('>>', '>'))
        with ui.element('div').classes('ws-owed-body'):
            with ui.element('div').classes('ws-owed-line'):
                ui.label(name).classes('ws-owed-joint')
                ui.label(item.says).classes(
                    'ws-owed-when' + (' late' if late else ''))
            # The strip's wording, not the raw kind: a certificate five
            # days from lapsing said "Certificate due" here and "Certificate
            # expiring" above, which is one job under two names.
            ui.label(_job_words(_job_key(item))).classes('ws-owed-k')
    row.on('click', lambda _e=None, rid=item.riser_id: _again(
        state, ws_picked=rid))


def _stage_words(one) -> str:
    """
    Where this joint stands, saying which inspection where it is one.

    "Inspection due" is two different jobs on two different clocks -- a joint
    can owe a major while its annual is years off -- and the strip has said
    which since it started counting jobs. The rail said the bare stage, so
    the one place showing a single joint in full was the one place not
    saying what was actually owed on it.
    """
    words = stages.WORDS.get(one.stage, '')
    if one.stage not in (stages.INSPECTION_DUE, stages.INSPECTING):
        return words
    kind = todo.inspect_kind(one.joint)
    if kind == todo.INSPECT:
        return words            # the row does not say which; nor will this
    if one.stage == stages.INSPECTION_DUE:
        return kind                      # "Major inspection due", as the
                                         # strip and the work list say it
    return f"{kind.replace(' due', '')} under way"


def _picked_joint(state: dict, found, asof: datetime):
    joint = found.joint
    tint = stages.COLOURS.get(found.stage, palette.FAINT)

    with ui.element('div').classes('ws-picked'):
        with ui.element('div').classes('ws-picked-top'):
            with ui.element('div').classes('ws-picked-who'):
                with ui.element('div').classes('ws-picked-name'):
                    ui.label(f'Joint {_name_of(found)}').classes(
                        'ws-picked-joint')
                    _grade_badge(joint.condition, small=False)
                ui.label(found.rig).classes('ws-picked-rig')
            _html('<button class="ws-x big" type="button" '
                    'aria-label="Clear selection">×</button>').on(
                'click', lambda: _again(state, ws_picked=None))
        waiting = state.get('ws_learning') == joint.riser_id
        with ui.element('div').classes('ws-picked-facts'):
            for label, value in _facts(state, joint):
                with ui.element('div'):
                    ui.label(label).classes('ws-eyebrow')
                    # A dash while the answer is still on its way says the
                    # joint has no length. A bar says the page is fetching
                    # one, which is a different thing and the true one.
                    if waiting and value == '—':
                        _html('<span class="ws-skel-bit"></span>')
                    else:
                        ui.label(value).classes('ws-picked-fact')

    with ui.element('div').classes('ws-band').style(
            f'border-left-color: {tint}; background: {tint}12;'):
        with ui.element('div').classes('ws-band-top'):
            _html(f'<span class="ws-dot big" style="border-color:{tint}">'
                    f'</span>')
            ui.label(_stage_words(found)).classes(
                'ws-band-word').style(f'color: {tint};')
        ui.label(stages.MEANS.get(found.stage, '')).classes('ws-band-means')
        if not getattr(joint, 'fit_to_return', True):
            ui.label(getattr(joint, 'why_unfit', '')
                     or 'Not fit to return to service').classes('ws-band-unfit')

    # The detailed icon, as variant D draws it -- one picture, four reads.
    # `big_flange` draws the Worst/Box/Pin/Life switch itself, so adding one
    # here put two of them on the rail, one above the other.
    with ui.element('div').classes('ws-shape'):
        big_flange(state, found)

    _sheet(state, joint)
    _records(state, joint)


def _facts(state: dict, joint):
    length = (state.get('proto_shapes') or {}).get(
        joint.riser_id, {}).get('length')
    return (
        ('Length', f'{length:g} ft' if length else '—'),
        ('Buoyancy', 'Pup, slick' if is_pup(state, joint) else 'Buoyant'),
        ('State', _state_word(joint)),
    )


def _sheet(state: dict, joint):
    """
    The joint's own facts, the five variant D shows and no more. Remaining
    life was a sixth here and is not one there -- it belongs to a line rather
    than to the joint, and the drawing above already says it per line.
    """
    rows = (
        ('Serial', joint.serial or '-', '', True),
        ('Certificate', date(joint.expires), '', True),
        ('Next due', date(joint.next_inspection),
         getattr(joint, 'due_words', '') or '', True),
        ('Last major', date(getattr(joint, 'last_major', None)), '', True),
        ('Last annual', date(getattr(joint, 'last_annual', None)), '', True),
    )
    with ui.element('div').classes('ws-sheet'):
        for label, value, note, mono in rows:
            with ui.element('div').classes('ws-sheet-row'):
                ui.label(label).classes('ws-sheet-k')
                with ui.element('span').classes('ws-sheet-vs'):
                    if note:
                        ui.label(note).classes('ws-sheet-note')
                    ui.label(str(value)).classes(
                        'ws-sheet-v' + ('' if mono else ' quiet'))


def _records(state: dict, joint):
    """
    Every inspection and assessment on this joint, newest first.

    Clicking one opens the record window that is already finished, so the two
    halves of the tool are the same tool.
    """
    held = [record for record in (state.get('records') or [])
            if record.riser_id == joint.riser_id]
    groups = (('Inspections', workflow.INSPECTIONS),
              ('Assessments', workflow.ASSESSMENTS))
    for title, kind in groups:
        mine = sorted([r for r in held if r.kind == kind],
                      key=lambda r: r.started or datetime.min, reverse=True)
        if not mine:
            continue
        with ui.element('div').classes('ws-records'):
            with ui.element('div').classes('ws-records-head'):
                ui.label(title).classes('ws-eyebrow')
                ui.label(str(len(mine))).classes('ws-records-n')
            for record in mine:
                _record(state, record)


def _record(state: dict, record):
    said = str(record.state or '').upper()
    tint = (palette.CONDITION[5] if said == 'REJECTED'
            else palette.condition(3) if said in ('PENDING', 'DRAFT', 'NEW')
            else palette.condition(1))
    row = ui.element('div').classes('ws-rec').style(
        f'border-left-color: {tint};')
    with row:
        with ui.element('span').classes('ws-rec-what'):
            ui.label(record.type_name or 'Record').classes('ws-rec-kind')
            ui.label(record.raised_by or '—').classes('ws-rec-who')
        with ui.element('span').classes('ws-rec-when'):
            ui.label(said.title()).classes('ws-rec-state').style(
                f'color: {tint};')
            ui.label(date(record.started)).classes('ws-rec-date')

    async def open_it(_event=None):
        await show_record(state, record)

    row.on('click', open_it)


