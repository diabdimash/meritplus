"""
The strip of counts along the top: one segment per job owed.

It counts jobs, not joints. A joint owing a certificate and an assessment owes
two things and appears under both, so the segments add up to more than the
fleet -- said on the line beside them so it is a fact rather than a puzzle.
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
from features.analytics.workspace.common import (NOTHING, _again, _html,
    _rigs_shown, _soon)


LATE, SOON = 'late', 'soon'

JOB_WORDS = {
    LATE: {todo.MAJOR: 'Major inspection due',
           todo.ANNUAL: 'Annual inspection due',
           todo.INSPECT: 'Inspection due',
           todo.RENEW: 'Certificate expired'},
    SOON: {todo.MAJOR: 'Major inspection soon',
           todo.ANNUAL: 'Annual inspection soon',
           todo.INSPECT: 'Inspection soon',
           todo.RENEW: 'Certificate expiring'},
}

SPLIT = tuple(todo.INSPECTIONS) + (todo.RENEW,)

def _job_key(item) -> str:
    """
    Which segment one owed job belongs in.

    `todo` says which half, rather than this reading it off the day count.
    The two disagree on the joints that matter most: a joint that cannot go
    back to service is owed an inspection today whatever its nominal next
    date says, and three of those -- condition 5, next inspection months out
    -- were being counted as "soon".
    """
    if item.kind in SPLIT:
        return f'{item.kind}|{LATE if item.overdue else SOON}'
    return item.kind


def _job_words(key: str) -> str:
    if '|' in key:
        kind, when = key.split('|', 1)
        return JOB_WORDS.get(when, {}).get(kind, kind)
    return key


def _job_colour(key: str) -> str:
    return todo.KIND_COLOURS.get(key.split('|')[0], palette.FAINT)


def _job_order():
    """The order the jobs are worked, each dated kind past its date first."""
    out = []
    for kind in (todo.RENEW, todo.MAJOR, todo.ANNUAL, todo.INSPECT):
        out += [f'{kind}|{LATE}', f'{kind}|{SOON}']
    return out + [todo.ASSESS, todo.FINISH]


def _jobs_owed(state: dict, asof: datetime):
    """
    Every job owed, and which joints owe it.

    Read from `todo`, which is where this page decides what is owed, so the
    strip, the rail's list and the fleet cannot disagree about what a job is.
    """
    items = todo.gather(_rigs_shown(state), state.get('records') or [],
                        asof, soon=_soon(state))
    state['ws_items'] = items
    owed = {}
    for item in items:
        owed.setdefault(_job_key(item), set()).add(item.riser_id)
    return owed


def _strip(state: dict, placed, shown):
    """
    One segment per job owed, and how many joints owe that job.

    A segment with nothing in it is not an action, so it is not drawn.
    Clicking one keeps the joints owing it -- so the number on a segment and
    the number of rows it opens are the same number by construction. They
    were two different questions before, which is how a count of one opened
    a list of three.
    """
    owed = state.get('ws_jobs') or {}
    here = {one.joint.riser_id for one in shown}
    everyone = {one.joint.riser_id for one in placed}
    picked = state.get('ws_job')

    owing = {rid for ids in owed.values() for rid in ids}
    settled = len((everyone - owing) & here)

    drawn = [(key, len(owed[key] & here)) for key in _job_order()
             if owed.get(key)]
    if not drawn and not settled:
        return

    # Auto-fit rather than one column per segment. Splitting the dated kinds
    # in two took the strip from six segments to as many as ten, and a fixed
    # division of a fixed width turns "Annual inspection soon" into an
    # ellipsis. A second row is cheaper than a label nobody can read.
    with ui.element('div').classes('ws-strip'):
        for key, count in drawn:
            _segment(state, key, count, picked == key)
        _segment(state, NOTHING, settled, picked == NOTHING, quiet=True)


def _segment(state: dict, key: str, count: int, on: bool, quiet: bool = False):
    # Nought is not a way in. There is nothing behind it, and a segment that
    # looks live and opens an empty list is worse than one that does not look
    # live -- the same rule the Merit figures beside it already follow.
    live = count > 0
    tint = _job_colour(key)
    words = 'Settled, nothing owed' if quiet else _job_words(key)
    classes = ('ws-stage' + (' on' if on else '') + (' quiet' if quiet else '')
               + ('' if live else ' flat'))
    seg = ui.element('div').classes(classes).style(
        f'border-top-color: {tint if not quiet else "var(--line)"};')
    seg.tooltip(f'{words}' + (
        ' · nothing here' if not live else
        ' · showing only these' if on else
        ' · click to keep only these joints'))
    with seg:
        ui.label(str(count)).classes('ws-stage-count')
        with ui.element('span').classes('ws-stage-name'):
            if not quiet:
                _html(f'<span class="ws-dot" style="border-color:{tint}">'
                      f'</span>')
            ui.label(words).classes('ws-stage-label')

    if live:
        seg.on('click', lambda: _again(state, ws_job=None if on else key,
                                       ws_only=None, ws_only_words=None,
                                       ws_picked=None))


