"""
Bolts & Inserts: find a site's bolt and insert inspections, and delete them.

Two panels, read downward. The first asks three things -- which sites, which
kind, which dates -- and finds. The second says what was found, in a sentence
and a table, and offers to delete it.

Deleting is the point and it cannot be undone, so three things stand between
the button and the request:

    the list is whole        Merit pages its answers and the reader checks
                             its own total; a short list is shown, but the
                             delete button stays off. Deleting a page of the
                             answer and reporting the site clean is the one
                             outcome this must not produce.
    the sentence is read     what is about to go, restated with every choice
                             the search was made with, because a number alone
                             does not say whether the right site was chosen.
    the number is typed      back, exactly.

The run is one request per inspection, in order, with a line saying how far
it has got and a way to stop. Each one is logged with its id and serial, so
what was deleted is on record somewhere other than the screen.
"""

import asyncio
import html
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.bolts import finder, look
from ui.layout import app_shell, require_sign_in

#: This tool's accent, matching its card and sidebar entry.
ACCENT = look.ACCENT

#: The kind picker. Keyed by string because a select's value is one, with
#: '' for both kinds; the code is in the label so it is never hidden.
KINDS = {'': 'Bolts and inserts',
         str(finder.BOLT): f'Bolts (kind {finder.BOLT})',
         str(finder.INSERT): f'Inserts (kind {finder.INSERT})'}

#: How many rows are drawn before the rest are counted rather than listed.
SHOWN = 300


def create_bolts_page():
    """Compose the page."""
    if not require_sign_in():
        return
    app_shell('Bolts & Inserts',
              'Bolt and insert inspections, found by site and date and '
              'deleted in bulk', current='/bolts')

    state: Dict = {'found': [], 'whole': False, 'trouble': '', 'undated': 0,
                   'asked': {}, 'busy': '', 'stop': False, 'done': []}
    ui.add_head_html(look.CSS)

    with ui.element('div').classes('page-width w-full'):
        with ui.element('div').classes('panel w-full'):
            ui.label('1  Which inspections').classes('panel-header')
            with ui.element('div').classes('panel-body'):
                form = _form(state)
        with ui.element('div').classes('panel w-full'):
            ui.label('2  What was found').classes('panel-header')
            state['out'] = ui.element('div').classes('panel-body')
    _draw(state)

    form['find'].on('click', lambda: _find(state, form))


# ------------------------------------------------------------------ the form

def _form(state: Dict) -> Dict:
    form: Dict = {}
    with ui.element('div').style('display: grid; gap: 12px; '
                                 'grid-template-columns: 1fr'):
        ui.label('Sites').classes('form-hint')
        form['sites'] = ui.select(options=sites.options(), multiple=True,
                                  with_input=True) \
            .props('outlined dense use-chips hide-bottom-space') \
            .classes('w-full')

        ui.label('Kind').classes('form-hint')
        form['kind'] = ui.select(options=KINDS, value='') \
            .props('outlined dense hide-bottom-space').classes('w-full')

        ui.label('Inspected between').classes('form-hint')
        with ui.row().classes('w-full items-center gap-2 no-wrap'):
            form['since'] = _date_input()
            ui.label('and').classes('form-hint')
            form['until'] = _date_input()
        today = datetime.now()
        form['since'].value = (today - timedelta(days=365)).strftime('%Y-%m-%d')
        form['until'].value = today.strftime('%Y-%m-%d')
        form['status'] = ui.element('div').classes('status status-neutral')
        form['find'] = ui.button('Find inspections').props('unelevated no-caps') \
            .style(f'background: {ACCENT}; color: white; align-self: start')
    return form


def _date_input():
    """A short text field with a calendar in its append slot."""
    field = ui.input().props('outlined dense hide-bottom-space') \
        .classes('flex-1 min-w-0')
    with field:
        with ui.menu().props('no-parent-event') as menu:
            ui.date().bind_value(field)
        with field.add_slot('append'):
            ui.icon('event').classes('cursor-pointer text-sm') \
                .style('color: var(--text-faint);').on('click', menu.open)
    return field


def _asked(form: Dict) -> Optional[Dict]:
    """
    What the form says, checked, or None with the reason on the status line.
    """
    chosen = [str(s) for s in (form['sites'].value or []) if s]
    if not chosen:
        _status(form, 'Choose at least one site.', 'caution')
        return None
    kind = str(form['kind'].value or '')
    asset = int(kind) if kind else None
    since = _day(form['since'].value)
    until = _day(form['until'].value, end=True)
    if (form['since'].value and since is None) or \
            (form['until'].value and until is None):
        _status(form, 'Enter the dates as YYYY-MM-DD.', 'caution')
        return None
    if since and until and since > until:
        _status(form, 'The range ends before it starts.', 'caution')
        return None
    names = [sites.options().get(s, s) for s in chosen]
    return {'sites': chosen, 'names': names, 'asset': asset,
            'since': since, 'until': until}


def _day(text, end: bool = False) -> Optional[datetime]:
    """A typed date as the start of that day, or its last second."""
    text = str(text or '').strip()
    if not text:
        return None
    try:
        moment = datetime.strptime(text[:10], '%Y-%m-%d')
    except ValueError:
        return None
    return moment.replace(hour=23, minute=59, second=59) if end else moment


# ------------------------------------------------------------------ finding

def _find(state: Dict, form: Dict):
    if state['busy']:
        return
    asked = _asked(form)
    if asked is None:
        return
    state['asked'] = asked
    state['busy'] = 'finding'
    state['done'] = []
    _status(form, 'Asking Merit...', 'neutral')
    _draw(state)

    async def go():
        try:
            api = MeritAPIClient(session.get_auth())
            rows = await asyncio.to_thread(
                lambda: api.search_bolt_inspections(asked['sites'],
                                                    asked['asset']))
            reading = api.last_reading
            every = finder.of_kind(finder.read_all(rows), asked['asset'])
            state['found'] = finder.within(every, asked['since'],
                                           asked['until'])
            state['undated'] = len(finder.undated(every))
            # Whole is checked, not assumed. This list feeds a deletion.
            state['whole'] = bool(reading and reading.complete)
            state['trouble'] = (reading.trouble if reading and
                                not reading.complete else '')
            if not rows and reading and reading.trouble:
                # Refused, not empty. "0 found" over a search Merit would
                # not answer is the wrong kind of quiet.
                _status(form, reading.trouble, 'critical')
            else:
                _status(form, f'{len(state["found"])} found.', 'positive')
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Bolt inspection search failed: {exc}')
            state['found'], state['whole'] = [], False
            state['trouble'] = f'The search failed: {exc}'
            _status(form, state['trouble'], 'critical')
        finally:
            state['busy'] = ''
        _draw(state)

    asyncio.create_task(go())


# ------------------------------------------------------------------ drawing

def _draw(state: Dict):
    out = state.get('out')
    if not _alive(out):
        return
    out.clear()
    with out:
        asked = state.get('asked') or {}
        found: List[finder.Found] = state.get('found') or []
        if state['busy'] == 'finding':
            ui.html('<div class="bi-busy"><span class="bi-spinner"></span>'
                    '<span>Asking Merit for every bolt and insert inspection '
                    'on those sites...</span></div>')
            return
        if not asked:
            ui.label('Choose sites and dates above, then find.') \
                .classes('form-hint')
            return

        ui.label(finder.sentence(found, asked['names'], asked['since'],
                                 asked['until'], asked['asset'])) \
            .classes('bi-sentence')
        if state['undated']:
            ui.label(f'{state["undated"]} had no inspection date and are '
                     'left out: a range is a decision about dates.') \
                .classes('form-hint')

        if not state['whole']:
            ui.html('<div class="bi-short">'
                    + html.escape(state['trouble'] or
                                  'Merit did not confirm this is every row.')
                    + ' The list may be short, so deleting is off: deleting '
                    'part of the answer and calling the site clean is the '
                    'one thing this tool must not do.</div>')

        if found:
            _counts(found)
            _table(found)

        if state['busy'] == 'deleting':
            state['progress'] = ui.label('').classes('bi-progress')
            ui.button('Stop', on_click=lambda: state.update(stop=True)) \
                .props('outline no-caps dense')
        elif state['done']:
            _outcome(state)
        elif found and state['whole']:
            ui.button(f'Delete these {len(found)}...',
                      on_click=lambda: _confirm(state)) \
                .props('unelevated no-caps').classes('bi-delete')


def _counts(found: List[finder.Found]):
    parts = []
    for what, head in (('site', 'By site'), ('asset', 'By kind'),
                       ('kind', 'By inspection'), ('status', 'By status')):
        counts = finder.by(found, what)
        said = ', '.join(f'{n} {name}' for name, n in counts.items())
        parts.append(f'<b>{html.escape(head)}:</b> {html.escape(said)}')
    ui.html('<div class="bi-counts">' + ' &nbsp;·&nbsp; '.join(parts)
            + '</div>')


def _table(found: List[finder.Found]):
    """Markup, one row per inspection. A widget per row is what stalls."""
    head = ('<tr><th>Inspected</th><th>Site</th><th>Serial</th><th>RFID</th>'
            '<th>Kind</th><th>Inspection</th><th>Status</th><th>By</th></tr>')
    rows = []
    for one in found[:SHOWN]:
        when = one.when.strftime('%d %b %Y') if one.when else 'undated'
        cells = ((when, ''), (one.site, ''), (one.serial, 'serial'),
                 (one.rfid, 'rfid'), (one.asset, ''), (one.kind, ''),
                 (one.status.title(), ''), (one.created_by, ''))
        rows.append('<tr>' + ''.join(
            f'<td class="{cls}">{html.escape(text)}</td>' if cls
            else f'<td>{html.escape(text)}</td>'
            for text, cls in cells) + '</tr>')
    more = len(found) - SHOWN
    ui.html('<div class="bi-scroll"><table class="bi-table">'
            f'<thead>{head}</thead><tbody>{"".join(rows)}</tbody></table>'
            + (f'<p class="bi-more">and {more} more, all of which are in '
               'the count above.</p>' if more > 0 else '')
            + '</div>')


def _outcome(state: Dict):
    done = state['done']
    good = [d for d in done if d[1]]
    bad = [d for d in done if not d[1]]
    tone = 'positive' if not bad else 'caution'
    said = f'{len(good)} deleted'
    if bad:
        said += f', {len(bad)} refused'
    if state.get('stopped'):
        said += ', then stopped'
    ui.html(f'<div class="status status-{tone}">{html.escape(said)}.</div>')
    if bad:
        ui.html('<ul class="bi-refused">' + ''.join(
            f'<li>{html.escape(one.serial or one.id)}: {html.escape(why)}</li>'
            for one, _ok, why in bad) + '</ul>')


# ----------------------------------------------------------------- deleting

def _confirm(state: Dict):
    found = state['found']
    if not found or not state['whole'] or state['busy']:
        return
    asked = state['asked']
    with ui.dialog() as dialog, ui.element('div').classes('bi-dlg'):
        ui.label('Delete these inspections?').classes('bi-dlg-title')
        ui.label(finder.sentence(found, asked['names'], asked['since'],
                                 asked['until'], asked['asset']))
        ui.label('This cannot be undone. Type the number to confirm.') \
            .classes('form-hint')
        typed = ui.input(placeholder=str(len(found))) \
            .props('outlined dense hide-bottom-space')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancel', on_click=dialog.close).props('flat no-caps')
            go = ui.button(f'Delete {len(found)}',
                           on_click=lambda: (dialog.close(),
                                             _delete_all(state))) \
                .props('unelevated no-caps').classes('bi-delete')
            go.disable()
            typed.on_value_change(
                lambda e: go.enable()
                if str(e.value or '').strip() == str(len(found))
                else go.disable())
    dialog.open()


def _delete_all(state: Dict):
    if state['busy'] or not state['found'] or not state['whole']:
        return
    state['busy'] = 'deleting'
    state['stop'] = False
    state['stopped'] = False
    state['done'] = []
    _draw(state)

    async def go():
        api = MeritAPIClient(session.get_auth())
        queue = list(state['found'])
        whole = len(queue)
        try:
            for at, one in enumerate(queue, start=1):
                if state['stop']:
                    state['stopped'] = True
                    break
                ok, said = await asyncio.to_thread(
                    lambda i=one.id: api.delete_bolt_inspection(i))
                state['done'].append((one, ok, said))
                if ok:
                    logger.info(f'Deleted bolt/insert inspection {one.id} '
                                f'({one.serial}, {one.site}, '
                                f'{one.when:%Y-%m-%d} )' if one.when else
                                f'Deleted bolt/insert inspection {one.id} '
                                f'({one.serial}, {one.site})')
                    state['found'] = [f for f in state['found']
                                      if f.id != one.id]
                else:
                    logger.warning(f'Merit refused to delete {one.id} '
                                   f'({one.serial}): {said}')
                _say(state, f'{at} of {whole}: {one.serial or one.id}'
                            + ('' if ok else f' - refused: {said}'))
        finally:
            state['busy'] = ''
        _draw(state)

    asyncio.create_task(go())


# ---------------------------------------------------------------- the small

def _say(state: Dict, words: str):
    label = state.get('progress')
    if _alive(label):
        label.text = words


def _status(form: Dict, text: str, tone: str):
    box = form.get('status')
    if not _alive(box):
        return
    box.clear()
    box.classes(replace=f'status status-{tone}')
    with box:
        ui.label(text)


def _alive(element) -> bool:
    """Whether an element still has a page to be drawn on."""
    if element is None:
        return False
    try:
        element.client
    except RuntimeError:
        return False
    return True
