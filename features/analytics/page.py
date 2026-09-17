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
from dataclasses import replace
from datetime import datetime
from typing import Dict, List

from nicegui import ui

from config.settings import settings
from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from core import files
from features.analytics import (
    documents, export, joint_icon, merit, questions, record_view, riser_facts, workflow, workspace)
from ui import inspection_form
from ui import palette
from ui import photos
from ui.controls import Segmented, group, hint
from ui.layout import app_shell, require_sign_in

#: This tool's accent, matching its card and sidebar entry.
ACCENT = '#8a4a5f'

#: The frame the workspace is drawn in.
#:
#: Wider than the app's other pages because the timeline is eighteen month
#: columns side by side: at 1180 they came out about forty pixels each, the
#: pips wrapped three deep, and everything else read as oversized in a frame
#: too small for it.

#: Three views, because there are three questions. There were five, and two
#: of them drew the same facts a second time: the certificate split appeared in
#: the headline, in a donut and in a bar, and the work somebody owed was spread
#: across three of them so that seeing all of it meant adding up by hand.
TODO = 'Everything to do'
CONDITION = 'Where everything stands'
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
        'merit': {},       # merit.Tally, Merit's own six figures
        'merit_filters': merit.default_filters(),
        'busy': None,
        'read_at': None,
        'owner': session.current().id,
    }

    state['redraw'] = lambda: _draw(state)

    with ui.column().classes('w-full gap-4 page-width'):
        # The workspace carries its own rig picker and Read button inside
        # its card, so the page's own would be a second set of the same
        # controls above it. They are still built, out of sight: `_read`
        # works through `state['sites']`, `state['read']` and
        # `state['note']`, and dropping the block outright left the page
        # with no way to fetch anything at all.
        with ui.element('div').style('display: none;'):
            _controls(state)

        # How the card reaches back for the work only the page can do: it
        # holds the session, the busy flag and the progress note.
        state['do_read'] = lambda: _read(state)
        state['do_merit_rows'] = lambda key: _open_figure(state, key)
        state['do_warm_merit'] = lambda: _warm_figures(state)
        state['do_refresh_merit'] = lambda: _refresh_figures(state)
        # The two things the old page did that the workspace does not: the
        # paperwork gaps report and the workbook export. Handed over the same
        # way, so the card can offer them without knowing how either works.
        state['do_export'] = lambda: _export(state)
        state['draw_paperwork'] = lambda: _paperwork(state)

        # Each module's own rules, gathered here. Composed by the page
        # rather than by one module importing another's stylesheet, which is
        # how a cycle gets made that works only while the imports happen to
        # fall in one particular order.
        # Everything the inspection form needs, from one name. Adding its
        # parts by hand is how Gap Analysis came to have the stylesheet and
        # not the zoom engine, so a photograph opened onto nothing.
        ui.add_head_html(joint_icon.CSS + inspection_form.head_html()
                         + workspace.CSS)
        ui.add_body_html(inspection_form.body_html())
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

        _merit_controls(state)

    _cost(state)


def _merit_controls(state: dict):
    """
    Every filter Merit's own dashboard sends, and nothing invented.

    Folded away, because the defaults are Merit's: untouched, this page asks
    Merit exactly what Merit asks itself, and most people never need to open
    this. It exists so that when a figure has to be narrowed -- one condition,
    active joints only, how things stood at the end of last month -- it can be,
    rather than the number being unarguable and unreachable.

    Changing anything here changes the question put to Merit, so it takes
    effect on the next read rather than filtering what is already on screen.
    That distinction is said on the panel, because a control that silently did
    nothing until you pressed something else would be worse than no control.
    """
    with ui.expansion('Merit filters', icon='tune').classes('w-full').props(
            'dense expand-separator').style(
            'border-top: 1px solid var(--border); font-size: 0.8rem;'):

        def change(**fields):
            state['merit_filters'] = replace(state['merit_filters'], **fields)
            _merit_note(state)

        def moment(text):
            """A date box, empty meaning no limit."""
            try:
                return datetime.strptime(text, '%Y-%m-%d') if text else None
            except ValueError:
                return None

        with ui.column().classes('w-full gap-3').style('padding: 6px 16px 14px;'):
            ui.label('These are the filters Merit itself sends. They change '
                     'the question asked of Merit, so they apply on the next '
                     'read.').style(
                'font-size: 0.73rem; color: var(--text-muted);')

            with ui.row().classes('w-full items-start gap-3 no-wrap'):
                ui.select(
                    options={one: merit.STATE_WORDS[one]
                             for one in sorted(merit.STATE_WORDS)},
                    value=list(merit.COUNTED_STATES), multiple=True,
                    label='Riser state',
                    on_change=lambda e: change(states=tuple(e.value or ()))) \
                    .props('outlined dense options-dense use-chips '
                           'hide-bottom-space') \
                    .style('flex: 1; min-width: 190px;') \
                    .tooltip('Merit counts everything bar Scrapped and '
                             'Not in Program')

                ui.select(
                    options={one: merit.CONDITION_WORDS[one]
                             for one in sorted(merit.CONDITION_WORDS)},
                    value=[], multiple=True, label='Condition',
                    on_change=lambda e: change(conditions=tuple(e.value or ()))) \
                    .props('outlined dense options-dense use-chips '
                           'hide-bottom-space') \
                    .style('flex: 1; min-width: 190px;') \
                    .tooltip('Empty means every condition, which is what '
                             'Merit asks')

                ui.select(
                    options={1: 'Major', 2: 'Annual', 3: 'Ad Hoc'},
                    value=[], multiple=True, label='Inspection type',
                    on_change=lambda e: change(
                        inspection_types=tuple(e.value or ()))) \
                    .props('outlined dense options-dense use-chips '
                           'hide-bottom-space') \
                    .style('flex: 1; min-width: 170px;') \
                    .tooltip('Empty means every type')

            with ui.row().classes('w-full items-center gap-3 no-wrap'):
                ui.input(label='Submitted after',
                         on_change=lambda e: change(
                             submitted_after=moment(e.value))) \
                    .props('outlined dense type=date hide-bottom-space') \
                    .style('flex: 1; min-width: 150px;') \
                    .tooltip('Only records submitted after this date')

                ui.input(label='Certificates before',
                         on_change=lambda e: change(
                             cert_before=moment(e.value))) \
                    .props('outlined dense type=date hide-bottom-space') \
                    .style('flex: 1; min-width: 150px;') \
                    .tooltip('Certificates expiring before this date')

                ui.input(label='As at',
                         on_change=lambda e: change(now=moment(e.value))) \
                    .props('outlined dense type=date hide-bottom-space') \
                    .style('flex: 1; min-width: 150px;') \
                    .tooltip('The moment "overdue" is measured against. '
                             'Empty means when the read runs, which is what '
                             'Merit does')

                ui.number(label='Rows per figure', value=200, min=10, max=2000,
                          step=10,
                          on_change=lambda e: change(
                              rows=int(e.value or 200))) \
                    .props('outlined dense hide-bottom-space') \
                    .style('width: 130px;') \
                    .tooltip('How many rows to bring back behind each figure. '
                             'The figure itself is Merit\'s total either way')

            with ui.row().classes('w-full items-center gap-4 no-wrap'):
                ui.switch('Current assessments only',
                          value=False,
                          on_change=lambda e: change(
                              current_assessments=bool(e.value))) \
                    .props('dense').style('font-size: 0.78rem;')
                state['merit_note'] = ui.label().style(
                    f'font-size: 0.73rem; color: {palette.stage("inspecting")};')


def _cost(state: dict):
    picked = _chosen(state)
    if not picked:
        state['cost'].text = 'Nothing picked yet'
        return
    count = (questions.requests_for(picked) + workflow.requests_for(picked)
             + documents.requests_for(picked) + merit.requests_for())
    rigs = 'rig' if len(picked) == 1 else 'rigs'
    state['cost'].text = f'{len(picked)} {rigs} · {count} requests to Merit'


#: How long to wait before re-asking Merit after the selection changes.
#: Long enough that ticking four rigs off a list is one request rather than
#: four, short enough that nobody notices the wait.
SETTLE = 0.7


def trouble(state: dict, said: str, detail: str = '', again: bool = False):
    """
    Something went wrong, said where the reader is looking.

    Errors used to go to `state['note']`, a small label the workspace hides.
    So a read that failed left the fleet exactly as it was, with nothing to
    say the numbers were the old ones. A failure that looks like success is
    the worst kind.

    `again` marks the ones worth offering a retry for: a read that fell over
    can be tried again, a rig Merit will not return cannot.
    """
    held = state.setdefault('troubles', [])
    if any(one['said'] == said for one in held):
        return
    held.append({'said': said, 'detail': (detail or '')[:200], 'again': again})


def _clear_troubles(state: dict):
    state['troubles'] = []


def _refresh_figures(state: dict):
    """
    Ask Merit again, because the question changed.

    The six figures are one request now -- the status dashboard -- so they no
    longer have to wait for somebody to press Read. Untick a rig and the
    numbers follow, instead of standing there describing a fleet that is no
    longer on screen.

    Debounced: unticking four rigs is four redraws, and each would otherwise
    put its own request on the wire for a selection that is still moving.
    """
    previous = state.get('merit_refresher')
    if previous is not None and not previous.done():
        previous.cancel()
    state['merit_refresher'] = asyncio.create_task(_refresh_soon(state))


async def _refresh_soon(state: dict):
    try:
        await asyncio.sleep(SETTLE)
        picked = _chosen(state)
        if not picked:
            state['merit'] = {}
            state['read_sites'] = set()
            state['ws_merit_dirty'] = False
            _draw(state)
            return
        auth = session.get_auth()
        asked = [str(site.get('id')) for site in picked]
        filters = state.get('merit_filters')
        state['merit_asking'] = True
        _draw(state)
        found = await asyncio.to_thread(merit.read, auth, asked, filters)
        if found:
            state['merit'] = found
            state['read_sites'] = set(asked)
            state['read_filters'] = filters
            state['ws_merit_dirty'] = False
    except asyncio.CancelledError:
        raise
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not refresh Merit's figures: {exc}")
        trouble(state, "Merit's figures could not be refreshed", str(exc))
    finally:
        state['merit_asking'] = False
    _draw(state)


def _warm_figures(state: dict):
    """
    Fetch the rows behind every figure, quietly, while somebody reads them.

    The dashboard gives counts without rows, so the first click on a figure
    searches for its joints -- and one of those searches is the one Merit
    takes four seconds over. Started when the panel is opened rather than
    when a figure is clicked: opening it is the moment somebody said they
    were interested, and there are several seconds of reading before they
    pick one.

    Nothing is marked busy. This must never be the reason the page will not
    take a click.
    """
    if state.get('merit_warming'):
        return
    tallies = state.get('merit') or {}
    wanted = [key for key, tally in tallies.items()
              if getattr(tally, 'counted_only', False) and tally.total]
    if not wanted:
        return
    state['merit_warming'] = True
    asyncio.create_task(_warm(state, wanted))


async def _warm(state: dict, wanted: List[str]):
    try:
        auth = session.get_auth()
        picked = _chosen(state)
        asked = [str(site.get('id')) for site in picked]
        filters = state.get('merit_filters')
        for key in wanted:
            held = (state.get('merit') or {}).get(key)
            if held is None or not getattr(held, 'counted_only', False):
                continue                     # somebody opened it first
            tally = await asyncio.to_thread(
                merit.rows_behind, auth, key, asked, filters)
            if tally.known and held.known:
                # Merit's dashboard count is the one the customer sees, so
                # this search is used for its rows and not for its total.
                tally = replace(tally, total=held.total)
            if tally.known:
                state.setdefault('merit', {})[key] = tally
                if state.get('ws_numbers'):
                    _draw(state)
    except asyncio.CancelledError:
        raise
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not warm Merit's figures: {exc}")
    finally:
        state['merit_warming'] = False


def _open_figure(state: dict, key: str):
    """
    Fetch the joints behind one of Merit's figures, because it was opened.

    The status dashboard sends counts and no rows -- that is what makes it
    one request instead of six -- so the search happens here, for the one
    figure somebody actually wants.
    """
    if state.get('busy'):
        return
    state['busy'] = 'merit rows'
    state['merit_opening'] = key
    _draw(state)
    asyncio.create_task(_fetch_figure(state, key))


async def _fetch_figure(state: dict, key: str):
    try:
        auth = session.get_auth()
        picked = _chosen(state)
        tally = await asyncio.to_thread(
            merit.rows_behind, auth, key,
            [str(site.get('id')) for site in picked],
            state.get('merit_filters'))
        if tally.known:
            held = (state.get('merit') or {}).get(key)
            if held is not None and held.known:
                tally = replace(tally, total=held.total)
            state.setdefault('merit', {})[key] = tally
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not open {key}: {exc}")
        trouble(state, 'That figure could not be opened', str(exc))
    finally:
        state['busy'] = None
        state['merit_opening'] = None
    _draw(state)


def _merit_note(state: dict):
    """Say what has been moved off Merit's defaults, and that it needs a read."""
    label = state.get('merit_note')
    if label is None:
        return
    said = merit.narrowed(state['merit_filters'])
    label.text = ('Read again to apply · ' + ' · '.join(said)) if said else ''


def _select_all(state: dict):
    state['sites'].value = [str(s.get('id')) for s in sites.roster()]
    state['sites'].update()
    _cost(state)


def _chosen(state: dict) -> List[Dict]:
    wanted = set(state['sites'].value or [])
    return [site for site in sites.roster() if str(site.get('id')) in wanted]


def _read(state: dict):
    picked = _chosen(state)
    if not picked:
        state['note'].text = 'Pick at least one rig'
        return
    if state['busy']:
        return
    state['busy'] = 'reading'
    _clear_troubles(state)
    state['read'].set_enabled(False)
    state['note'].text = f'Reading {len(picked)} rigs...'
    asyncio.create_task(_run(state, picked))


async def _run(state: dict, picked: List[Dict]):
    # One client for the whole read, so every shortfall it notices lands in
    # one place. Four clients meant four separate accounts of what was missed
    # and no way to ask "was any of this short?" at the end.
    auth = session.get_auth()
    api = MeritAPIClient(auth)
    state['shortfalls'] = []
    # Shared with everything that fetches afterwards -- opening a joint, a
    # record, a photograph -- so their cost lands in the same ledger as the
    # read's and can be seen beside it.
    state['api'] = api
    # What this read is actually asking for, and of which rigs. Kept so the
    # page can say "read again" when, and only when, what is on screen has
    # moved away from what the figures came from.
    state['read_filters'] = state.get('merit_filters')
    state['read_sites'] = {str(site.get('id')) for site in picked}
    state['ws_merit_dirty'] = False

    # One span around everything, drawing included. Without it the report had
    # to add the phases up to get the whole -- which stopped being the read
    # the moment any two of them ran at the same time.
    with api.timing.span('The read', root=True):
        await _fetch(state, picked, auth, api)


async def _fetch(state: dict, picked: List[Dict], auth, api):
    try:
        # The reads at once. Nothing among them needs anything from another:
        # joints, records and documents come off three different endpoints,
        # and Merit's figures off a fourth. Waited on one after another they
        # were 9.7 seconds of a 10.6 second read while the longest of them
        # was 4.1 -- so the queue, not the work, was most of the wait.
        #
        # `apply_inspections` below does need both joints and records, which
        # is why it stays where it is rather than joining them.
        async def phase(name, work):
            with api.timing.span(name):
                return await asyncio.to_thread(work, auth, picked, None, api)

        state['note'].text = (f'Reading {len(picked)} '
                              f'rig{"" if len(picked) == 1 else "s"}...')
        state['rigs'], state['records'], state['papers'] = await asyncio.gather(
            phase('Joints', questions.read_rigs),
            phase('Records', workflow.read),
            phase('Documents', documents.read))

        # Merit's own six figures. Not awaited: measured on a real fleet they
        # were 4.8 seconds of a 5.7 second read -- 84 per cent of it -- and
        # they fill a panel that is closed until somebody opens it.
        previous = state.get('merit_asker')
        if previous is not None and not previous.done():
            previous.cancel()
        state['merit'] = {}
        state['merit_asking'] = True
        state['merit_asker'] = asyncio.create_task(
            _ask_merit(state, auth, picked, api))

        # Anything Merit counted and did not hand over. Kept where the page
        # can say it, because a short read makes every figure too low and a
        # figure that is too low reads as good news.
        state['shortfalls'] = list(api.shortfalls)
        state['underserved'] = list(api.underserved)

        # What has actually been inspected, which the riser row does not know:
        # it carries the date the last assessment set, so a joint inspected
        # last week reads as overdue until somebody writes the next assessment.
        with api.timing.span('Matching inspections'):
            state['rigs'] = questions.apply_inspections(state['rigs'],
                                                        state['records'])
        state['read_at'] = datetime.now()
        with api.timing.span('Building filters'):
            _build_filters(state)

        # Every joint's length and buoyancy, learned in the background a
        # batch at a time. The riser row does not carry either, and asking
        # for a whole fleet up front is a hundred and forty requests of dead
        # time before anything can be shown. Not awaited: the fleet is
        # already useful, and the rack marks its pups as the answers land.
        previous = state.get('shape_learner')
        if previous is not None and not previous.done():
            previous.cancel()
        state['shape_learner'] = asyncio.create_task(
            riser_facts.keep_learning(state, auth, lambda: _draw(state)))

        broken = [rig for rig in state['rigs'] if rig.error]
        joints = sum(rig.total for rig in state['rigs'])
        state['note'].text = (
            f'{joints} joints across {len(state["rigs"])} rigs'
            + (f', {len(broken)} rigs could not be read' if broken else ''))
        for rig in broken:
            trouble(state, f'{rig.name} could not be read', rig.error)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not read the fleet: {exc}")
        state['note'].text = f'Could not read Merit: {exc}'
        trouble(state, 'The fleet could not be read', str(exc), again=True)
    finally:
        state['busy'] = None
        state['read'].set_enabled(True)
    # Drawing is timed as its own phase: it is the last thing between
    # pressing Read and seeing the fleet, and if it is the slow part then no
    # amount of work on the fetching would ever have shown it.
    with api.timing.span('Drawing'):
        _draw(state)
    state['timing'] = api.timing
    logger.info('Read timing\n' + api.timing.report())
    logger.info(api.timing.verdict())


async def _ask_merit(state: dict, auth, picked: List[Dict], api):
    """
    Merit's six figures, fetched behind the fleet rather than in front of it.

    Failure here leaves the figures unknown, which the panel says. It must
    not take the fleet down with it: the fleet was already on screen before
    this started.
    """
    try:
        def note(done, total, words):
            state['note'].text = f'Asking Merit for {words} ({done} of {total})'

        with api.timing.span("Merit's figures"):
            state['merit'] = await asyncio.to_thread(
                merit.read, auth, [str(site.get('id')) for site in picked],
                state['merit_filters'], note, None, api)
        state['shortfalls'] = list(api.shortfalls)
        state['underserved'] = list(api.underserved)
    except asyncio.CancelledError:
        raise
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not ask Merit for its figures: {exc}")
        trouble(state, "Merit's figures could not be read", str(exc))
    finally:
        state['merit_asking'] = False
        state['timing'] = api.timing
    _draw(state)


# --------------------------------------------------------- one joint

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
    """
    The page, redrawn from the top.

    One view. The workspace draws its own empty state, so it is asked before
    anything decides there is nothing to show -- the rig picker lives inside
    its card, and behind a "nothing read yet" notice there would be no way
    to read anything at all.
    """
    body = state.get('body')
    if body is None:
        return
    body.clear()
    with body:
        workspace.draw(state)


# ------------------------------------------------------------- operations

# ------------------------------------------------- everything to do

#: The work list's columns. Header and rows share one track list.
TODO_COLS = ('4px 150px minmax(0, 1.5fr) 108px minmax(0, 1.2fr) 92px 104px 58px')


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

# ------------------------------------------------------------- fleet

