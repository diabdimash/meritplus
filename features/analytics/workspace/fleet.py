"""
The fleet: as a rack of joints, as a table, and as a timeline of months.

Three readings of one set of joints, and every one of them filters the others.
The table is emitted as a single piece of markup with one delegated handler,
because six hundred rows each carrying its own is how a page gets slow.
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
from features.analytics import (
    merit, questions, reconcile, stages, todo, workflow)
from ui import palette
from features.analytics.joint_icon import (AUX_LINES, big_flange, flange, ring)
from features.analytics.record_view import show_record
from features.analytics.riser_facts import (buoyant, date, fetch_assessment,
                                            is_pup, learn_shape, life_source)
from features.analytics.workspace.common import (FAR, _WIRING, _again,
    _any_filter, _asof, _badge_html, _days_html, _html, _long,
    _month_index, _month_start, _name_of, _naturally, _owed, _rigs_shown,
    _type_of)
from features.analytics.workspace.controls import (_merit_date, _reset,
    _set_soon)


BACK, ON = 360, 720

MONTHS = 18

LANE_CAP = 6

JUMPS = (('−1 yr', -360), ('−1 qtr', -90), ('Today', 0),
         ('+1 qtr', 90), ('+6 mo', 180), ('+1 yr', 360))

def _when(state: dict, shown, asof: datetime):
    """
    A lane per rig, a column per month, and the fleet's own date at the top.

    The as-at date is a control, not a caption: moving it re-places every
    joint, because "overdue" is a question about a moment and the moment is
    usually not today. Somebody planning a yard slot in March needs to see
    March's fleet, not August's.
    """
    with ui.element('div').classes('ws-when'):
        with ui.element('div').classes('ws-when-head'):
            with ui.element('div'):
                _html('<h2 class="ws-h2">When each joint next needs '
                        'something</h2>')
                ui.label(_brush_words(state, asof)).classes('ws-when-note')
            with ui.element('div').classes('ws-asof'):
                with ui.element('span').classes('ws-asof-when'):
                    ui.label('Fleet as at').classes('ws-eyebrow')
                    ui.label(_long(asof)).classes('ws-asof-date')
                    ui.label(_offset_words(state)).classes('ws-asof-off')
                with ui.element('span').classes('ws-tabs'):
                    for label, days in JUMPS:
                        _jump(state, label, days)

        _slider(state)
        _months(state, asof)
        _lanes(state, shown, asof)


def _offset_words(state: dict) -> str:
    days = int(state.get('ws_days') or 0)
    if days == 0:
        return 'today'
    return ('+' if days > 0 else '−') + f'{abs(days)} days'


def _brush_words(state: dict, asof: datetime) -> str:
    within = state.get('ws_within')
    if within is not None:
        return f'due within {within} days · reset to clear'
    month = state.get('ws_month')
    if month is None:
        return 'click a month to keep only those joints'
    if month == -1:
        return 'overdue only · click it again to clear'
    when = _month_start(asof, month)
    return f'{when.strftime("%b")} only · click it again to clear'


def _jump(state: dict, label: str, days: int):
    on = int(state.get('ws_days') or 0) == days
    tab = _html(f'<button class="ws-tab{" on" if on else ""}" '
                  f'type="button">{label}</button>')
    tab.on('click', lambda: _again(state, ws_days=days, ws_picked=None))


def _slider(state: dict):
    """
    The as-at date, drawn as a track rather than as a Quasar slider.

    Quasar's own slider brings its own thumb, its own colours and a label that
    fights the one above it. A range input styled here is one element, and the
    fill is a gradient so the track shows how far along it sits.
    """
    days = int(state.get('ws_days') or 0)
    at = (days + BACK) / (BACK + ON) * 100

    holder = ui.element('div').classes('ws-slide')
    with holder:
        _html(
            f'<input class="ws-range" type="range" min="{-BACK}" max="{ON}" '
            f'step="15" value="{days}" aria-label="Fleet as at" '
            f'style="background: linear-gradient(to right, var(--accent) 0 '
            f'{at:.2f}%, var(--line) {at:.2f}% 100%) center/100% 4px '
            f'no-repeat;">')
        with ui.element('div').classes('ws-scale'):
            for label, mark in (('−1 yr', -360), ('today', 0),
                                ('+1 yr', 360), ('+2 yr', 720)):
                left = (mark + BACK) / (BACK + ON) * 100
                on = days == mark
                _html(f'<span class="ws-scale-tick{" on" if on else ""}" '
                        f'style="left:{left:.1f}%"></span>'
                        f'<span class="ws-scale-word{" on" if on else ""}" '
                        f'style="left:{left:.1f}%">{label}</span>')



def _slide(state: dict, raw):
    """Whatever the range input last reported, clamped to its own limits."""
    try:
        days = int(float(raw))
    except (TypeError, ValueError):
        return
    _again(state, ws_days=max(-BACK, min(ON, days)), ws_picked=None)


def _columns(state: dict) -> str:
    """
    The month columns, with the opened one given room.

    Grown sideways as well as downwards: a month with sixty joints in it
    opened into a tall thin stack that pushed every lane below it down the
    page. Widened, it opens into a block that reads as one month.
    """
    opened = state.get('ws_open')
    at = opened[1] if isinstance(opened, (list, tuple)) else None
    parts = []
    for index in range(MONTHS):
        parts.append('minmax(0, 3.2fr)' if index == at else 'minmax(0, 1fr)')
    return ('grid-template-columns: minmax(0, 96px) '
            + ('3.2fr' if at == -1 else '58px') + ' ' + ' '.join(parts) + ';')


def _months(state: dict, asof: datetime):
    month = state.get('ws_month')
    with ui.element('div').classes('ws-grid ws-months').style(_columns(state)):
        ui.element('span')
        over = _html(
            f'<button class="ws-tick over{" on" if month == -1 else ""}" '
            f'type="button">overdue</button>')
        over.on('click', lambda: _again(
            state, ws_month=None if month == -1 else -1, ws_picked=None))
        for index in range(MONTHS):
            _month_tick(state, asof, index, month)


def _month_tick(state: dict, asof: datetime, index: int, month):
    when = _month_start(asof, index)
    on = month == index
    tick = _html(
        f'<button class="ws-tick{" on" if on else ""}'
        f'{" year" if when.month == 1 else ""}" type="button">'
        f'{when.strftime("%b")}</button>')
    tick.tooltip(when.strftime('%B %Y'))
    tick.on('click', lambda: _again(
        state, ws_month=None if on else index, ws_picked=None))


def _lanes(state: dict, shown, asof: datetime):
    """One row per rig. A joint is a pip in the month its work falls due."""
    for rig in _rigs_shown(state):
        mine = [one for one in shown if one.rig == rig.name]
        with ui.element('div').classes('ws-grid ws-lane').style(_columns(state)):
            ui.label(rig.name).classes('ws-lane-rig')
            for index in range(-1, MONTHS):
                _lane_cell(state, mine, asof, index, rig.name)


def _lane_cell(state: dict, mine, asof: datetime, index: int, rig=''):
    here = []
    for one in mine:
        due = one.joint.next_inspection
        if due is None:
            continue
        late = due < asof
        if index == -1:
            if late:
                here.append(one)
        elif not late and _month_index(due, asof) == index:
            here.append(one)

    picked = state.get('ws_month')
    opened = state.get('ws_open') == [rig, index]
    classes = 'ws-cell-lane' + (' first' if index == -1 else '')
    classes += ' on' if picked == index else ''
    classes += ' open' if opened else ''
    with ui.element('div').classes(classes):
        for one in (here if opened else here[:LANE_CAP]):
            _pip(state, one)
        if len(here) > LANE_CAP:
            more = _html(
                f'<button class="ws-more{" open" if opened else ""}" '
                f'type="button">'
                f'{"close" if opened else f"+{len(here) - LANE_CAP}"}'
                f'</button>')
            more.on('click', lambda: _again(
                state, ws_open=None if opened else [rig, index]))


def _pip(state: dict, one):
    tint = stages.COLOURS.get(one.stage, palette.FAINT)
    on = state.get('ws_picked') == one.joint.riser_id
    grade = one.joint.condition
    pip = _html(f'<button class="ws-pip{" on" if on else ""}" '
                  f'type="button" style="background:{tint}">'
                  f'{grade if grade is not None else ""}</button>')
    pip.tooltip(f'{_name_of(one)} · {stages.WORDS.get(one.stage, "")}'
                f' · condition {grade} · {date(one.joint.next_inspection)}')
    pip.on('click', lambda: _again(state, ws_picked=one.joint.riser_id))


def _fleet(state: dict, shown, placed, asof: datetime):
    view = state.get('ws_view')
    with ui.element('div').classes('ws-fleet'):
        with ui.element('div').classes('ws-fleet-head'):
            _html('<h2 class="ws-h2">'
                    + ('Joints, soonest work first' if view == 'table'
                       else 'The fleet as a rack') + '</h2>')
            _only_chip(state)
            ui.label(_fleet_words(state, shown, placed)).classes(
                'ws-fleet-count')
        with ui.element('div').classes('ws-fleet-body'):
            if not shown:
                _nothing(state)
            elif view == 'table':
                _table(state, shown, asof)
            else:
                _rack(state, shown)


def _fleet_words(state: dict, shown, placed) -> str:
    """
    How many joints, and how many jobs they owe between them.

    Both units said once, here, because the strip counts jobs and the fleet
    counts joints and the two will never match. Leaving that to be worked out
    is what makes a bigger number above a smaller one look like a fault.
    """
    owed = state.get('ws_jobs') or {}
    here = {one.joint.riser_id for one in shown}
    jobs = sum(len(ids & here) for ids in owed.values())
    words = f'{len(shown)} of {len(placed)} joints'
    if jobs:
        words += f' · {jobs} job{"s" if jobs != 1 else ""} owed'
    return words + (' · filtered' if _any_filter(state) else '')


def _only_chip(state: dict):
    """
    Which of Merit's figures the fleet is showing, and a way to stop.

    Opened from the numbers panel there was nothing on screen saying the
    fleet had been narrowed to one figure, and nothing to click to widen it
    again -- only a `reset` in another bar that clears six other things too.
    """
    said = state.get('ws_only_words')
    if not said:
        return
    with ui.element('span').classes('ws-cell-chip'):
        ui.label(said)
        _html('<button class="ws-x" type="button" '
              'aria-label="Show the whole fleet again">×</button>').on(
            'click', lambda: _again(state, ws_only=None, ws_only_words=None,
                                    ws_picked=None))


def _nothing(state: dict):
    with ui.element('div').classes('ws-nothing'):
        ui.label('Nothing matches').classes('ws-nothing-head')
        ui.label('Widen the month window, turn a stage back on, or clear the '
                 'condition filter.').classes('ws-nothing-words')
        _html('<button class="ws-btn go" type="button">Clear all filters'
                '</button>').on('click', lambda: _reset(state))


COLUMNS = {
    'j': ('Joint', lambda one, asof: _naturally(_name_of(one))),
    'r': ('Rig', lambda one, asof: (str(one.rig).lower(),
                                    _naturally(_name_of(one)))),
    'c': ('Condition', lambda one, asof: (one.joint.condition is None,
                                          one.joint.condition or 0)),
    'w': ('Waiting on', lambda one, asof: (stages.ORDER.index(one.stage)
                                           if one.stage in stages.ORDER
                                           else len(stages.ORDER))),
    'd': ('Next due', lambda one, asof: one.joint.next_inspection or FAR),
    't': ('Type', lambda one, asof: str(_type_of(one.joint)).lower()),
    'o': ('Due in', lambda one, asof: (
        FAR if one.joint.next_inspection is None
        else one.joint.next_inspection)),
}


def _sort_by(state: dict):
    """Which column is sorting the table, and which way."""
    key = state.get('ws_sort_col')
    return (key if key in COLUMNS else None,
            state.get('ws_sort_dir') == 'down')


def _sort_click(state: dict, key: str):
    """
    Sort by this column, or turn it round if it is already sorting.

    Three states rather than two: a third click puts the table back to the
    order it had before anybody sorted it. Otherwise the only way out of a
    sort is to remember which column was the original one.
    """
    now, down = _sort_by(state)
    if now != key:
        _again(state, ws_sort_col=key, ws_sort_dir='up', ws_picked=None)
    elif not down:
        _again(state, ws_sort_dir='down', ws_picked=None)
    else:
        _again(state, ws_sort_col=None, ws_sort_dir=None, ws_picked=None)


def _ordered(state: dict, shown, asof: datetime):
    key, down = _sort_by(state)
    if key:
        held = COLUMNS[key][1]
        return sorted(shown, key=lambda one: held(one, asof), reverse=down)
    if state.get('ws_sort') == 'urgency':
        far = datetime.max
        return sorted(shown, key=lambda one: (
            one.joint.next_inspection or far,
            stages.ORDER.index(one.stage)))
    return sorted(shown, key=lambda one: _naturally(_name_of(one)))


def _table(state: dict, shown, asof: datetime):
    """
    Every joint on one line, as one piece of markup.

    Emitted whole rather than built element by element. NiceGUI wraps each
    child in a div of its own, and a div between a `table` and its `tr` is
    markup the browser throws away -- the first version of this rendered a
    table with no rows in it and no error anywhere. Clicks are caught by one
    delegated handler instead of six hundred, which is also what keeps a
    fleet-sized table quick.
    """
    rows = _ordered(state, shown, asof)
    body = (_grouped_html(state, rows, asof) if state.get('ws_group')
            else ''.join(_row_html(state, one, asof) for one in rows))
    _html(
        f'<table class="ws-table"><thead><tr>{_headings(state)}</tr></thead>'
        f'<tbody>{body}</tbody></table>').classes('w-full')


ARROWS = {'up': '↑', 'down': '↓'}


def _headings(state: dict) -> str:
    """
    The seven column headings, each a way to sort by it.

    Buttons rather than bare cells, so a keyboard reaches them and a screen
    reader is told what they do. Clicks come back through the one delegated
    handler the rows already use.
    """
    key, down = _sort_by(state)
    out = []
    for name, (words, _how) in COLUMNS.items():
        on = key == name
        # The arrow is drawn only where there is one. An empty span still
        # takes its gap and its width, so every unsorted heading sat a few
        # pixels left of the centre it was meant to be on.
        arrow = (f'<span class="ws-sort-arrow">'
                 f'{ARROWS["down" if down else "up"]}</span>' if on else '')
        out.append(
            f'<th class="{name}{" on" if on else ""}">'
            f'<button class="ws-sort" type="button" data-sort="{name}" '
            f'aria-label="Sort by {html.escape(words)}">'
            f'{html.escape(words)}{arrow}</button></th>')
    return ''.join(out)


def _grouped_html(state: dict, rows, asof: datetime) -> str:
    out = []
    for rig in _rigs_shown(state):
        mine = [one for one in rows if one.rig == rig.name]
        if not mine:
            continue
        out.append(
            f'<tr class="ws-group"><td colspan="7">'
            f'<span class="ws-group-rig">{html.escape(rig.name)}</span>'
            f'<span class="ws-group-note">{len(mine)} joints · '
            f'{_owed(mine)} owe something</span></td></tr>')
        out.extend(_row_html(state, one, asof) for one in mine)
    return ''.join(out)


def _row_html(state: dict, one, asof: datetime) -> str:
    joint = one.joint
    on = state.get('ws_picked') == joint.riser_id
    due = joint.next_inspection
    days = None if due is None else (due - asof).days
    tint = stages.COLOURS.get(one.stage, palette.FAINT)
    return (
        f'<tr class="ws-row{" on" if on else ""}" '
        f'data-riser="{html.escape(str(joint.riser_id))}">'
        f'<td class="j">{html.escape(_name_of(one))}</td>'
        f'<td class="r">{html.escape(str(one.rig))}</td>'
        f'<td class="c">{_badge_html(joint.condition)}</td>'
        f'<td class="w"><span class="ws-dot" style="border-color:{tint}">'
        f'</span>{html.escape(stages.WORDS.get(one.stage, ""))}</td>'
        f'<td class="d">{date(due)}</td>'
        f'<td class="t">{html.escape(_type_of(joint))}</td>'
        f'<td class="o">{_days_html(days)}</td></tr>')


def _wire(state: dict):
    """
    One handler for every row in the table, registered once per client.

    A redraw rebuilds the markup but the handler lives on the client, so
    registering it again each time would stack duplicates and one click would
    fire as many times as the page had been redrawn.
    """
    if state.get('ws_wired'):
        return
    state['ws_wired'] = True

    ui.on('ws_row', lambda event: _again(
        state, ws_picked=getattr(event, 'args', None)))
    # The flange carries its own click, emitting the riser id under the name
    # variant D gave it. Listened for here rather than wrapped in a second
    # handler of our own.
    async def pick(event):
        """
        Show the joint at once, then fill it in as Merit answers.

        The flange reads a length, a buoyancy and an assessment, and none of
        those are on the riser row: they are a request each. Without them
        every line on the drawing was blank and every reading said nothing,
        which looked like a broken picture rather than one still arriving.
        """
        riser_id = getattr(event, 'args', None)
        _again(state, ws_picked=riser_id)
        if riser_id and await learn_shape(state, riser_id):
            _again(state)
        if riser_id and await fetch_assessment(state, riser_id):
            _again(state)

    ui.on('proto_pick', pick)

    async def part_clicked(event):
        await _open_part(state, getattr(event, 'args', None))

    ui.on('proto_part', part_clicked)
    ui.on('ws_asof', lambda event: _slide(state, getattr(event, 'args', None)))
    ui.on('ws_soon', lambda event: _set_soon(state,
                                             getattr(event, 'args', None)))
    ui.on('ws_sort_col',
          lambda event: _sort_click(state, str(getattr(event, 'args', ''))))
    ui.on('ws_merit_date',
          lambda event: _merit_date(state, getattr(event, 'args', None)))
    ui.on('ws_shut_menu', lambda _event: _again(state, ws_rig_menu=False)
          if state.get('ws_rig_menu') else None)
    ui.add_head_html(_WIRING)


DONE = ('CONFIRMED', 'APPROVED', 'COMPLETE', 'COMPLETED')


def _newest(state: dict, riser_id: str, kind, finished: bool = True):
    """The most recent record of a kind on one joint."""
    found = [one for one in (state.get('records') or ())
             if one.kind == kind and one.riser_id == riser_id
             and (not finished
                  or str(one.state or '').upper() in DONE)]
    if not found and finished:
        # Nothing confirmed. The newest draft is still the only account of
        # this joint there is, and saying "nothing on file" would be wrong.
        return _newest(state, riser_id, kind, finished=False)
    return max(found, key=lambda one: one.started or datetime.min,
               default=None)


def _joint_of(state: dict, riser_id: str):
    """The joint on the rack with this riser id, or None."""
    for rig in (state.get('rigs') or ()):
        for joint in rig.joints:
            if joint.riser_id == riser_id:
                return joint
    return None


async def _open_part(state: dict, part):
    """
    Open the record behind one part of the drawing.

    Which record depends on what the drawing is showing. A condition is
    something an inspection found, so a grade opens the latest inspection at
    that component. Remaining life is something an assessment decided -- it
    is not on an inspection at all -- so the Life view opens the assessment.

    Scrolled to the component, because a joint has eight of them and
    somebody who clicked the choke line has already said which they came
    for.
    """
    riser_id = state.get('ws_picked')
    if not part or not riser_id:
        return
    side = state.get('proto_side') or 'worst'
    life = side == 'life'
    kind = workflow.ASSESSMENTS if life else workflow.INSPECTIONS
    record = _newest(state, riser_id, kind)
    if life:
        # Not necessarily the newest. A remaining life comes from the newest
        # assessment that measured one, which on a joint whose latest
        # examination scanned nothing is an earlier year's -- and opening
        # the newest showed a record with no mention of the figure that was
        # clicked.
        joint = _joint_of(state, riser_id)
        if joint is not None:
            _held, from_record = life_source(state, joint)
            if from_record is not None:
                record = from_record
    if record is None:
        ui.notify(
            f'No {"assessment" if life else "inspection"} on file for this '
            f'joint', type='warning')
        return
    # Which end the drawing was showing, so the form opens on the part
    # that was clicked rather than on the one of that name that happens to
    # come first. "Worst" names no end, and the form resolves that to the
    # end the part is worst on -- which is the reading the drawing showed.
    await show_record(state, record, part=str(part),
                      end=side if side in ('box', 'pin') else '')


def _rack(state: dict, shown):
    """
    The fleet as a rack, one shelf per rig.

    The joint is the flange from variant D rather than the drawing's circle
    of dots: it is the same object seen down the bore, and somebody who reads
    one rack reads the other.
    """
    for rig in _rigs_shown(state):
        mine = _ordered(state, [one for one in shown if one.rig == rig.name],
                        _asof(state))
        if not mine:
            continue
        with ui.element('div').classes('ws-shelf'):
            with ui.element('div').classes('ws-shelf-head'):
                ui.label(rig.name).classes('ws-shelf-rig')
                ui.label(f'{len(mine)} joints · {_owed(mine)} owe something'
                         ).classes('ws-shelf-note')
            with ui.element('div').classes('ws-shelf-body'):
                for one in mine:
                    _joint(state, one)


def _joint(state: dict, one):
    """
    One joint on the shelf.

    The flange draws its own number and carries its own click, so nothing is
    added here but the selection ring. The first version put a label under it
    as well and every joint in the rack was numbered twice.
    """
    joint = one.joint
    on = state.get('ws_picked') == joint.riser_id
    with ui.element('div').classes('ws-jt' + (' on' if on else '')):
        # `selected=False`: the flange draws its own ring when told it is
        # picked, and the tile already draws one. Both, and a picked joint
        # wore two frames.
        _html(flange(one, False, pup=is_pup(state, joint),
                      buoyant=buoyant(state, joint)))


