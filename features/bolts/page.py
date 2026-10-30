"""
Bolts & Inserts: name a group of inspections precisely, then delete it.

Two columns. On the left, the group is named: which sites, which dates,
and then narrowed by status, kind, inspection type, who created them, and
how the serial begins. On the right, what that came to: the breakdowns, the
rows, and one number with the two things that can be done to it. Finding
reads every inspection on the sites once; everything after that is worked
out here, so narrowing costs nothing and never asks Merit again.

Deleting is the point and it cannot be undone, so three things stand
between the button and the request:

    the list is whole        Merit pages its answers and the reader checks
                             its own total. A short list is shown, and the
                             delete button is not drawn. Deleting a page of
                             the answer and reporting the site clean is the
                             one outcome this must not produce.
    the sentence is read     what is about to go, restated with every choice
                             the group was made with.
    the number is typed      back, exactly.

The rows and the chips are markup with one delegated handler; a control per
row is what stalls a page at a thousand rows. The form's own fields are
Quasar, kept outside anything that redraws, so a caret is never lost to a
redraw underneath it. Nothing here runs JavaScript from the server: the
notes a background task has to change are elements it holds, because a task
has no page to run a script in.
"""

import asyncio
import html
import io
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from nicegui import ui

from core import cells, session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.bolts import assets, finder, look, tour
from ui import blocks, sitepicker
from ui.layout import app_shell, require_sign_in


#: The columns, in order, with the key each sorts by.
HEADS = (('when', 'Inspected'), ('site', 'Rig'), ('serial', 'Serial'),
         ('rfid', 'RFID'), ('asset', 'Kind'), ('kind', 'Type'),
         ('status', 'Status'), ('created_by', 'Created by'))

FACET_NAMES = {'status': 'Status', 'kind': 'Kind', 'type': 'Inspection type',
               'person': 'Created by'}

PRESETS = (('Any date', ''), ('Last 30 days', '30'),
           ('Last 12 months', '365'), ('Last 3 years', '1095'))

#: The browser's half: one delegated handler, and a search that never
#: leaves the browser.
WIRING = """<script>
(function () {
  if (window.biWired) { return; }
  window.biWired = true;
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t.closest) { return; }
    var hit = t.closest('button');
    if (hit && hit.disabled) { return; }
    var pairs = [['bi-find', 'bi_find'], ['bi-putback', 'bi_putback'],
                 ['bi-export', 'bi_export'], ['bi-delete', 'bi_delete'],
                 ['bi-stop', 'bi_stop'], ['bi-reset', 'bi_reset']];
    for (var i = 0; i < pairs.length; i++) {
      if (t.closest('[data-' + pairs[i][0] + ']')) {
        emitEvent(pairs[i][1], 1); return;
      }
    }
    var el;
    if ((el = t.closest('[data-bi-mode]'))) {
      emitEvent('bi_mode', el.dataset.biMode); return;
    }
    if ((el = t.closest('[data-bi-preset]'))) {
      emitEvent('bi_preset', el.dataset.biPreset); return;
    }
    if ((el = t.closest('[data-bi-clear]'))) {
      emitEvent('bi_clear', el.dataset.biClear); return;
    }
    if ((el = t.closest('[data-bi-facet]'))) {
      emitEvent('bi_facet', {facet: el.dataset.biFacet, key: el.dataset.biKey});
      return;
    }
    if ((el = t.closest('[data-bi-sort]'))) {
      emitEvent('bi_sort', el.dataset.biSort); return;
    }
    if ((el = t.closest('[data-bi-tickall]'))) {
      /* The header box flips its own state as well as every row's: left
         as drawn, a second click did the same thing again and there was no
         way back but a redraw. */
      var on = el.dataset.biTickall === '1';
      document.querySelectorAll('[data-bi-row]').forEach(function (r) {
        r.classList.toggle('out', !on);
        var b = r.querySelector('.ndt-tick');
        if (b) { b.classList.toggle('on', on); }
      });
      var box = el.querySelector('.ndt-tick');
      if (box) { box.classList.toggle('on', on); }
      el.dataset.biTickall = on ? '0' : '1';
      el.title = on ? 'Leave every row out' : 'Put every row back';
      emitEvent('bi_tickall', on ? 1 : 0); return;
    }
    if ((el = t.closest('[data-bi-tick]'))) {
      /* Struck through at once, in the browser; the number on the bar is
         told after. The row itself is not redrawn. */
      var row = el.closest('[data-bi-row]');
      var out = row.classList.toggle('out');
      var tick = el.querySelector('.ndt-tick');
      if (tick) { tick.classList.toggle('on', !out); }
      el.title = out ? 'Put back' : 'Leave this one out';
      emitEvent('bi_tick', el.dataset.biTick); return;
    }
  });
  /* The row search filters what is drawn and nothing else. */
  document.addEventListener('input', function (e) {
    var t = e.target;
    if (!t.matches) { return; }
    if (t.matches('[data-bi-look]')) {
      var want = t.value.trim().toLowerCase();
      var shown = 0;
      document.querySelectorAll('[data-bi-row]').forEach(function (r) {
        var ok = !want || (r.dataset.hay || '').indexOf(want) >= 0;
        r.hidden = !ok; if (ok) { shown += 1; }
      });
      var none = document.querySelector('[data-bi-nomatch]');
      if (none) { none.hidden = shown > 0; }
      return;
    }
    if (t.matches('[data-bi-serial]')) {
      clearTimeout(window.biSerialTimer);
      window.biSerialTimer = setTimeout(function () {
        emitEvent('bi_serial', t.value);
      }, 350);
    }
  });
})();
</script>"""


def create_bolts_page():
    """Compose the page."""
    if not require_sign_in():
        return
    app_shell('Bolts & Inserts',
              'Name a group of inspections precisely, then delete it. '
              'Deleting cannot be undone.', current='/bolts',
              tour=tour.STEPS)
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + '</style>'
                     + look.CSS)
    ui.add_body_html(sitepicker.JS + WIRING + assets.WIRING)

    state: Dict = _fresh()
    with ui.element('div').classes('page-width w-full'):
        # Two things can be done here, to two kinds of record: inspections
        # are deleted, assets are edited. One switch, and the columns of
        # the other stay built underneath, so switching back loses nothing.
        state['modes_el'] = ui.element('div').classes('bi-modes')
        with ui.element('div').classes('bi-cols') as cols:
            with ui.element('div').classes('bi-col'):
                _form(state)
            state['right'] = ui.element('div').classes('bi-col') \
                .props('data-tour=bolts-results')
        state['insp_cols'] = cols
        assets.build(state, lambda: _draw_over(state))
        state['assets_cols'].set_visibility(False)
    _wire(state)
    _draw_modes(state)
    _draw_reset(state)
    _draw_find(state)
    _draw_facets(state)
    _draw_date_note(state)
    _draw_right(state)


MODES = (('inspections', 'Inspections'), ('assets', 'Assets'))


def _draw_modes(state: Dict):
    """
    The switch, and Start over on the far side of the same row.

    One Start over rather than one per mode: there is one page and one
    thing to start over from, whichever half of it is showing, and two
    buttons in two panel heads were two answers to one question.
    """
    spot = state.get('modes_el')
    if not _alive(spot):
        return
    spot.clear()
    mode = state.get('mode') or 'inspections'
    with spot:
        ui.html('<div class="bi-switch">' + ''.join(
            f'<button type="button" class="bi-mode'
            f'{" on" if key == mode else ""}" data-bi-mode="{key}">{label}'
            '</button>' for key, label in MODES) + '</div>')
        state['over_el'] = ui.element('div')
    _draw_over(state)


def _draw_over(state: Dict):
    spot = state.get('over_el')
    if not _alive(spot):
        return
    started = (assets.started(state) if state.get('mode') == 'assets'
               else state.get('found'))
    spot.clear()
    with spot:
        if started:
            ui.html('<button type="button" class="ndt-only bi-over" '
                    'data-bi-reset>Start over</button>')


def _mode(state: Dict, which):
    which = str(which or '')
    if which not in dict(MODES):
        return
    state['mode'] = which
    insp, holds = state.get('insp_cols'), state.get('assets_cols')
    if _alive(insp):
        insp.set_visibility(which == 'inspections')
    if _alive(holds):
        holds.set_visibility(which == 'assets')
    _draw_modes(state)


def _fresh() -> Dict:
    return {'mode': 'inspections',
            'sites': [], 'since': None, 'until': None,
            'off': {name: set() for name in finder.FACETS}, 'serial': '',
            'sort': 'when', 'down': True,
            'rows': [], 'found': False, 'whole': False, 'trouble': '',
            'excluded': set(), 'busy': '', 'stop': False,
            'run': None, 'outcome': None, 'precount': None}


#: The elements a page holds across a reset: built once, drawn into.
HELD = ('right', 'facets_el', 'find_el', 'date_note', 'scope_note',
        'rule_note', 'reset_el', 'over_el', 'picker', 'form', 'modes_el',
        'insp_cols', 'assets_cols', 'assets', 'mode')


# ------------------------------------------------------------------ the form

def _form(state: Dict):
    form: Dict = state.setdefault('form', {})
    with ui.element('div').classes('panel w-full') \
            .props('data-tour=bolts-which'):
        # The head is elements, not one block of markup: the note and the
        # acts change from background tasks, and a task cannot run a script
        # in a page. An element it holds it can write to.
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Which inspections</span>')
            state['scope_note'] = ui.label('').classes('ndt-panel-note')
            state['reset_el'] = ui.element('span').classes('ndt-panel-acts')
        with ui.element('div').classes('bi-body'):
            with ui.element('div'):
                ui.html('<div class="bi-label">Rigs</div>')
                state['picker'] = sitepicker.Picker(
                    sites.options(), [],
                    lambda chosen: _sites_changed(state, chosen))
                state['picker'].draw()
            with ui.element('div'):
                ui.html('<div class="bi-label">Inspected between</div>')
                with ui.element('div').classes('bi-dates'):
                    form['since'] = _date_input()
                    ui.html('<span class="bi-note" style="margin:0">to</span>')
                    form['until'] = _date_input()
                for field in ('since', 'until'):
                    form[field].on_value_change(lambda _e: _dates_changed(state))
                ui.html('<div class="bi-presets">' + ''.join(
                    f'<button type="button" class="ndt-only" '
                    f'data-bi-preset="{days}">{label}</button>'
                    for label, days in PRESETS) + '</div>')
                state['date_note'] = ui.html('')

    with ui.element('div').classes('panel w-full') \
            .props('data-tour=bolts-narrow'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Narrow the group</span>')
            state['rule_note'] = ui.label('').classes('ndt-panel-note')
        with ui.element('div').classes('bi-body'):
            state['facets_el'] = ui.element('div')
            with ui.element('div'):
                ui.html('<div class="bi-label">Serial begins with</div>'
                        '<input class="bi-serial" type="text" data-bi-serial '
                        'placeholder="PE 42, IN 10" '
                        'aria-label="Serial begins with">'
                        '<div class="bi-note faint">Separate several with a '
                        'comma. Leave empty for every serial.</div>')

    state['find_el'] = ui.element('div').props('data-tour=bolts-find')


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


def _wire(state: Dict):
    on = ui.on
    on('bi_find', lambda _e: _find(state))
    on('bi_preset', lambda e: _preset(state, getattr(e, 'args', '')))
    on('bi_clear', lambda e: _clear_facet(state, getattr(e, 'args', '')))
    on('bi_facet', lambda e: _toggle_facet(state, getattr(e, 'args', None)))
    on('bi_serial', lambda e: _serial(state, getattr(e, 'args', '')))
    on('bi_sort', lambda e: _sort(state, getattr(e, 'args', '')))
    on('bi_tick', lambda e: _tick(state, getattr(e, 'args', '')))
    on('bi_tickall', lambda e: _tick_all(state, getattr(e, 'args', 0)))
    on('bi_putback', lambda _e: _put_back(state))
    on('bi_export', lambda _e: _export(state))
    on('bi_delete', lambda _e: _confirm(state))
    on('bi_stop', lambda _e: _stop(state))
    on('bi_reset', lambda _e: _reset(state))
    on('bi_mode', lambda e: _mode(state, getattr(e, 'args', '')))


# ---------------------------------------------------------------- the group

def _dated(state: Dict) -> List[finder.Found]:
    return finder.within(state['rows'], state['since'], state['until'])


def _group(state: Dict) -> List[finder.Found]:
    return finder.narrow(_dated(state), state['off'],
                         finder.prefixes(state['serial']))


def _deletable(state: Dict) -> List[finder.Found]:
    gone = state['excluded']
    return [r for r in _group(state) if r.id not in gone]


def _site_names(state: Dict) -> List[str]:
    names = sites.options()
    return [names.get(s, s) for s in state['sites']]


def _sentence(state: Dict) -> str:
    return finder.describe(_deletable(state), _site_names(state),
                           state['since'], state['until'], state['off'],
                           finder.prefixes(state['serial']),
                           finder.facets(_dated(state)))


def _ordered(rows: List[finder.Found], key: str, down: bool):
    def natural(text):
        import re
        return [(0, int(p)) if p.isdigit() else (1, p)
                for p in re.findall(r'\d+|\D+', str(text or '').upper())]

    keys = {'when': lambda r: r.when or datetime.min,
            'site': lambda r: natural(r.site),
            'serial': lambda r: natural(r.serial),
            'rfid': lambda r: r.rfid,
            'asset': lambda r: (r.asset_type is None, r.asset_type or 0),
            'kind': lambda r: r.kind,
            'status': lambda r: r.status,
            'created_by': lambda r: r.created_by.lower()}
    return sorted(rows, key=keys.get(key, keys['when']), reverse=down)


# ------------------------------------------------------------ the handlers

def _sites_changed(state: Dict, chosen: List[str]):
    """
    The sites changed, so what was found is about other sites.

    Everything read for the old ones goes: the rows, the completeness that
    was proved about them, and anything ticked out of them. Left standing,
    the table went on showing the old sites' inspections while the sentence
    named the new ones, and the number typed into the dialog deleted the
    old site's records under the new site's name. Two clicks, no race.
    """
    state['sites'] = list(chosen)
    state['rows'] = []
    state['found'] = False
    state['whole'] = False
    state['trouble'] = ''
    state['excluded'] = set()
    state['outcome'] = None
    _draw_find(state)
    _draw_reset(state)
    _draw_right(state)
    _precount(state)


def _dates_changed(state: Dict):
    form = state['form']
    state['since'] = _day(form['since'].value)
    state['until'] = _day(form['until'].value, end=True)
    _after_narrowing(state)


def _preset(state: Dict, days):
    form = state['form']
    days = str(days or '')
    if not days:
        form['since'].value = form['until'].value = ''
    else:
        today = datetime.now()
        form['since'].value = (today - timedelta(days=int(days))) \
            .strftime('%Y-%m-%d')
        form['until'].value = today.strftime('%Y-%m-%d')
    _dates_changed(state)


def _toggle_facet(state: Dict, said):
    if not isinstance(said, dict):
        return
    name, key = str(said.get('facet') or ''), str(said.get('key') or '')
    if name not in state['off']:
        return
    state['off'][name].symmetric_difference_update({key})
    _after_narrowing(state)


def _clear_facet(state: Dict, name):
    if name in state['off']:
        state['off'][name].clear()
        _after_narrowing(state)


def _serial(state: Dict, text):
    state['serial'] = str(text or '')
    _after_narrowing(state)


def _after_narrowing(state: Dict):
    """The group changed shape: what was left out by hand no longer applies."""
    state['excluded'] = set()
    _draw_facets(state)
    _draw_date_note(state)
    if state['found'] and not state['busy']:
        _draw_right(state)


def _sort(state: Dict, key):
    key = str(key or '')
    if key == state['sort']:
        state['down'] = not state['down']
    else:
        state['sort'], state['down'] = key, key == 'when'
    _draw_right(state)


def _tick(state: Dict, ident):
    ident = str(ident or '')
    if not ident:
        return
    state['excluded'].symmetric_difference_update({ident})
    _draw_bar(state)


def _tick_all(state: Dict, on):
    if on:
        state['excluded'] = set()
    else:
        state['excluded'] = {r.id for r in _group(state)}
    _draw_bar(state)


def _put_back(state: Dict):
    state['excluded'] = set()
    _draw_right(state)


def _stop(state: Dict):
    """Stop the run after the request in flight."""
    stopper = state.get('stopper')
    if stopper is not None:
        stopper['stop'] = True
    state['stop'] = True


def _reset(state: Dict):
    """
    Start over, in whichever half is showing.

    A run in flight is stopped first. Start over used to clear the state
    the loop was reading its stop flag out of, which set it back to False:
    the page went blank, the Stop button went with it, and the run carried
    on deleting with nothing on screen saying so.
    """
    _stop(state)
    assets.stop(state)
    if state.get('mode') == 'assets':
        assets.reset(state)
        _draw_over(state)
        return
    fresh = _fresh()
    for key in HELD:
        fresh[key] = state.get(key)
    state.clear()
    state.update(fresh)
    form = state['form']
    form['since'].value = form['until'].value = ''
    if state.get('picker') is not None:
        state['picker'].set([])
    _draw_reset(state)
    _draw_facets(state)
    _draw_date_note(state)
    _draw_find(state)
    _draw_right(state)


# ------------------------------------------------------------------ finding

def _precount(state: Dict):
    """
    About how many, before anybody commits to a find. One row's worth of
    request; Merit says its total beside it.
    """
    chosen = list(state['sites'])
    state['precount'] = None
    if not chosen:
        _draw_find(state)
        return

    async def go():
        try:
            api = MeritAPIClient(session.get_auth())
            n = await asyncio.to_thread(
                lambda: api.count_bolt_inspections(chosen))
        except Exception as exc:                              # noqa: BLE001
            logger.warning(f'Could not count bolt inspections: {exc}')
            n = None
        if state.get('sites') == chosen:
            state['precount'] = n
            _draw_find(state)

    asyncio.create_task(go())


def _find(state: Dict):
    if state['busy'] or not state['sites']:
        return
    state['busy'] = 'finding'
    state['outcome'] = None
    state['excluded'] = set()
    _draw_find(state)
    _draw_right(state)

    # The sites this search is about, taken now. Read inside the worker it
    # was whatever the picker held by then, and the answer was written back
    # whatever it had become since.
    asked_for = list(state['sites'])

    async def go():
        try:
            api = MeritAPIClient(session.get_auth())
            # The reading taken on the thread that searched, beside its rows,
            # as assets.py does: that thread's last reading is this search's,
            # whatever else the client is doing by the time the loop asks.
            rows, reading = await asyncio.to_thread(
                lambda: (api.search_bolt_inspections(asked_for),
                         api.last_reading))
            if state['sites'] != asked_for:
                # The sites moved while this was in the air. Its answer is
                # about somewhere else, and `whole` would be a completeness
                # proof about records nobody is looking at.
                logger.info('Bolt inspection search dropped: the sites '
                            'changed while it was running.')
                return
            state['rows'] = finder.read_all(rows)
            state['whole'] = bool(reading and reading.complete)
            state['trouble'] = (reading.trouble if reading and
                                not reading.complete else '')
            state['found'] = True
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Bolt inspection search failed: {exc}')
            if state['sites'] == asked_for:
                state['rows'], state['whole'] = [], False
                state['trouble'] = f'The search failed: {exc}'
                state['found'] = True
        finally:
            state['busy'] = ''
        _draw_reset(state)
        _draw_facets(state)
        _draw_date_note(state)
        _draw_find(state)
        _draw_right(state)

    asyncio.create_task(go())


# ------------------------------------------------------------------ drawing

def _draw_reset(state: Dict):
    """
    Start over lives on the switch's row now, so this only keeps that in
    step with what the inspections half has found.
    """
    _draw_over(state)


def _draw_find(state: Dict):
    box = state.get('find_el')
    if not _alive(box):
        return
    box.clear()
    n = len(state['sites'])
    these = 'this rig' if n == 1 else 'these rigs'
    if not n:
        words = 'Choose a rig first.'
    elif state['busy'] == 'finding':
        words = 'Reading inspections from Merit...'
    elif state['precount'] is not None:
        words = (f'About {state["precount"]:,} inspections on {these}. '
                 'Finding deletes nothing.')
    else:
        words = 'Finding deletes nothing.'
    with box:
        ui.html(f'<button type="button" class="ndt-top-btn go bi-find" '
                f'data-bi-find{" disabled" if not n or state["busy"] else ""}>'
                + ('Find again' if state['found'] else 'Find inspections')
                + '</button>'
                f'<div class="bi-precount">{html.escape(words)}</div>')
    note = state.get('scope_note')
    if _alive(note):
        note.text = f'{n} rig{"" if n == 1 else "s"}'


def _draw_date_note(state: Dict):
    note = state.get('date_note')
    if not _alive(note):
        return
    ranged = bool(state['since'] or state['until'])
    if not state['found']:
        words = ('No range set, so every dated inspection counts.'
                 if not ranged else
                 'Undated inspections are left out by any range.')
    else:
        undated = len(finder.undated(state['rows']))
        words = (f'No range set, so every dated inspection counts. {undated} '
                 'undated inspections are left out either way.'
                 if not ranged else
                 f'{undated} undated inspections are left out by any range.')
    note.content = f'<div class="bi-note">{html.escape(words)}</div>'


def _draw_facets(state: Dict):
    box = state.get('facets_el')
    if not _alive(box):
        return
    box.clear()
    options = finder.facets(_dated(state)) if state['found'] else \
        {'status': [{'key': s, 'label': s.title(), 'count': None}
                    for s in finder.STATUSES],
         'kind': [{'key': str(k), 'label': finder.asset_name(k), 'count': None}
                  for k in (finder.BOLT, finder.INSERT)],
         'type': [], 'person': []}
    narrowed = sum(len(v) for v in state['off'].values()) \
        + (1 if state['serial'].strip() else 0)
    parts = []
    for name in finder.FACETS:
        gone = state['off'][name]
        opts = options.get(name) or []
        chips = ''.join(
            f'<button type="button" class="bi-opt{" off" if o["key"] in gone else ""}" '
            f'data-bi-facet="{name}" data-bi-key="{html.escape(o["key"])}" '
            f'title="{"Left out. Click to put back." if o["key"] in gone else "Click to leave out"}">'
            f'<span>{html.escape(o["label"])}</span>'
            + (f'<span class="n">{o["count"]:,}</span>'
               if o['count'] is not None else '')
            + '</button>' for o in opts)
        if not opts:
            chips = ('<div class="bi-note faint" style="margin-top:4px">'
                     'Known after a find.</div>')
        parts.append(
            f'<div class="bi-facet"><div class="bi-facet-head">'
            f'<span class="bi-label" style="margin:0">'
            f'{FACET_NAMES[name]}</span>'
            + (f'<button type="button" class="bi-facet-clear" '
               f'data-bi-clear="{name}">all</button>' if gone else '')
            + f'</div><div class="bi-opts">{chips}</div></div>')
    with box:
        ui.html(''.join(parts))
    note = state.get('rule_note')
    if _alive(note):
        note.text = 'everything' if not narrowed else f'{narrowed} narrowed'


def _draw_right(state: Dict):
    right = state.get('right')
    if not _alive(right):
        return
    right.clear()
    with right:
        if state['busy'] == 'finding':
            ui.html('<div class="panel w-full"><div class="ndt-busy" '
                    'style="padding:22px 16px"><span class="ndt-spinner">'
                    '</span><span>Reading inspections from Merit...</span>'
                    '</div></div>')
            return
        if state['busy'] == 'deleting' and state['run']:
            _draw_run(state)
            return
        if state['outcome']:
            _draw_outcome(state)
            return
        if not state['found']:
            ui.html(
                '<div class="bi-empty"><div class="bi-empty-head">Nothing '
                'found yet</div><p>Choose rigs and dates on the left, narrow '
                'if you need to, then find. Finding deletes nothing: the '
                'counts, the rows and the action appear here.</p>'
                '<div class="bi-gates">'
                '<div class="bi-gate"><span class="ndt-step todo">1</span>'
                '<span>The whole list must be read</span></div>'
                '<div class="bi-gate"><span class="ndt-step todo">2</span>'
                '<span>The number must be typed</span></div>'
                '</div></div>')
            return
        _draw_breaks(state)
        _draw_rows(state)
        state['bar'] = ui.element('div').classes('panel w-full')
        _draw_bar(state)


def _draw_breaks(state: Dict):
    ui.html(_breaks_html(_group(state), _site_names(state)))


def _breaks_html(group: List[finder.Found], names: List[str]) -> str:
    """The four breakdowns of the group, as markup."""
    cells = []
    for label, pairs in (
            ('By rig', [(n, sum(1 for r in group if r.site == n))
                         for n in names]),
            ('By kind', [(finder.asset_name(k),
                          sum(1 for r in group if r.asset_type == k))
                         for k in (finder.BOLT, finder.INSERT)]),
            ('By inspection type', sorted(finder.by(group, 'kind').items())),
            ('By status', [(s.title(), sum(1 for r in group if r.status == s))
                           for s in finder.STATUSES])):
        rows = ''.join(
            f'<div class="bi-break-row"><span class="name" '
            f'title="{html.escape(str(n))}">{html.escape(str(n))}</span>'
            f'<span class="n">{c:,}</span></div>' for n, c in pairs)
        cells.append(f'<div class="bi-break"><div class="bi-break-label">'
                     f'{label}</div><div class="bi-break-rows">{rows}</div>'
                     '</div>')
    return ('<div class="panel w-full" style="overflow:hidden">'
            '<div class="bi-breaks">' + ''.join(cells) + '</div></div>')


def _draw_rows(state: Dict):
    ui.html(_rows_html(_ordered(_group(state), state['sort'], state['down']),
                       state['excluded'], state['sort'], state['down']))


def _rows_html(group: List[finder.Found], gone, sort: str,
               down: bool) -> str:
    """The rows panel, as markup: `group` already in the order shown."""
    total = len(group)
    head = ''.join(
        f'<button type="button" class="{"on" if key == sort else ""}" '
        f'data-bi-sort="{key}"><span>{label}</span>'
        + (f'<span>{"&#9662;" if down else "&#9652;"}</span>'
           if key == sort else '') + '</button>'
        for key, label in HEADS)
    all_on = not any(r.id in gone for r in group)
    rows = []
    for one in group:
        out = one.id in gone
        hay = ' '.join((one.serial, one.rfid, one.site, one.created_by,
                        one.when.strftime('%d %b %Y') if one.when else '')
                       ).lower()
        rows.append(
            f'<div class="bi-row{" out" if out else ""}" '
            f'data-bi-row="{html.escape(one.id)}" '
            f'data-hay="{html.escape(hay)}">'
            f'<button type="button" class="bi-tick" '
            f'data-bi-tick="{html.escape(one.id)}" '
            f'title="{"Put back" if out else "Leave this one out"}">'
            f'<span class="ndt-tick{"" if out else " on"}"></span></button>'
            f'<span class="c">{one.when.strftime("%d %b %Y") if one.when else "undated"}</span>'
            f'<span class="c" title="{html.escape(one.site)}">'
            f'{html.escape(finder.short_site(one.site))}</span>'
            f'<span class="c mono">{html.escape(one.serial)}</span>'
            f'<span class="c rfid" title="{html.escape(one.rfid)}">'
            f'{html.escape(one.rfid)}</span>'
            f'<span class="c">{html.escape(one.asset)}</span>'
            f'<span class="c">{html.escape(one.kind)}</span>'
            f'<span class="c"><span class="bi-status '
            f'{html.escape(one.status.lower())}">{html.escape(one.status_said)}'
            '</span></span>'
            f'<span class="c" title="{html.escape(one.created_by)}">'
            f'{html.escape(one.created_by)}</span></div>')
    remainder = f'{total:,} row{"" if total == 1 else "s"}, all drawn'
    note = ('A ticked row will be deleted. Untick to leave it alone. '
            'Searching never changes the group.')
    n_out = len(gone)
    return (
        '<div class="panel w-full" style="min-width:0">'
        '<div class="ndt-panel-head"><span class="ndt-panel-name">The rows'
        '</span><span class="ndt-panel-note">'
        + html.escape(f'{total:,} found'
                      + (f', {total - n_out:,} still in the group'
                         if n_out else ''))
        + '</span><span class="ndt-panel-acts">'
        '<input class="ndt-look" type="text" data-bi-look '
        'placeholder="Search serial, RFID or who" aria-label="Search rows">'
        + (f'<button type="button" class="ndt-only" data-bi-putback>'
           f'Put {n_out} back</button>' if n_out else '')
        + '</span></div>'
        '<div class="bi-scroll"><div class="bi-rows">'
        f'<div class="bi-rhead"><button type="button" class="bi-tick" '
        f'data-bi-tickall="{"0" if all_on else "1"}" '
        f'title="{"Leave every row out" if all_on else "Put every row back"}">'
        f'<span class="ndt-tick{" on" if all_on else ""}"></span></button>'
        f'{head}</div>'
        + ''.join(rows)
        + '<div class="bi-none" data-bi-nomatch hidden><b>No row matches '
        'that search</b>The search only changes what is drawn here. It does '
        'not change what will be deleted.</div>'
        + ('<div class="bi-none">Nothing is in the group. Widen the dates or '
           'the narrowing.</div>' if not group else '')
        + f'</div></div><div class="bi-rfoot"><span>{html.escape(remainder)}'
        f'</span><span>{html.escape(note)}</span></div></div>')


def _draw_bar(state: Dict):
    bar = state.get('bar')
    if not _alive(bar):
        return
    bar.clear()
    with bar:
        ui.html(_bar_html(len(_deletable(state)), len(state['excluded']),
                          state['whole'], len(state['rows']),
                          state['trouble']))


def _bar_html(n: int, n_out: int, whole: bool, counted: int,
              trouble: str) -> str:
    """The number, and what can be done to it, as markup."""
    words = ('in the group, after ' + f'{n_out:,} left out by hand'
             if n_out else 'inspections in this group')
    if not whole:
        words += f', of {counted:,} Merit counted'
    return (f'<div class="bi-bar"><span class="bi-big">{n:,}</span>'
            f'<span class="bi-bar-words">{html.escape(words)}</span>'
            '<span class="bi-bar-acts">'
            '<button type="button" class="ndt-top-btn" data-bi-export'
            + (' disabled' if not n else '') + '>Export these rows</button>'
            + (f'<button type="button" class="ndt-top-btn bi-danger" '
               f'data-bi-delete{"" if n else " disabled"}>Delete {n:,}...'
               '</button>' if whole else
               '<button type="button" class="ndt-top-btn go" data-bi-find>'
               'Read it again</button>')
            + '</span></div>'
            + ('' if whole else
               '<div class="ndt-warn" style="margin:0 16px 14px">'
               + html.escape(trouble or
                             'Merit did not confirm this is every row.')
               + ' Deleting what did arrive would empty part of the group '
               'and leave the rest, so deleting is withheld until a read '
               'completes. Try again, or narrow the group.</div>'))


def _draw_run(state: Dict):
    run = state['run']
    done = run['done']
    good = sum(1 for _r, ok, _w in done if ok)
    bad = len(done) - good
    to_go = run['total'] - len(done)
    mins = max(1, round(to_go * 0.6 / 60))
    refused = [(r, w) for r, ok, w in done if not ok]
    ui.html(
        '<div class="panel w-full"><div class="ndt-panel-head">'
        '<span class="ndt-panel-name">Deleting</span>'
        f'<span class="ndt-panel-note">{len(done):,} of {run["total"]:,}</span>'
        '<span class="ndt-panel-acts"><button type="button" '
        'class="ndt-run-stop" data-bi-stop>Stop</button></span></div>'
        f'<div class="ndt-run"><span>{html.escape(run["current"])}</span>'
        '<span class="ndt-run-bar"><i style="width:'
        f'{int(len(done) / max(run["total"], 1) * 100)}%"></i></span></div>'
        '<div class="bi-stats">'
        + _stat(good, 'deleted', 'good') + _stat(bad, 'refused', 'bad' if bad else 'faint')
        + _stat(to_go, 'to go', '') + _stat(f'{mins} min', 'left, about', 'faint')
        + '</div>'
        + (('<div class="bi-refused"><div class="bi-refused-head">Refused so '
            'far</div>' + ''.join(
                f'<div class="bi-refusal"><span class="s">'
                f'{html.escape(r.serial or r.id)}</span><span class="w">'
                f'{html.escape(w)}</span></div>' for r, w in reversed(refused))
            + '</div>') if refused else '')
        + '</div>')


def _draw_outcome(state: Dict):
    out = state['outcome']
    done = out['done']
    good = sum(1 for _r, ok, _w in done if ok)
    bad = len(done) - good
    left = out['total'] - len(done)
    refused = [(r, w) for r, ok, w in done if not ok]
    head = f'{good:,} deleted' + (f', {bad:,} refused' if bad else '') \
        + (', then stopped' if out['stopped'] else '')
    ui.html(
        '<div class="panel w-full"><div class="bi-done-head">'
        f'<span class="bi-mark{" bad" if bad or out["stopped"] else ""}">'
        f'{"!" if bad or out["stopped"] else "&#10003;"}</span>'
        f'<div><b>{html.escape(head)}</b><br><span>Every deletion was written '
        'to the server log with its id, serial and rig.</span></div></div>'
        '<div class="bi-stats">'
        + _stat(good, 'deleted', 'good') + _stat(bad, 'refused', 'bad' if bad else 'faint')
        + _stat(left, 'not attempted' if out['stopped'] else 'left over', '')
        + _stat(len(finder.undated(state['rows'])), 'undated, untouched', 'faint')
        + '</div>'
        + (('<div class="bi-refused"><div class="bi-refused-head">Refused, in '
            'Merit\'s words</div>' + ''.join(
                f'<div class="bi-refusal"><span class="s">'
                f'{html.escape(r.serial or r.id)}</span><span class="w">'
                f'{html.escape(w)}</span></div>' for r, w in refused)
            + '</div>') if refused else '')
        + '<div class="bi-bar"><span class="bi-bar-words">Find again to see '
        'what these rigs hold now. This page does not assume the rig is '
        'clear.</span><span class="bi-bar-acts"><button type="button" '
        'class="ndt-top-btn go" data-bi-find>Find again</button></span></div>'
        '</div>')


def _stat(value, label: str, tone: str) -> str:
    shown = f'{value:,}' if isinstance(value, int) else str(value)
    return (f'<div class="bi-stat {tone}"><div class="v">{html.escape(shown)}'
            f'</div><div class="l">{html.escape(label)}</div></div>')


# ----------------------------------------------------------------- deleting

def _confirm(state: Dict):
    group = _deletable(state)
    if not group or not state['whole'] or state['busy']:
        return
    n = len(group)
    n_out = len(state['excluded'])
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(_check_html(_sentence(state), n, n_out))
        typed = ui.input(placeholder=str(n)) \
            .props('outlined dense hide-bottom-space')
        note = ui.html('<div class="bi-typed">The delete button stays inert '
                       'until the number matches.</div>')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancel', on_click=dialog.close).props('flat no-caps')
            go = ui.button(f'Delete {n:,} inspections',
                           on_click=lambda: (dialog.close(),
                                             _delete_all(state, group))) \
                .props('unelevated no-caps').classes('bi-danger')
            go.disable()

        def typed_changed(e):
            text = str(e.value or '').replace(',', '').strip()
            if not text:
                note.content = ('<div class="bi-typed">The delete button '
                                'stays inert until the number matches.</div>')
                go.disable()
            elif text == str(n):
                note.content = ('<div class="bi-typed ok">That matches. The '
                                'button below is live.</div>')
                go.enable()
            else:
                note.content = (f'<div class="bi-typed no">That is not '
                                f'{n:,}.</div>')
                go.disable()

        typed.on_value_change(typed_changed)
    dialog.open()


def _check_html(sentence: str, n: int, n_out: int) -> str:
    """The check before deleting: what goes, and the number to type."""
    return ('<div class="ndt-dlg-title"><span class="bi-mark bad" '
            'style="width:22px;height:22px;font-size:.8rem;margin-right:8px">'
            '!</span>This cannot be undone</div>'
            f'<p class="ndt-dlg-said">{html.escape(sentence)}</p>'
            + (f'<p class="ndt-dlg-said">{n_out:,} row'
               f'{" has" if n_out == 1 else "s have"} been left out by '
               f'hand, so {n:,} will be deleted.</p>' if n_out else '')
            + f'<p class="ndt-dlg-said">Type <b>{n:,}</b> to confirm.</p>')


def _delete_all(state: Dict, group: List[finder.Found]):
    if state['busy'] or not group or not state['whole']:
        return
    state['busy'] = 'deleting'
    # The run's own stop flag, in an object the loop holds. Read off `state`
    # it was cleared by Start over, which set it back to False mid-run: the
    # page said nothing was happening, the Stop button was gone, and the
    # deleting carried on. Reset flips this instead.
    stopper = state['stopper'] = {'stop': False}
    state['run'] = {'total': len(group), 'done': [], 'current': ''}
    state['outcome'] = None
    _draw_right(state)

    async def go():
        api = MeritAPIClient(session.get_auth())
        run = state['run']
        stopped = False
        last = 0.0
        try:
            for one in group:
                if stopper['stop']:
                    stopped = True
                    break
                run['current'] = one.serial or one.id
                ok, said = await asyncio.to_thread(
                    lambda i=one.id: api.delete_bolt_inspection(i))
                run['done'].append((one, ok, said))
                if ok:
                    logger.info(
                        f'Deleted bolt/insert inspection {one.id} '
                        f'({one.serial}, {one.site}'
                        + (f', {one.when:%Y-%m-%d}' if one.when else '') + ')')
                else:
                    logger.warning(f'Merit refused to delete {one.id} '
                                   f'({one.serial}): {said}')
                now = time.monotonic()
                if now - last > 0.25:
                    last = now
                    _draw_right(state)
        finally:
            state['busy'] = ''
        deleted = {r.id for r, ok, _w in run['done'] if ok}
        state['rows'] = [r for r in state['rows'] if r.id not in deleted]
        state['excluded'] = set()
        state['outcome'] = {'done': list(run['done']), 'stopped': stopped,
                            'total': run['total']}
        state['run'] = None
        _draw_right(state)

    asyncio.create_task(go())


# ------------------------------------------------------------------ export

async def _export(state: Dict):
    """
    The inspections in the group as a workbook, built in a worker.

    What goes in is taken here, on the event loop, where the ticks live;
    building and saving it is openpyxl's, and on the loop that was every
    browser on the server waiting for one sheet. A coroutine, so NiceGUI
    awaits it in the page's slot and the download reaches this browser.
    """
    group = list(_deletable(state))
    if not group:
        return
    blob = await asyncio.to_thread(_inspections_sheet, group)
    ui.download(blob,
                f'bolt-insert-inspections-{datetime.now():%Y%m%d-%H%M}.xlsx')


def _inspections_sheet(group) -> bytes:
    """The workbook itself. Off the loop; touches no page."""
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = 'Inspections'
    sheet.append(['Inspected', 'Site', 'Serial', 'RFID', 'Kind', 'Inspection',
                  'Status', 'Created by', 'Confirmed by', 'Merit id'])
    for one in group:
        cells.append(sheet, [
            one.when.strftime('%Y-%m-%d') if one.when else '',
            one.site, one.serial, one.rfid, one.asset, one.kind,
            one.status_said, one.created_by, one.confirmed_by, one.id])
    blob = io.BytesIO()
    book.save(blob)
    return blob.getvalue()


# ---------------------------------------------------------------- the small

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


def _alive(element) -> bool:
    """Whether an element still has a page to be drawn on."""
    if element is None:
        return False
    try:
        element.client
    except RuntimeError:
        return False
    return True
