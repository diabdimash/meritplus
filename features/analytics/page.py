"""
Analytics: what needs doing, and how the fleet is standing.

Two views of one reading, because they answer different questions and mixing
them makes both worse. Operations is for whoever plans the work -- what has
lapsed, what lapses next, and which joints those are. Fleet is what a customer
can be shown: how much of their string is in certificate, rig by rig.

Both come from one request per rig. Merit carries every riser's certificate
dates, so the whole reading is one pass and the rest is arithmetic in
questions.py, which is where the counting is tested.

Charts have the joints listed underneath them on purpose. A count tells you
there is a problem; the list tells you which joint it is, which is the part
somebody can do something about.
"""

import asyncio
from datetime import datetime
from typing import Dict, List

from nicegui import ui

from config.settings import settings
from core import session, sites
from core.logger import logger
from core import files
from features.analytics import (documents, export, questions,
                                 workflow)
from features.analytics.questions import (CERTIFICATE, CONDITION_COLOURS,
                                          DUE_WORDS, INSPECTION,
                                          STATE_COLOURS, STATE_WORDS)
from domain import catalog
from ui.controls import Segmented, group, hint, row, section
from ui.layout import app_shell, require_sign_in

#: This tool's accent, matching its card and sidebar entry.
ACCENT = '#8a4a5f'

MAX_WIDTH = 1180

OPERATIONS = 'What needs doing'
FLEET = 'Fleet standing'
CONDITION = 'State and condition'
WORKFLOW = 'Where work is stuck'
PAPERWORK = 'Paperwork'

#: How many joints the attention list shows before it stops. Long enough to be
#: a work list, short enough to still be readable.
LISTED = 60

#: Column tracks for the lists. Header and rows share one track list so they
#: cannot drift apart: written twice, they line up until somebody changes one
#: of them, and then they are wrong in a way nobody notices for a while.
DUE_COLS = ('4px minmax(0, 1.6fr) 108px minmax(0, 1.3fr) 104px 92px 92px 60px')
STUCK_COLS = ('4px 80px 92px minmax(0, 1.5fr) 100px 90px minmax(0, 1fr) 74px')
PAPER_COLS = ('4px minmax(0, 1.4fr) minmax(0, 2fr) minmax(0, 1.3fr) 56px '
              '82px 70px')


def _headings(columns: str, names, padding: str = '8px 18px'):
    """One header row on the same grid as the rows beneath it."""
    with ui.element('div').classes('sheet-head').style(
            f'--sheet-cols: {columns}; padding: {padding};'):
        for name in names:
            ui.label(name)


def create_analytics_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Analytics Dashboard',
              'What needs doing, and how the fleet is standing')

    state = {
        'rigs': [],        # questions.RigStanding, once read
        'records': [],     # workflow.Record, inspections and assessments
        'papers': [],      # documents.Document, the library
        'filters': {},     # customer / state / condition, applied everywhere
        'busy': None,
        'read_at': None,
        'owner': session.current().id,
    }

    with ui.column().classes('w-full gap-4') \
            .style(f'max-width: {MAX_WIDTH}px; margin: 0 auto;'):
        _controls(state)
        state['body'] = ui.element('div').classes('w-full')

    _draw(state)


# ------------------------------------------------------------- controls

def _controls(state: dict):
    """
    One line: which rigs, and go.

    This was a headed section, a labelled field, a hint, and three buttons, for
    a page whose whole first question is "which rigs". Everything that was not
    that has gone somewhere it belongs or gone entirely.
    """
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center gap-3 no-wrap').style(
                'padding: 12px 16px;'):
            state['sites'] = ui.select(
                options=sites.options(), multiple=True, with_input=True,
                label='Rigs') \
                .props('outlined dense hide-bottom-space use-input use-chips '
                       'options-dense') \
                .style('flex: 1; min-width: 240px;')
            state['sites'].on_value_change(lambda _: _cost(state))

            ui.button(icon='select_all', on_click=lambda: _select_all(state)) \
                .props('flat dense').style('color: var(--text-faint);') \
                .tooltip('Every rig')

            state['read'] = ui.button('Read', icon='refresh',
                                      on_click=lambda: _read(state)) \
                .props('unelevated no-caps') \
                .style(f'background: {ACCENT}; height: 34px; padding: 0 18px;')

        with ui.row().classes('w-full items-center gap-3 no-wrap').style(
                'padding: 0 16px 10px;'):
            state['cost'] = ui.label().style(
                'font-size: 0.75rem; color: var(--text-faint);')
            state['note'] = ui.label().style(
                'font-size: 0.78rem; color: var(--text-muted);')

    _cost(state)


def _chosen(state: dict) -> List[Dict]:
    wanted = set(state['sites'].value or [])
    return [site for site in sites.roster() if str(site.get('id')) in wanted]


def _select_all(state: dict):
    state['sites'].value = [str(s.get('id')) for s in sites.roster()]
    state['sites'].update()
    _cost(state)


def _cost(state: dict):
    picked = _chosen(state)
    if not picked:
        state['cost'].text = 'Nothing picked yet'
        return
    count = (questions.requests_for(picked) + workflow.requests_for(picked)
             + documents.requests_for(picked))
    rigs = 'rig' if len(picked) == 1 else 'rigs'
    state['cost'].text = f'{len(picked)} {rigs} · {count} requests to Merit'


def _read(state: dict):
    picked = _chosen(state)
    if not picked:
        state['note'].text = 'Pick at least one rig'
        return
    if state['busy']:
        return
    state['busy'] = 'reading'
    state['read'].set_enabled(False)
    state['note'].text = f'Reading {len(picked)} rigs...'
    asyncio.create_task(_run(state, picked))


async def _run(state: dict, picked: List[Dict]):
    try:
        auth = session.get_auth()

        def note(done, total, name):
            state['note'].text = f'Reading {name} ({done} of {total})'

        state['rigs'] = await asyncio.to_thread(
            questions.read_rigs, auth, picked, note)

        def workflow_note(done, total, name):
            state['note'].text = f'Reading work on {name} ({done} of {total})'

        state['records'] = await asyncio.to_thread(
            workflow.read, auth, picked, workflow_note)

        def paper_note(done, total, name):
            state['note'].text = f'Reading documents on {name} ({done} of {total})'

        state['papers'] = await asyncio.to_thread(
            documents.read, auth, picked, paper_note)

        # What has actually been inspected, which the riser row does not know:
        # it carries the date the last assessment set, so a joint inspected
        # last week reads as overdue until somebody writes the next assessment.
        state['rigs'] = questions.apply_inspections(state['rigs'],
                                                    state['records'])
        state['read_at'] = datetime.now()
        _build_filters(state)
        broken = [rig for rig in state['rigs'] if rig.error]
        joints = sum(rig.total for rig in state['rigs'])
        state['note'].text = (
            f'{joints} joints across {len(state["rigs"])} rigs'
            + (f', {len(broken)} rigs could not be read' if broken else ''))
    except Exception as exc:
        logger.error(f"Could not read the fleet: {exc}")
        state['note'].text = f'Could not read Merit: {exc}'
    finally:
        state['busy'] = None
        state['read'].set_enabled(True)
    _draw(state)


# --------------------------------------------------------- one joint

def _open_joints(state: dict, title: str, joints, kind=CERTIFICATE):
    """
    The joints behind a number.

    Every figure and every bar on this page can be opened, because a count
    tells you there is something and the list tells you what. Merit's own
    dashboard says "does not link to any page" of half its tiles.
    """
    previous = state.pop('_joints_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    now = datetime.now()
    joints = list(joints)

    with ui.dialog() as dialog, ui.card().classes('p-0').style(
            'width: 940px; max-width: 96vw;'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap').style(
                    'padding: 14px 20px; border-bottom: 1px solid var(--border);'):
                with ui.column().classes('gap-0'):
                    ui.label(title).style(
                        'font-size: 0.95rem; font-weight: 620;')
                    ui.label(f'{len(joints)} '
                             + ('joint' if len(joints) == 1 else 'joints')
                             ).style('font-size: 0.76rem; color: var(--text-muted);')
                ui.button(icon='close', on_click=dialog.close).props(
                    'flat dense size=sm').style('color: var(--text-faint);')

            if not joints:
                ui.label('Nothing here.').style(
                    'padding: 18px 20px; font-size: 0.85rem;'
                    'color: var(--text-muted);')
            else:
                with ui.element('div').classes('sheet-head').style(
                        '--sheet-cols: minmax(0,1.6fr) 110px minmax(0,1.3fr) '
                        '104px 104px 96px 64px; padding: 8px 20px;'):
                    for heading in ('Rig', 'Joint', 'Serial', 'Certificate',
                                    'Inspection', 'Condition', ''):
                        ui.label(heading)

                with ui.column().classes('w-full gap-0').style(
                        'max-height: 60vh; overflow-y: auto;'):
                    for rig_name, joint in joints:
                        _joint_row(rig_name, joint, now)

    state['_joints_dialog'] = dialog
    dialog.open()


def _joint_row(rig_name: str, joint, now: datetime):
    with ui.element('div').classes('sheet-row').style(
            '--sheet-cols: minmax(0,1.6fr) 110px minmax(0,1.3fr) 104px 104px '
            '96px 64px; padding: 7px 20px;'):
        ui.label(rig_name).classes('sheet-text').style(
            'color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(joint.label).classes('sheet-text').style('font-weight: 540;')
        ui.label(joint.serial).classes('sheet-text').style(
            'color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        _when(joint.expires, joint.certificate_state(now))
        _when(joint.next_inspection, joint.inspection_state(now))
        ui.label(joint.condition_name).classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted);')
        ui.link('Merit', settings.MERIT_RISER_URL.format(id=joint.riser_id)) \
            .props('target=_blank').style(
            f'font-size: 0.75rem; color: {ACCENT}; text-decoration: none;')


def _when(moment, standing: str):
    ui.label(moment.strftime('%d-%b-%y') if moment else '—').style(
        f'font-size: 0.77rem; color: {STATE_COLOURS[standing]};')


def _all_joints(rigs, keep=None):
    """(rig name, joint) pairs, optionally narrowed."""
    return [(rig.name, joint) for rig in rigs for joint in rig.counted()
            if keep is None or keep(joint)]


def _openable(label):
    """A figure that reads as something you can press."""
    label.style('cursor: pointer;').classes('opens')
    return label


# ------------------------------------------------------------- filters

#: How far ahead somebody plans. Anything is the default because the page is
#: read to find out what is coming, not to confirm what you already knew.
WINDOWS = {0: 'Any time', 30: 'Next 30 days', 60: 'Next 60 days',
           90: 'Next 90 days', 180: 'Next 6 months', 365: 'Next year'}


def _build_filters(state: dict):
    """
    Work out what there is to filter by, from what came back.

    Offered rather than fixed: a customer with nothing on these rigs is not
    worth a checkbox, and a filter with one option is furniture.
    """
    customers, types, states, conditions = set(), set(), set(), set()
    for rig in state['rigs']:
        for joint in rig.joints:
            if joint.account:
                customers.add(joint.account)
            if joint.inspection_type:
                types.add(joint.inspection_type)
            if joint.state is not None:
                states.add(joint.state)
            if joint.condition is not None:
                conditions.add(joint.condition)
    state['offer'] = {
        'customers': sorted(customers),
        'types': sorted(types),
        'states': sorted(states),
        'conditions': sorted(conditions),
    }


def _passes(joint, chosen: dict, now) -> bool:
    """
    Whether a joint survives the filters.

    Built around when it next needs something rather than what it is made of.
    A condition filter answers "how damaged is the fleet", which is one view's
    question; every other view is asking "what is coming and when", and the
    filters have to be able to say that.
    """
    if not joint.mentions(chosen.get('search') or ''):
        return False
    if chosen.get('customers') and joint.account not in chosen['customers']:
        return False
    if chosen.get('standing') and joint.standing(now) not in chosen['standing']:
        return False
    if not joint.within(now, chosen.get('within_days') or None):
        return False
    if chosen.get('types') and joint.inspection_type not in chosen['types']:
        return False
    if chosen.get('states') and joint.state not in chosen['states']:
        return False
    if chosen.get('conditions') and joint.condition not in chosen['conditions']:
        return False
    return True


def _rigs_shown(state: dict):
    """
    The rigs as the filters leave them.

    Filtering happens here rather than at Merit: everything was read once, so
    narrowing costs nothing and changing a filter is instant instead of another
    dozen requests.
    """
    chosen = state.get('filters') or {}
    if not any(chosen.values()):
        return state['rigs']
    now = datetime.now()
    narrowed = []
    for rig in state['rigs']:
        kept = [joint for joint in rig.joints if _passes(joint, chosen, now)]
        narrowed.append(questions.RigStanding(
            site_id=rig.site_id, name=rig.name, account=rig.account,
            joints=kept, error=rig.error))
    return narrowed


def _records_shown(state: dict):
    chosen = state.get('filters') or {}
    records = state.get('records') or []
    if not chosen.get('customers'):
        return records
    return [one for one in records if one.account in chosen['customers']]


def _filter_bar(state: dict):
    """
    Filters about the work, not the metal.

    The first version offered customer, riser state and condition, which is
    what the data happened to carry rather than what anybody asks. Nothing you
    could do with condition alone answers "what is coming in the next ninety
    days", which is the only question this page exists for.
    """
    offer = state.get('offer') or {}
    if not offer:
        return
    chosen = state.setdefault('filters', {})
    on_condition = (state.get('view') or OPERATIONS) == CONDITION

    def change(name, value):
        chosen[name] = value
        _draw(state)

    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center gap-3 no-wrap flex-wrap').style(
                'padding: 10px 16px;'):
            ui.input(placeholder='Find a joint or serial',
                     value=chosen.get('search') or '') \
                .props('outlined dense clearable') \
                .style('min-width: 210px;') \
                .on_value_change(lambda e: change('search', e.value or ''))

            ui.select(options=dict(WINDOWS),
                      value=chosen.get('within_days') or 0,
                      label='Due within') \
                .props('outlined dense options-dense') \
                .style('min-width: 150px;') \
                .on_value_change(lambda e: change('within_days', e.value or 0))

            ui.select(options={name: questions.DUE_WORDS[name]
                               for name in ('expired', 'expiring', 'valid',
                                            'unknown')},
                      multiple=True, value=chosen.get('standing') or [],
                      label='Standing') \
                .props('outlined dense options-dense use-chips') \
                .style('min-width: 180px;') \
                .on_value_change(lambda e: change('standing', e.value or []))

            if len(offer.get('types') or []) > 1:
                ui.select(options=offer['types'], multiple=True,
                          value=chosen.get('types') or [],
                          label='Inspection') \
                    .props('outlined dense options-dense use-chips') \
                    .style('min-width: 160px;') \
                    .on_value_change(lambda e: change('types', e.value or []))

            if len(offer.get('customers') or []) > 1:
                ui.select(options=offer['customers'], multiple=True,
                          value=chosen.get('customers') or [],
                          label='Customer') \
                    .props('outlined dense options-dense use-chips') \
                    .style('min-width: 170px;') \
                    .on_value_change(lambda e: change('customers', e.value or []))

            # Where the metal is the question rather than the schedule.
            if on_condition and len(offer.get('conditions') or []) > 1:
                ui.select(options={code: questions.condition_words(code)
                                   for code in offer['conditions']},
                          multiple=True, value=chosen.get('conditions') or [],
                          label='Condition') \
                    .props('outlined dense options-dense use-chips') \
                    .style('min-width: 170px;') \
                    .on_value_change(lambda e: change('conditions', e.value or []))
                if len(offer.get('states') or []) > 1:
                    ui.select(options={code: catalog.riser_state_name(code)
                                       for code in offer['states']},
                              multiple=True, value=chosen.get('states') or [],
                              label='Riser state') \
                        .props('outlined dense options-dense use-chips') \
                        .style('min-width: 170px;') \
                        .on_value_change(lambda e: change('states', e.value or []))

            ui.element('div').style('flex: 1;')

            if any(chosen.values()):
                shown = sum(len(rig.joints) for rig in _rigs_shown(state))
                held = sum(len(rig.joints) for rig in state['rigs'])
                ui.label(f'{shown} of {held} joints').style(
                    'font-size: 0.78rem; color: var(--text-muted);')
                ui.button('Clear', on_click=lambda: (chosen.clear(),
                                                     _draw(state))) \
                    .props('flat no-caps dense').style(f'color: {ACCENT};')

            ui.button('Export to Excel', icon='table_view',
                      on_click=lambda: _export(state)) \
                .props('unelevated no-caps') \
                .style('background: #1d6f42; color: white; height: 34px;'
                       'padding: 0 16px; font-weight: 540;') \
                .tooltip('Everything on screen, filters and all, as a workbook')


def _export(state: dict):
    """
    Write what is on screen to a workbook and hand it over.

    What is on screen, not everything read: an export that quietly holds more
    than the page did is worse than none, because the numbers stop agreeing
    with what somebody was just looking at.
    """
    rigs = _rigs_shown(state)
    if not rigs:
        state['note'].text = 'Nothing to export yet'
        return
    try:
        folder = settings.OUTPUTS_DIR / 'analytics'
        stamp = datetime.now().strftime('%Y%m%d_%H%M')
        out = files.reserve_unique_path(folder, f'Merit analytics {stamp}.xlsx')
        export.write(out, rigs, _records_shown(state), state.get('papers') or [],
                     state.get('filters') or {})
        ui.download.file(out, out.name)
        state['note'].text = f'Exported {out.name}'
    except Exception as exc:
        logger.error(f"Could not export: {exc}")
        state['note'].text = f'Could not write the workbook: {exc}'


# ------------------------------------------------------------- drawing

def _draw(state: dict):
    body = state.get('body')
    if body is None:
        return
    body.clear()

    with body:
        if not state['rigs']:
            _nothing_yet()
            return

        view = Segmented({OPERATIONS: OPERATIONS, WORKFLOW: WORKFLOW,
                          CONDITION: CONDITION, PAPERWORK: PAPERWORK,
                          FLEET: FLEET},
                         value=state.get('view') or OPERATIONS)

        def switch(_chosen=None):
            state['view'] = view.value
            _draw(state)

        view.on_change(switch)

        _filter_bar(state)

        chosen = state.get('view') or OPERATIONS
        if chosen == PAPERWORK:
            _paperwork(state)
            return
        if chosen == OPERATIONS:
            _operations(state)
        elif chosen == WORKFLOW:
            _workflow(state)
        elif chosen == FLEET:
            _fleet(state)
        else:
            _condition(state)


def _nothing_yet():
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center gap-2 no-wrap') \
                .style('padding: 18px;'):
            ui.icon('insights').classes('text-base') \
                .style('color: var(--text-faint);')
            ui.label('Pick the rigs to look at and read them from Merit.') \
                .style('font-size: 0.85rem; color: var(--text-muted);')


# ------------------------------------------------------------- operations

def _operations(state: dict):
    now = datetime.now()
    rigs = _rigs_shown(state)
    kind = state.get('kind') or CERTIFICATE
    wall = questions.due_wall(rigs, now=now)

    _headline(state, rigs, wall, now)
    _wall_chart(state, wall, rigs, now)

    # Which kind of work the list underneath is about. The chart shows both;
    # a list has to be one thing or the other to be worked through.
    picker = Segmented({CERTIFICATE: 'Certificates', INSPECTION: 'Inspections'},
                       value=kind)

    def switch(_chosen=None):
        state['kind'] = picker.value
        _draw(state)

    picker.on_change(switch)
    _attention(rigs, now, kind)


def _headline(state: dict, rigs, wall, now: datetime):
    """
    Two rows of figures, each saying what it counts.

    Merit's dashboard needs four footnotes to explain why its numbers do not
    reconcile, and the cause is tiles that silently count different things.
    Every figure here says "risers" and which kind of work it is about.
    """
    certificates = questions.fleet_counts(rigs, now, CERTIFICATE)
    inspections = questions.fleet_counts(rigs, now, INSPECTION)

    with ui.element('div').classes('panel w-full'):
        _headline_row('Certificates', certificates, STATE_WORDS,
                      state, rigs, CERTIFICATE, now)
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')
        _headline_row('Inspections', inspections, DUE_WORDS,
                      state, rigs, INSPECTION, now)

        with ui.row().classes('w-full items-center gap-6 no-wrap').style(
                'padding: 10px 18px; border-top: 1px solid var(--border);'):
            busiest = wall.busiest
            ui.label(f'Busiest month: {busiest} · {wall.total_in(busiest)} '
                     f'items' if busiest else 'Nothing falls due in the window'
                     ).style('font-size: 0.8rem; color: var(--text-muted);')
            left_out = questions.excluded(rigs)
            if left_out:
                ui.label('Left out: ' + ', '.join(
                    f'{count} {name}' for name, count in sorted(left_out.items()))
                    ).style('font-size: 0.78rem; color: var(--text-faint);')


def _headline_row(title: str, tally: Dict[str, int], words: Dict[str, str],
                  state: dict = None, rigs=None, kind: str = CERTIFICATE,
                  now: datetime = None):
    with ui.row().classes('w-full items-stretch no-wrap'):
        with ui.column().classes('gap-0 justify-center').style(
                'width: 128px; padding: 12px 0 12px 18px;'):
            ui.label(title).style('font-size: 0.78rem; font-weight: 620;')
            ui.label('risers').style(
                'font-size: 0.7rem; color: var(--text-faint);')
        shown = (('expired', 'expiring', 'valid', 'done', 'unknown')
                 if kind == INSPECTION else
                 ('expired', 'expiring', 'valid', 'unknown'))
        for name in shown:
            with ui.column().classes('gap-0').style(
                    'flex: 1; padding: 12px 18px;'
                    'border-left: 1px solid var(--border);'):
                figure = ui.label(str(tally.get(name, 0))).style(
                    f'font-size: 1.45rem; font-weight: 650;'
                    f'color: {STATE_COLOURS[name]};')
                ui.label(words[name]).style(
                    'font-size: 0.74rem; color: var(--text-muted);')

                if state is not None and tally.get(name):
                    _openable(figure)
                    figure.on('click', lambda _e, n=name: _open_joints(
                        state, f'{title}: {words[n].lower()}',
                        _all_joints(rigs, lambda j, n=n: (
                            j.certificate_state(now) if kind == CERTIFICATE
                            else j.inspection_state(now)) == n), kind))


def _wall_chart(state: dict, wall, rigs, now: datetime):
    """
    What lands each month: certificates expiring and inspections falling due.

    Merit draws these as two charts. They are the same planning question -- when
    does work arrive -- so they are one chart with two kinds side by side, and a
    month where both land is visible at a glance instead of by comparing two
    pictures.
    """
    with ui.element('div').classes('panel w-full'):
        ui.label('What lands when').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            if not any(any(row) for row in wall.rows.values()):
                ui.label('Nothing falls due in the next twelve months.').style(
                    'font-size: 0.82rem; color: var(--text-muted);')
            else:
                names = {CERTIFICATE: 'Certificates expiring',
                         INSPECTION: 'Inspections due'}
                colours = {CERTIFICATE: '#8a4a5f', INSPECTION: '#2c5f8a'}
                def opened(event):
                    month = event.name
                    kind = (CERTIFICATE if 'Certificates' in
                            (event.series_name or '') else INSPECTION)
                    _open_joints(
                        state, f'{event.series_name} · {month}',
                        _all_joints(rigs, lambda j, m=month, k=kind:
                                    questions.falls_in(j.due(k), m)), kind)

                ui.echart({
                    'tooltip': {'trigger': 'axis',
                                'axisPointer': {'type': 'shadow'}},
                    'legend': {'bottom': 0, 'textStyle': {'fontSize': 11}},
                    'grid': {'left': 46, 'right': 16, 'top': 20, 'bottom': 52},
                    'xAxis': {'type': 'category', 'data': wall.months,
                              'axisLabel': {'fontSize': 11}},
                    'yAxis': {'type': 'value', 'name': 'risers',
                              'nameTextStyle': {'fontSize': 11}},
                    'series': [
                        {'name': names[kind], 'type': 'bar', 'data': counts,
                         'itemStyle': {'color': colours[kind]},
                         'emphasis': {'focus': 'series'}}
                        for kind, counts in wall.rows.items()
                    ],
                }, on_point_click=opened).style('height: 300px;')
                hint('Any bar opens the joints behind it.')

            if wall.overdue_total:
                overdue = ', '.join(
                    f'{count} {"certificates" if kind == CERTIFICATE else "inspections"}'
                    for kind, count in wall.overdue.items() if count)
                hint(f'{overdue} already past, in no month above. They are at '
                     f'the top of the list below.')

            tracks = questions.certificate_tracks_inspection(rigs)
            if tracks is not None and tracks > 0.9:
                hint(f'{tracks:.0%} of joints have the certificate expiring on '
                     f'the day the next inspection falls due, so the two bars '
                     f'are mostly the same work counted twice.')

            waiting = questions.awaiting_assessment(rigs, now)
            if waiting:
                hint(f'{len(waiting)} joints have been inspected but not yet '
                     f'assessed, so nothing says when their next inspection '
                     f'is due. They are not counted as overdue; they need an '
                     f'assessment rather than an inspector.')

            kinds = questions.inspection_types(rigs)
            if kinds:
                hint('Inspections coming: ' + ', '.join(
                    f'{count} {name}' for name, count in sorted(kinds.items())))


def _attention(rigs, now: datetime, kind: str = CERTIFICATE):
    listed = questions.attention_list(rigs, now, kind)
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Certificates to renew' if kind == CERTIFICATE
                     else 'Inspections to book').classes('panel-header') \
                .style('padding: 0; border: none;')
            ui.label(f'{len(listed)} risers').style(
                'font-size: 0.76rem; color: var(--text-muted);')

        if not listed:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('check_circle').classes('text-base') \
                    .style('color: var(--positive);')
                ui.label('Nothing needs doing on these rigs.').style(
                    'font-size: 0.82rem; color: var(--text-muted);')
            return

        with ui.column().classes('w-full gap-0') \
                .style('max-height: 420px; overflow-y: auto;'):
            _headings(DUE_COLS, ('', 'Rig', 'Joint', 'Serial', 'Condition',
                                'Due', 'When', ''))
            for rig, joint in listed[:LISTED]:
                _attention_row(rig, joint, now, kind)

        if len(listed) > LISTED:
            hint(f'{len(listed) - LISTED} more not shown.')


def _attention_row(rig, joint, now: datetime, kind: str = CERTIFICATE):
    state_name = (joint.certificate_state(now) if kind == CERTIFICATE
                  else joint.inspection_state(now))
    days = joint.days_left(now, kind)
    due = joint.due(kind)
    with ui.element('div').classes('sheet-row').style(
            f'--sheet-cols: {DUE_COLS}; padding: 7px 18px;'):
        ui.element('div').style(
            f'align-self: stretch; border-radius: 2px;'
            f'background: {STATE_COLOURS[state_name]};')
        ui.label(rig.name).classes('sheet-text').style(
            'color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(joint.label).classes('sheet-text').style('font-weight: 540;')
        ui.label(joint.serial).classes('sheet-text').style(
            'color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(joint.condition_name or '').classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted);')
        ui.label(due.strftime('%d-%b-%y') if due else '—').classes('sheet-text')
        ui.label(f'{abs(days)}d ago' if days is not None and days < 0
                 else f'in {days}d' if days is not None else '') \
            .classes('sheet-text').style(
            f'font-size: 0.76rem; color: {STATE_COLOURS[state_name]};')
        ui.link('Merit', settings.MERIT_RISER_URL.format(id=joint.riser_id)) \
            .props('target=_blank').style(
            f'font-size: 0.75rem; color: {ACCENT}; text-decoration: none;')


# ------------------------------------------------------------ paperwork

def _paperwork(state: dict):
    """
    Dispositions, data books and certificates: what is on file.

    Merit shows three counts and no way through to them. Every group here opens
    into the documents behind it, newest first, which is the order somebody
    looks for one in.
    """
    now = datetime.now()
    papers = state.get('papers') or []

    if not papers:
        with ui.element('div').classes('panel w-full'):
            with ui.row().classes('w-full items-center gap-2 no-wrap').style(
                    'padding: 18px;'):
                ui.icon('folder_off').classes('text-base').style(
                    'color: var(--text-faint);')
                ui.label('No documents on these rigs.').style(
                    'font-size: 0.85rem; color: var(--text-muted);')
        return

    groups = documents.by_group(papers)
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-stretch no-wrap'):
            for group in (documents.DISPOSITIONS, documents.DATA_BOOKS,
                          documents.CERTIFICATES, documents.OTHER):
                with ui.column().classes('gap-0').style(
                        'flex: 1; padding: 14px 18px;'
                        'border-right: 1px solid var(--border);'):
                    ui.label(str(groups[group])).style(
                        f'font-size: 1.5rem; font-weight: 650;'
                        f'color: {documents.GROUP_COLOURS[group]};')
                    ui.label(documents.GROUP_WORDS[group]).style(
                        'font-size: 0.75rem; color: var(--text-muted);')
                    ui.label('documents').style(
                        'font-size: 0.68rem; color: var(--text-faint);')
            with ui.column().classes('gap-0').style('flex: 1; padding: 14px 18px;'):
                ui.label(str(documents.current_certificates(papers, now))).style(
                    'font-size: 1.5rem; font-weight: 650; color: var(--positive);')
                ui.label('Certificates in date').style(
                    'font-size: 0.75rem; color: var(--text-muted);')
                ui.label('documents, not risers').style(
                    'font-size: 0.68rem; color: var(--text-faint);')

    _paper_kinds(papers)
    _paper_list(state, papers)


def _paper_kinds(papers):
    """Each kind by its own name, which is where a mis-typed file shows up."""
    kinds = documents.by_type(papers)
    with ui.element('div').classes('panel w-full'):
        ui.label('By kind').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            ui.echart({
                'tooltip': {'trigger': 'axis',
                            'axisPointer': {'type': 'shadow'}},
                'grid': {'left': 210, 'right': 24, 'top': 10, 'bottom': 32},
                'xAxis': {'type': 'value', 'name': 'documents',
                          'nameTextStyle': {'fontSize': 11}},
                'yAxis': {'type': 'category',
                          'data': list(reversed(list(kinds))),
                          'axisLabel': {'fontSize': 10, 'width': 200,
                                        'overflow': 'truncate'}},
                'series': [{'type': 'bar',
                            'data': list(reversed(list(kinds.values()))),
                            'itemStyle': {'color': ACCENT}}],
            }).style(f'height: {max(200, 34 * len(kinds))}px;')
            if 'Re-Manufacture Data Book' in kinds:
                hint(f'{kinds["Re-Manufacture Data Book"]} filed as '
                     f'Re-Manufacture. Until recently this app filed every data '
                     f'book that way; the upload page now asks which kind.')


def _paper_list(state: dict, papers):
    group = state.get('paper_group')
    picker = Segmented(
        {'': 'Everything',
         documents.DISPOSITIONS: 'Dispositions',
         documents.DATA_BOOKS: 'Data books',
         documents.CERTIFICATES: 'Certificates'},
        value=group or '')

    def switch(_chosen=None):
        state['paper_group'] = picker.value or None
        _draw(state)

    picker.on_change(switch)

    listed = documents.recent(papers, group=group or None)
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap').style(
                'padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('On file').classes('panel-header').style(
                'padding: 0; border: none;')
            ui.label(f'{len(listed)} documents · '
                     f'{_size_of_bytes(documents.total_size(papers, group or None))}'
                     ).style('font-size: 0.76rem; color: var(--text-muted);')

        with ui.column().classes('w-full gap-0').style(
                'max-height: 420px; overflow-y: auto;'):
            _headings(PAPER_COLS, ('', 'Kind', 'Title', 'Rig', 'Rev', 'Created',
                                  'Size'))
            for one in listed[:LISTED]:
                _paper_row(one)

        if len(listed) > LISTED:
            hint(f'{len(listed) - LISTED} more not shown.')


def _paper_row(one):
    with ui.element('div').classes('sheet-row').style(
            f'--sheet-cols: {PAPER_COLS}; padding: 7px 18px;'):
        ui.element('div').style(
            f'align-self: stretch; border-radius: 2px;'
            f'background: {documents.GROUP_COLOURS[one.group]};')
        ui.label(one.type_name).classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(one.label).classes('sheet-text').style(
            'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;')
        ui.label(one.rig).classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(one.revision or '').classes('sheet-text').style(
            'font-size: 0.72rem; color: var(--text-faint);')
        ui.label(one.created.strftime('%d-%b-%y') if one.created else '—') \
            .classes('sheet-text')
        ui.label(_size_of_bytes(one.size)).classes('sheet-text').style(
            'font-size: 0.72rem; color: var(--text-faint);')


def _size_of_bytes(count: int) -> str:
    step = float(count)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if step < 1024 or unit == 'GB':
            return f'{step:.0f} {unit}' if unit == 'B' else f'{step:.1f} {unit}'
        step /= 1024
    return f'{count} B'


# ------------------------------------------------------------- workflow

def _workflow(state: dict):
    """
    Where inspections and assessments have got to, and what is not moving.

    Merit says "colour red if any riser in this state more than 14 days", which
    tells you something is wrong and nothing else. This shows how long each
    unfinished record has been going and names the oldest, so the answer is a
    joint and a person rather than a colour.
    """
    now = datetime.now()
    records = _records_shown(state)

    if not records:
        with ui.element('div').classes('panel w-full'):
            with ui.row().classes('w-full items-center gap-2 no-wrap').style(
                    'padding: 18px;'):
                ui.icon('inbox').classes('text-base').style(
                    'color: var(--text-faint);')
                ui.label('No inspections or assessments on these rigs.').style(
                    'font-size: 0.85rem; color: var(--text-muted);')
        return

    _flow_panel(records, now)
    _ageing_panel(records, now)
    _stuck_panel(records, now)


def _flow_panel(records, now: datetime):
    """The state machine with counts on it, one row per kind."""
    with ui.element('div').classes('panel w-full'):
        ui.label('How far along').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            for kind, title in ((workflow.INSPECTIONS, 'Inspections'),
                                (workflow.ASSESSMENTS, 'Assessments')):
                counts = workflow.by_state(records, kind)
                if not sum(counts.values()):
                    continue
                with ui.row().classes('w-full items-center gap-2 no-wrap').style(
                        'padding: 8px 0;'):
                    ui.label(title).style(
                        'font-size: 0.8rem; font-weight: 620; width: 108px;')
                    for index, name in enumerate(workflow.FLOW):
                        if index:
                            ui.icon('chevron_right').classes('text-sm').style(
                                'color: var(--text-faint);')
                        with ui.column().classes('gap-0 items-center').style(
                                'min-width: 92px; padding: 4px 8px;'
                                'border-radius: 6px;'
                                f'background: {workflow.FLOW_COLOURS[name]}14;'):
                            ui.label(str(counts.get(name, 0))).style(
                                f'font-size: 1.15rem; font-weight: 640;'
                                f'color: {workflow.FLOW_COLOURS[name]};')
                            ui.label(name.title()).style(
                                'font-size: 0.7rem; color: var(--text-muted);')
            hint('Records, not risers. One joint can have several, which is why '
                 'these do not add up to the size of the fleet.')


def _ageing_panel(records, now: datetime):
    """
    How long unfinished work has been going, as a spread rather than a light.

    A state holding one thing from last week and one from March is not the same
    as one holding two from Tuesday.
    """
    spread = workflow.ages(records, now)
    if not any(spread.values()):
        return

    buckets = [(0, 7, 'under a week'), (7, 14, '1-2 weeks'),
               (14, 30, '2-4 weeks'), (30, 90, '1-3 months'),
               (90, 10_000, 'over 3 months')]
    with ui.element('div').classes('panel w-full'):
        ui.label('How long it has been sitting').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            ui.echart({
                'tooltip': {'trigger': 'axis',
                            'axisPointer': {'type': 'shadow'}},
                'legend': {'bottom': 0, 'textStyle': {'fontSize': 11}},
                'grid': {'left': 46, 'right': 16, 'top': 20, 'bottom': 50},
                'xAxis': {'type': 'category',
                          'data': [label for _lo, _hi, label in buckets],
                          'axisLabel': {'fontSize': 11}},
                'yAxis': {'type': 'value', 'name': 'records',
                          'nameTextStyle': {'fontSize': 11}},
                'series': [
                    {'name': state_name.title(), 'type': 'bar', 'stack': 'age',
                     'itemStyle': {'color': workflow.FLOW_COLOURS[state_name]},
                     'data': [sum(1 for age in days if lo <= age < hi)
                              for lo, hi, _label in buckets]}
                    for state_name, days in spread.items() if days
                ],
            }).style('height: 250px;')
            hint(f'Counted from when the record was made: neither Merit row '
                 f'says when something entered its current state. Anything '
                 f'past {workflow.STALE_DAYS} days is listed below.')


def _stuck_panel(records, now: datetime):
    listed = workflow.stuck(records, now)
    owed = workflow.waiting_on(records, now)

    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap').style(
                'padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Not moving').classes('panel-header').style(
                'padding: 0; border: none;')
            ui.label(f'{len(listed)} records').style(
                'font-size: 0.76rem; color: var(--text-muted);')

        if not listed:
            with ui.row().classes('w-full items-center gap-2 no-wrap').style(
                    'padding: 15px 18px;'):
                ui.icon('check_circle').classes('text-base').style(
                    'color: var(--positive);')
                ui.label('Nothing has been sitting unfinished.').style(
                    'font-size: 0.82rem; color: var(--text-muted);')
            return

        if owed:
            with ui.row().classes('w-full items-center gap-4 no-wrap flex-wrap').style(
                    'padding: 10px 18px; border-bottom: 1px solid var(--border);'):
                ui.label('Waiting on').style(
                    'font-size: 0.76rem; color: var(--text-muted);')
                for who, count in list(owed.items())[:6]:
                    ui.label(f'{who} · {count}').style(
                        'font-size: 0.78rem; font-weight: 540;')

        with ui.column().classes('w-full gap-0').style(
                'max-height: 380px; overflow-y: auto;'):
            _headings(STUCK_COLS, ('', 'State', 'Kind', 'Rig', 'Joint', 'Type',
                                  'Raised by', 'Waiting'))
            for one in listed[:LISTED]:
                _stuck_row(one, now)

        if len(listed) > LISTED:
            hint(f'{len(listed) - LISTED} more not shown.')


def _stuck_row(one, now: datetime):
    colour = workflow.FLOW_COLOURS.get(one.state, '#999')
    with ui.element('div').classes('sheet-row').style(
            f'--sheet-cols: {STUCK_COLS}; padding: 7px 18px;'):
        ui.element('div').style(
            f'align-self: stretch; border-radius: 2px; background: {colour};')
        ui.label(one.state.title()).classes('sheet-text').style(
            f'font-size: 0.76rem; font-weight: 600; color: {colour};')
        ui.label('Inspection' if one.kind == workflow.INSPECTIONS
                 else 'Assessment').classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted);')
        ui.label(one.rig).classes('sheet-text').style(
            'color: var(--text-muted); overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
        ui.label(one.label).classes('sheet-text').style('font-weight: 540;')
        ui.label(one.type_name).classes('sheet-text').style(
            'font-size: 0.74rem; color: var(--text-muted);')
        ui.label(one.raised_by).classes('sheet-text').style(
            'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;')
        ui.label(f'{one.age(now)}d').classes('sheet-text').style(
            'color: var(--text-muted);')


# ------------------------------------------------------------- fleet

def _fleet(state: dict):
    now = datetime.now()
    rigs = _rigs_shown(state)
    tally = questions.fleet_counts(rigs, now, CERTIFICATE)

    _fleet_split(tally)
    _by_rig(rigs, now)
    _fleet_footnotes(rigs)


def _fleet_split(tally: Dict[str, int]):
    total = sum(tally.values()) or 1
    with ui.element('div').classes('panel w-full'):
        ui.label('Certification across these rigs').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            ui.echart({
                'tooltip': {'trigger': 'item'},
                'legend': {'bottom': 0, 'textStyle': {'fontSize': 11}},
                'series': [{
                    'type': 'pie',
                    'radius': ['45%', '70%'],
                    'avoidLabelOverlap': True,
                    'itemStyle': {'borderRadius': 4, 'borderColor': '#fff',
                                  'borderWidth': 2},
                    'label': {'show': False},
                    'data': [
                        {'value': tally[name], 'name': STATE_WORDS[name],
                         'itemStyle': {'color': STATE_COLOURS[name]}}
                        for name in ('valid', 'expiring', 'expired', 'unknown')
                        if tally[name]
                    ],
                }],
            }).style('height: 260px;')
            certified = tally['valid'] + tally['expiring']
            ui.label(f'{certified} of {total} joints hold a certificate that '
                     f'has not lapsed.').style('font-size: 0.85rem;')


def _by_rig(rigs, now: datetime):
    with ui.element('div').classes('panel w-full'):
        ui.label('Rig by rig').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            ordered = sorted(
                rigs, key=lambda r: -r.certificate_counts(now)['expired'])
            ui.echart({
                'tooltip': {'trigger': 'axis',
                            'axisPointer': {'type': 'shadow'}},
                'legend': {'bottom': 0, 'textStyle': {'fontSize': 11}},
                'grid': {'left': 150, 'right': 20, 'top': 16, 'bottom': 50},
                'xAxis': {'type': 'value', 'name': 'joints',
                          'nameTextStyle': {'fontSize': 11}},
                'yAxis': {'type': 'category',
                          'data': [rig.name for rig in ordered],
                          'axisLabel': {'fontSize': 10, 'width': 140,
                                        'overflow': 'truncate'}},
                'series': [
                    {'name': STATE_WORDS[name], 'type': 'bar', 'stack': 'joints',
                     'itemStyle': {'color': STATE_COLOURS[name]},
                     'data': [rig.certificate_counts(now)[name]
                              for rig in ordered]}
                    for name in ('valid', 'expiring', 'expired', 'unknown')
                ],
            }).style(f'height: {max(220, 42 * len(ordered))}px;')


def _condition(state: dict):
    """
    Every counted joint placed by where it is in its life and how damaged it is.

    Merit shows this as a table of numbers. The pair is what matters: an Active
    joint in SEVERE condition is a different problem from a Preserved one, and a
    single count of "severe" hides which is which.
    """
    rigs = _rigs_shown(state)
    matrix = questions.condition_matrix(rigs)

    with ui.element('div').classes('panel w-full'):
        ui.label('Where every joint stands').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            if not matrix['cells']:
                ui.label('No joint on these rigs carries both a state and a '
                         'condition.').style(
                    'font-size: 0.82rem; color: var(--text-muted);')
                return

            states = matrix['states']
            conditions = matrix['conditions']
            biggest = max(matrix['cells'].values())

            def opened(event):
                value = event.value if isinstance(event.value, list) else None
                if not value or len(value) < 2:
                    return
                condition = conditions[int(value[0])]
                riser_state = states[int(value[1])]
                _open_joints(
                    state,
                    f'{catalog.riser_state_name(riser_state)} · '
                    f'{questions.condition_words(condition)}',
                    _all_joints(rigs, lambda j, c=condition, s=riser_state:
                                j.condition == c and j.state == s))

            ui.echart({
                'tooltip': {'position': 'top'},
                'grid': {'left': 110, 'right': 30, 'top': 20, 'bottom': 70},
                'xAxis': {'type': 'category',
                          'data': [questions.condition_words(c)
                                   for c in conditions],
                          'name': 'condition',
                          'axisLabel': {'fontSize': 11},
                          'nameTextStyle': {'fontSize': 11}},
                'yAxis': {'type': 'category',
                          'data': [catalog.riser_state_name(s) for s in states],
                          'axisLabel': {'fontSize': 11}},
                'visualMap': {'min': 0, 'max': biggest, 'calculable': False,
                              'orient': 'horizontal', 'left': 'center',
                              'bottom': 0, 'itemHeight': 90,
                              'textStyle': {'fontSize': 11},
                              'inRange': {'color': ['#f2ede9', ACCENT]}},
                'series': [{
                    'type': 'heatmap',
                    'data': [[ci, si, matrix['cells'].get((s, c), 0)]
                             for si, s in enumerate(states)
                             for ci, c in enumerate(conditions)],
                    'label': {'show': True, 'fontSize': 11},
                    'emphasis': {'itemStyle': {'shadowBlur': 6}},
                }],
            }, on_point_click=opened).style(
                f'height: {max(240, 62 * len(states))}px;')

            hint('Any cell opens the joints in it. '
                 'Condition is damage; state is where the joint is in its life. '
                 'Two different scales, so a severe Active joint and a severe '
                 'Preserved one are not the same problem.')

    _condition_by_rig(rigs)


def _condition_by_rig(rigs):
    """The same joints, by rig, so a bad rig is visible rather than averaged."""
    counted = [(rig, [j for j in rig.counted() if j.condition]) for rig in rigs]
    counted = [(rig, joints) for rig, joints in counted if joints]
    if not counted:
        return

    grades = sorted({j.condition for _r, joints in counted for j in joints})
    with ui.element('div').classes('panel w-full'):
        ui.label('Condition, rig by rig').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            ui.echart({
                'tooltip': {'trigger': 'axis',
                            'axisPointer': {'type': 'shadow'}},
                'legend': {'bottom': 0, 'textStyle': {'fontSize': 11}},
                'grid': {'left': 150, 'right': 20, 'top': 16, 'bottom': 50},
                'xAxis': {'type': 'value', 'name': 'risers',
                          'nameTextStyle': {'fontSize': 11}},
                'yAxis': {'type': 'category',
                          'data': [rig.name for rig, _j in counted],
                          'axisLabel': {'fontSize': 10, 'width': 140,
                                        'overflow': 'truncate'}},
                'series': [
                    {'name': questions.condition_words(grade),
                     'type': 'bar', 'stack': 'condition',
                     'itemStyle': {'color': CONDITION_COLOURS.get(grade, '#999')},
                     'data': [sum(1 for j in joints if j.condition == grade)
                              for _rig, joints in counted]}
                    for grade in grades
                ],
            }).style(f'height: {max(220, 42 * len(counted))}px;')


def _fleet_footnotes(rigs):
    life = questions.certificate_life(rigs)
    broken = [rig for rig in rigs if rig.error]
    if not life and not broken:
        return
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('panel-body'):
            if life:
                ui.label(f'A certificate on these rigs usually runs {life} '
                         f'days.').style('font-size: 0.82rem;')
                if abs(life - 365) > 20:
                    hint('The COS generator writes an expiry exactly a year '
                         'after the inspection, so the two do not agree. Worth '
                         'knowing which is right before the next batch.')
            for rig in broken:
                ui.label(f'{rig.name} could not be read: {rig.error}').style(
                    'font-size: 0.8rem; color: var(--caution);')
