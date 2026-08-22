"""
Analytics, starting with what Merit can actually answer.

The dashboard's design turns on two facts about Merit that nothing in this
repository records, there being no captured searchRisers response in
tests/fixtures:

  1. Does a riser in a search result carry its certificate expiry? If it does,
     twelve months of an expiry wall is one request per rig and the months are
     bucketed here. If it does not, it is one request per month per rig -- 936
     across the fleet, which is the same shape of mistake that once made
     filling four rows of a COS sheet read two hundred joints one at a time.

  2. Does Merit report a total beside the page it returns? If it does, a count
     costs one request and carries no rows back.

This was first written as a script to run from a terminal, which could not
work: a Merit session lives in memory for the browser that signed in, so a
separate process has nothing to authenticate with. It belongs here, where the
session already exists.

What it finds decides the rest of this page, which is why the page starts as
the question rather than as an empty dashboard.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.analytics import questions
from ui.controls import group, hint, row, section
from ui.layout import app_shell, require_sign_in

#: This tool's accent, matching its card and sidebar entry.
ACCENT = '#8a4a5f'

MAX_WIDTH = 1080

#: Anything named like one of these is worth reporting: it is what an expiry
#: wall would be built from.
TELLING = ('cert', 'expir', 'valid', 'due', 'date', 'inspect', 'overdue')


def create_analytics_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Analytics Dashboard',
              'Fleet condition and what needs doing, once Merit has been asked '
              'what it can answer')

    state = {'busy': False}

    with ui.column().classes('w-full gap-4') \
            .style(f'max-width: {MAX_WIDTH}px; margin: 0 auto;'):
        with ui.element('div').classes('panel w-full'):
            with ui.element('div').classes('panel-body'):
                section('WHAT CAN MERIT ANSWER')
                hint('The dashboard is built from Merit\'s own answers rather '
                     'than from counting every joint here, so what it can be '
                     'asked decides what the page looks like. This asks one '
                     'rig and reports what came back. It reads only: nothing '
                     'is written and no document is filed.')

                with group():
                    with row('Rig'):
                        state['site'] = ui.select(
                            options=sites.options(), with_input=True) \
                            .props('outlined dense hide-bottom-space use-input '
                                   'options-dense').classes('w-full')
                        hint('Any rig with a reasonable number of joints on it')

                with ui.row().classes('w-full items-center gap-3 no-wrap') \
                        .style('margin-top: 10px;'):
                    state['run'] = ui.button(
                        'Ask Merit', icon='travel_explore',
                        on_click=lambda: _ask(state)) \
                        .props('unelevated no-caps') \
                        .style(f'background: {ACCENT}; height: 34px; '
                               f'padding: 0 16px;')
                    state['spinner'] = ui.spinner(size='sm')
                    state['spinner'].visible = False
                    state['note'] = ui.label().style(
                        'font-size: 0.82rem; color: var(--text-muted);')

        state['answers'] = ui.element('div').classes('w-full')


def _ask(state: dict):
    site_id = state['site'].value
    if not site_id:
        state['note'].text = 'Choose a rig first'
        return
    if state['busy']:
        return
    state['busy'] = True
    state['spinner'].visible = True
    state['run'].set_enabled(False)
    state['note'].text = 'Asking Merit...'
    state['answers'].clear()
    asyncio.create_task(_run(state, site_id))


async def _run(state: dict, site_id: str):
    try:
        auth = session.get_auth()
        found = await asyncio.to_thread(_interrogate, auth, site_id)
        _show(state, found)
        state['note'].text = 'Done'
    except Exception as exc:
        logger.error(f"Could not ask Merit: {exc}")
        state['note'].text = f'Could not ask Merit: {exc}'
    finally:
        state['busy'] = False
        state['spinner'].visible = False
        state['run'].set_enabled(True)


def _interrogate(auth, site_id: str) -> Dict:
    """
    Ask the three questions the design turns on. Reads only.

    Every filter is asked for separately rather than trusted, because a filter
    Merit ignores comes back as the whole rig and would look like a rig where
    everything has expired.
    """
    api = MeritAPIClient(auth)
    now = datetime.now()
    found: Dict = {'fields': {}, 'telling': {}, 'total': None, 'counts': {},
                   'sample': 0, 'error': ''}

    risers = api.search_risers([site_id], count=3)
    found['sample'] = len(risers)
    if risers:
        first = risers[0]
        found['fields'] = {key: type(value).__name__
                           for key, value in sorted(first.items())}
        found['telling'] = {
            key: repr(first[key])[:60] for key in first
            if any(word in key.lower() for word in TELLING)}

    api.search_risers([site_id], count=1)
    found['total'] = api._last_total

    for label, kwargs in (
            ('all joints', {}),
            ('expired', {'expired': True}),
            ('overdue', {'overdue': True}),
            ('assessment due', {'assessment_due': True}),
            ('valid', {'valid': True}),
            ('certificate expires within 60 days',
             {'cert_before': now + timedelta(days=60)}),
            ('certificate expires within a year',
             {'cert_before': now + timedelta(days=365)}),
    ):
        try:
            found['counts'][label] = api.count_risers([site_id], **kwargs)
        except Exception as exc:
            found['counts'][label] = f'failed: {exc}'

    return found


def _show(state: dict, found: Dict):
    with state['answers']:
        _counts_panel(found)
        _fields_panel(found)
        _verdict_panel(found)


def _counts_panel(found: Dict):
    with ui.element('div').classes('panel w-full'):
        ui.label('What Merit counted').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            everything = found['counts'].get('all joints')
            for label, value in found['counts'].items():
                same = (isinstance(value, int) and isinstance(everything, int)
                        and value == everything and label != 'all joints')
                with ui.row().classes('w-full items-baseline gap-3 no-wrap') \
                        .style('padding: 4px 0;'):
                    ui.label(str(value)).style(
                        f'font-size: 0.95rem; font-weight: 620; min-width: 60px;'
                        f'color: {ACCENT};')
                    ui.label(label).style('font-size: 0.82rem;')
                    if same:
                        ui.label('same as the whole rig, so this filter may be '
                                 'ignored').style(
                            'font-size: 0.74rem; color: var(--caution);')


def _fields_panel(found: Dict):
    with ui.element('div').classes('panel w-full'):
        ui.label('What a riser record carries').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            if not found['fields']:
                ui.label('Nothing came back for that rig.').style(
                    'font-size: 0.82rem; color: var(--text-muted);')
                return

            if found['telling']:
                ui.label('Fields that look like a date or a certificate') \
                    .style('font-size: 0.78rem; font-weight: 600;'
                           'margin-bottom: 4px;')
                for key, value in found['telling'].items():
                    with ui.row().classes('w-full items-baseline gap-3 no-wrap'):
                        ui.label(key).style(
                            'font-size: 0.8rem; font-weight: 540; min-width: 220px;')
                        ui.label(value).style(
                            'font-size: 0.78rem; color: var(--text-muted);')
            else:
                ui.label('None of its fields look like a certificate or a date.') \
                    .style('font-size: 0.82rem; color: var(--caution);')

            with ui.expansion(f'Every field ({len(found["fields"])})') \
                    .classes('w-full').style('margin-top: 8px;'):
                for key, kind in found['fields'].items():
                    ui.label(f'{key}  ·  {kind}').style(
                        'font-size: 0.76rem; color: var(--text-muted);')


def _verdict_panel(found: Dict):
    """What the answers mean for the dashboard, said plainly."""
    has_expiry = bool(found['telling'])
    reports_total = found['total'] is not None
    roster = sites.roster()

    with ui.element('div').classes('panel w-full'):
        ui.label('What this means for the dashboard').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            _verdict_line(
                has_expiry,
                'A riser carries its expiry, so the expiry wall is one request '
                'per rig and the months are worked out here.',
                'A riser does not carry its expiry, so a month at a time it is '
                '-- and the wall covers only the rigs you pick.')
            _verdict_line(
                reports_total,
                f'Merit reports a total ({found["total"]}), so a count is one '
                f'request and carries no rows back.',
                'Merit reports no total, so every count costs two requests.')

            cost = questions.requests_for(
                roster, wall=not has_expiry, merit_reports_totals=reports_total)
            four = questions.requests_for(
                roster[:4], wall=not has_expiry,
                merit_reports_totals=reports_total)
            ui.label(f'Reading all {len(roster)} rigs would be about {cost} '
                     f'requests; four rigs about {four}.').style(
                'font-size: 0.82rem; margin-top: 10px;')
            hint('Which is why the dashboard will ask about the rigs you pick '
                 'rather than the whole fleet.')


def _verdict_line(yes: bool, when_yes: str, when_no: str):
    with ui.row().classes('w-full items-start gap-2 no-wrap') \
            .style('padding: 4px 0;'):
        ui.icon('check_circle' if yes else 'info').classes('text-base').style(
            f'color: {"var(--positive)" if yes else "var(--caution)"};'
            'margin-top: 2px;')
        ui.label(when_yes if yes else when_no).style('font-size: 0.82rem;')
