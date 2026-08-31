"""The card itself: what is drawn, in what order."""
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
from features.analytics.workspace.fleet import (MONTHS, _columns, _fleet,
    _months, _when, _wire)
from features.analytics.workspace.common import (_asof, _html, _read,
    _shown)
from features.analytics.workspace.controls import (_busy_bar, _filters,
    _head, _shortfalls, _source, _troubles, _underserved)
from features.analytics.workspace.panels import (_disclosures)
from features.analytics.workspace.strip import (_jobs_owed, _strip)
from features.analytics.workspace.rail import (_rail)


def draw(state: dict):
    """The whole workspace, in a frame that does not move."""
    state.setdefault('ws_days', 0)
    state.setdefault('ws_job', None)
    state.setdefault('ws_soon', questions.SOON.days)
    state.setdefault('ws_view', 'rack')
    state.setdefault('ws_sort', 'joint')

    _wire(state)
    asof = _asof(state)
    placed = _read(state, asof) if state.get('rigs') else []
    state['ws_items'] = []
    state['ws_jobs'] = _jobs_owed(state, asof) if placed else {}
    shown = _shown(state, placed, asof) if placed else []

    with ui.element('div').classes('ws-card'):
        _head(state, placed)
        if not state.get('rigs'):
            _skeleton(state)
            return
        _busy_bar(state)
        _troubles(state)
        _underserved(state)
        _source(state, placed)
        _shortfalls(state)
        _strip(state, placed, shown)
        _filters(state, shown)
        with ui.element('div').classes('ws-main'):
            with ui.element('div').classes('ws-left'):
                _disclosures(state, placed)
                _when(state, shown, asof)
                _fleet(state, shown, placed, asof)
            with ui.element('div').classes('ws-rail'):
                with ui.element('div').classes('ws-rail-inner'):
                    _rail(state, shown, asof)


def _skeleton(state: dict):
    """
    The dashboard before it has anything to show, at its full size.

    Not a notice in an empty box. A card that draws its header and then stops
    reads as one that failed halfway through loading, and the eye goes looking
    for what went wrong. Drawn out in full and greyed, it reads as a dashboard
    waiting for its data -- and it says where every part of the answer will
    appear, which is worth something before the first read.
    """
    with ui.element('div').classes('ws-source'):
        ui.label('No rigs read yet').classes('ws-source-words')

    with ui.element('div').classes('ws-strip ws-strip-skel'):
        for _ in range(4):
            with ui.element('div').classes('ws-stage ws-skel-stage'):
                _bar(34, 22)
                _bar(96, 10)

    with ui.element('div').classes('ws-filters'):
        with ui.element('div').classes('ws-filter-left'):
            ui.label('Condition').classes('ws-eyebrow')
            for _ in range(5):
                _bar(38, 22)
        with ui.element('div').classes('ws-filter-right'):
            _bar(112, 24)
            _bar(148, 24)
            _bar(96, 24)

    with ui.element('div').classes('ws-main'):
        with ui.element('div').classes('ws-left'):
            with ui.element('div').classes('ws-discs'):
                with ui.element('div').classes('ws-disc-row'):
                    for width in (168, 132, 164):
                        _bar(width, 26)
            _skeleton_when(state)
            _skeleton_fleet(state)
        with ui.element('div').classes('ws-rail'):
            with ui.element('div').classes('ws-rail-inner'):
                _skeleton_rail()


def _skeleton_when(state: dict):
    """The timeline, ruled and labelled, with nothing in it yet."""
    asof = _asof(state)
    with ui.element('div').classes('ws-when'):
        with ui.element('div').classes('ws-when-head'):
            with ui.element('div'):
                _html('<h2 class="ws-h2">When each joint next needs '
                      'something</h2>')
                ui.label('nothing read yet').classes('ws-when-note')
            with ui.element('div').classes('ws-asof'):
                _bar(150, 20)
        _bar(None, 4, 'ws-skel-track')
        _months(state, asof)
        for _ in range(3):
            with ui.element('div').classes('ws-grid ws-lane').style(
                    _columns(state)):
                _bar(72, 12)
                for _ in range(MONTHS + 1):
                    ui.element('div').classes('ws-cell-lane')


def _skeleton_fleet(state: dict):
    """Where the fleet will be, and the one thing to do to fill it."""
    with ui.element('div').classes('ws-fleet'):
        with ui.element('div').classes('ws-fleet-head'):
            _html('<h2 class="ws-h2">The fleet</h2>')
            ui.label('nothing read yet').classes('ws-fleet-count')
        with ui.element('div').classes('ws-fleet-body'):
            with ui.element('div').classes('ws-unread'):
                ui.label('Nothing read yet').classes('ws-unread-head')
                ui.label('Pick the rigs above and press Read. Merit is asked '
                         'once per rig, and everything on this page is drawn '
                         'from what comes back.').classes('ws-unread-words')
                note = state.get('note')
                if note is not None and getattr(note, 'text', ''):
                    ui.label(note.text).classes('ws-unread-note')
            with ui.element('div').classes('ws-shelf-body ws-skel-rack'):
                for _ in range(28):
                    ui.element('div').classes('ws-skel-jt')


def _skeleton_rail():
    """The rail, showing the shape of what a picked joint will say."""
    with ui.element('div').classes('ws-summary'):
        ui.label('The fleet, as filtered').classes('ws-eyebrow')
        with ui.element('div').classes('ws-summary-count'):
            _bar(56, 28)
    with ui.element('div').classes('ws-summary-rows'):
        for width in (74, 132, 148, 108):
            with ui.element('div').classes('ws-summary-row'):
                _bar(width, 12)
                _bar(24, 12)


def _bar(width, height, extra: str = ''):
    """One grey placeholder. `width` of None fills whatever holds it."""
    style = f'height: {height}px;' + ('' if width is None
                                      else f' width: {width}px;')
    ui.element('div').classes(f'ws-skel {extra}'.strip()).style(style)


