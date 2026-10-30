"""
Bolts & Inserts, the assets: edit many of them from a sheet.

The inspections are of assets, and the assets have fields somebody needs to
put right in bulk: a marking, an RFID, a material, forty at a time. The way
in is a spreadsheet, because that is what the person already has: one
column is the serial, the other columns are the fields to change, and a
cell with something in it is a change.

The order is the same as deleting, for the same reasons:

    read the assets          every one on the chosen sites, and whole --
                             a sheet against a short list edits the wrong
                             half of a site
    bring the sheet          it is matched by serial and turned into a list
                             of changes, one line each, against what Merit
                             holds now; a cell that already says what Merit
                             says is not a change
    read the sentence        how many changes, to which fields, on how many
                             assets, and what on the sheet could not be used
    type the number          of assets
    apply, checked           each asset is read fresh, changed on a full
                             copy, saved whole, and read back. The read-back
                             is held against the record before: what was
                             asked must have changed, and nothing else may
                             have moved. A field that moves unasked stops
                             the run on the first asset.

That last step is what makes this safe to try. Whether saveBoltInsert is a
patch or a replacement is not known from the outside; the check answers it
on the first asset, and stops before the second if the answer is bad.
"""

import asyncio
import base64
import html
import io
import time
from datetime import datetime
from typing import Dict, List

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.bolts import changes, fields, finder, sheet
from ui import sitepicker
from ui.controls import step_html


def finder_short(name: str) -> str:
    """The site, shortened as the inspections table shortens it."""
    return finder.short_site(name)

WIRING = """<script>
(function () {
  if (window.baWired) { return; }
  window.baWired = true;
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t.closest) { return; }
    var hit = t.closest('button');
    if (hit && hit.disabled) { return; }
    var pairs = ['read', 'blank', 'filled', 'apply', 'stop',
                 'log', 'putback'];
    for (var i = 0; i < pairs.length; i++) {
      if (t.closest('[data-ba-' + pairs[i] + ']')) {
        emitEvent('ba_' + pairs[i], 1); return;
      }
    }
    if (t.closest('[data-ba-pick]')) {
      /* The hidden input is clicked for them: a file input cannot be made
         to look like the buttons beside it. */
      var pick = document.querySelector('[data-ba-file]');
      if (pick) { pick.value = ''; pick.click(); }
      return;
    }
    var el;
    if ((el = t.closest('[data-ba-tickall]'))) {
      /* The header box flips its own state as well as every row's. */
      var on = el.dataset.baTickall === '1';
      document.querySelectorAll('[data-ba-row]').forEach(function (r) {
        r.classList.toggle('out', !on);
        var b = r.querySelector('.ndt-tick');
        if (b) { b.classList.toggle('on', on); }
      });
      var box = el.querySelector('.ndt-tick');
      if (box) { box.classList.toggle('on', on); }
      el.dataset.baTickall = on ? '0' : '1';
      emitEvent('ba_tickall', on ? 1 : 0); return;
    }
    if ((el = t.closest('[data-ba-tick]'))) {
      /* Struck through at once, here; the count on the bar is told after,
         and the row itself is never redrawn. */
      var row = el.closest('[data-ba-row]');
      var out = row.classList.toggle('out');
      var tick = el.querySelector('.ndt-tick');
      if (tick) { tick.classList.toggle('on', !out); }
      el.title = out ? 'Put back' : 'Leave this change out';
      emitEvent('ba_tick', el.dataset.baTick); return;
    }
  });
  /* The search filters what is drawn and nothing else. */
  document.addEventListener('input', function (e) {
    if (!e.target.matches || !e.target.matches('[data-ba-look]')) { return; }
    var want = e.target.value.trim().toLowerCase();
    var shown = 0;
    document.querySelectorAll('[data-ba-row]').forEach(function (r) {
      var ok = !want || (r.dataset.hay || '').indexOf(want) >= 0;
      r.hidden = !ok; if (ok) { shown += 1; }
    });
    var none = document.querySelector('[data-ba-nomatch]');
    if (none) { none.hidden = shown > 0; }
  });
  document.addEventListener('change', function (e) {
    if (!e.target.matches || !e.target.matches('[data-ba-file]')) { return; }
    var file = e.target.files && e.target.files[0];
    if (!file) { return; }
    /* Read here and sent as text: a sheet of changes is small, and the
       upload route is for scans on their way to Merit. */
    var reader = new FileReader();
    reader.onload = function () {
      emitEvent('ba_sheet', {name: file.name, data: reader.result});
    };
    reader.readAsDataURL(file);
  });
})();
</script>"""


def fresh() -> Dict:
    return {'sites': [], 'rows': [], 'read': False, 'whole': False,
            'trouble': '', 'sheet': None, 'sheet_name': '', 'plan': None,
            'left_out': set(),
            'busy': '', 'stop': False, 'run': None, 'outcome': None}


# ------------------------------------------------------------------ building

def build(state: Dict, told=None):
    """
    The two columns of the assets mode, drawn once. Hidden until chosen.

    `told` is called whenever this half's Start over may want to appear or
    go. The button lives on the page's switch row, and this module cannot
    draw it: features do not import each other, and neither do the two
    halves of one page.
    """
    a = state['assets'] = fresh()
    a['told'] = told
    with ui.element('div').classes('bi-cols') as cols:
        with ui.element('div').classes('bi-col'):
            with ui.element('div').classes('panel w-full') \
                    .props('data-tour=bolts-assets-rigs'):
                with ui.element('div').classes('ndt-panel-head'):
                    ui.html('<span class="ndt-panel-name">Which rigs</span>')
                    a['scope_note'] = ui.label('').classes('ndt-panel-note')
                with ui.element('div').classes('bi-body'):
                    with ui.element('div'):
                        ui.html('<div class="bi-label">Rigs</div>')
                        a['picker'] = sitepicker.Picker(
                            sites.options(), [],
                            lambda chosen: _sites_changed(state, chosen))
                        a['picker'].draw()
                    a['read_el'] = ui.element('div')
            with ui.element('div').classes('panel w-full') \
                    .props('data-tour=bolts-sheet'):
                with ui.element('div').classes('ndt-panel-head'):
                    ui.html('<span class="ndt-panel-name">The sheet</span>')
                    a['sheet_note'] = ui.label('').classes('ndt-panel-note')
                with ui.element('div').classes('bi-body'):
                    a['sheet_el'] = ui.element('div')
        a['right'] = ui.element('div').classes('bi-col') \
            .props('data-tour=bolts-assets-results')
    state['assets_cols'] = cols
    _wire(state)
    _draw_read(state)
    _draw_sheet_box(state)
    _draw_right(state)


def _wire(state: Dict):
    on = ui.on
    on('ba_read', lambda _e: _read(state))
    on('ba_blank', lambda _e: _download(state, filled=False))
    on('ba_filled', lambda _e: _download(state, filled=True))
    on('ba_sheet', lambda e: _sheet(state, getattr(e, 'args', None)))
    on('ba_apply', lambda _e: _confirm(state))
    on('ba_stop', lambda _e: stop(state))
    on('ba_log', lambda _e: _log(state))
    on('ba_tick', lambda e: _tick(state, getattr(e, 'args', '')))
    on('ba_tickall', lambda e: _tick_all(state, getattr(e, 'args', 0)))
    on('ba_putback', lambda _e: _put_back(state))


def _wanted(a: Dict):
    """The plan less the changes somebody unticked: what is counted and
    written."""
    plan = a.get('plan')
    if plan is None:
        return None
    return changes.without(plan, a['left_out'])


def _tick(state: Dict, mark):
    mark = str(mark or '')
    if not mark:
        return
    state['assets']['left_out'].symmetric_difference_update({mark})
    _draw_plan_bar(state)


def _tick_all(state: Dict, on):
    a = state['assets']
    plan = a.get('plan')
    if plan is None:
        return
    if on:
        a['left_out'] = set()
    else:
        a['left_out'] = {changes.mark(p, c) for p in plan.to_do
                         for c in p.changes}
    _draw_plan_bar(state)


def _put_back(state: Dict):
    state['assets']['left_out'] = set()
    _draw_right(state)


# ------------------------------------------------------------------ reading

def _sites_changed(state: Dict, chosen: List[str]):
    a = state['assets']
    a['sites'] = list(chosen)
    a['read'], a['rows'], a['whole'] = False, [], False
    a['plan'] = None
    _draw_read(state)
    _draw_right(state)
    _told(state)
    # A sheet already in hand and sites just chosen: read them, rather than
    # sit waiting for a button nobody knows is waiting to be pressed.
    if chosen and a['sheet'] is not None and a['sheet'].ok and not a['busy']:
        _read(state)


def stop(state: Dict):
    """Stop this half's run after the request in flight."""
    a = state.get('assets') or {}
    stopper = a.get('stopper')
    if stopper is not None:
        stopper['stop'] = True
    a['stop'] = True


def _told(state: Dict):
    """Tell the page this half has started, or started over."""
    told = (state.get('assets') or {}).get('told')
    if told is not None:
        told()


def _site_names(a: Dict) -> List[str]:
    """
    The sites, by their own names.

    The picker's label carries the customer in brackets after it, which in
    a sentence somebody reads before typing a number is two words of noise
    per site.
    """
    try:
        by_id = {one.id: one.name or one.label for one in sites.sites()}
    except Exception:                                         # noqa: BLE001
        by_id = {}
    return [by_id.get(s, s) for s in a['sites']]


def _read(state: Dict):
    a = state['assets']
    if a['busy'] or not a['sites']:
        return
    a['busy'] = 'reading'
    a['outcome'] = None
    _draw_read(state)
    _draw_right(state)

    # The sites this read is about, taken now. Read inside the worker it
    # was whatever the picker held by then, and the answer was written back
    # whatever it had become since -- resurrecting the very rows a site
    # change had just cleared, and calling them whole.
    asked_for = list(a['sites'])

    async def go():
        try:
            api = MeritAPIClient(session.get_auth())
            # The reading taken on the thread that searched, beside its rows:
            # that thread's last reading is this search's whatever else the
            # client is doing.
            rows, reading = await asyncio.to_thread(
                lambda: (api.search_bolt_assets(asked_for), api.last_reading))
            if a['sites'] != asked_for:
                logger.info('Bolt asset read dropped: the sites changed '
                            'while it was running.')
                a['busy'] = ''
                _draw_read(state)
                _draw_right(state)
                return
            a['rows'] = rows
            a['whole'] = bool(reading and reading.complete)
            a['trouble'] = (reading.trouble if reading and
                            not reading.complete else '')
            a['read'] = True
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Bolt asset search failed: {exc}')
            a['rows'], a['whole'] = [], False
            a['trouble'] = f'The read failed: {exc}'
            a['read'] = True
        # Held through the planning that follows, not dropped between the
        # two. Cleared here, every guard in this module stood open for the
        # length of the planning: Apply could be pressed against the plan
        # from before the read, and a second read or a second plan could be
        # started on top of this one.
        if a['sheet'] is not None and a['sheet'].ok:
            a['busy'] = 'planning'
            _draw_right(state)
            try:
                await _plan(state)
            finally:
                a['busy'] = ''
        else:
            a['busy'] = ''
        _draw_read(state)
        _draw_sheet_box(state)
        _draw_right(state)
        _told(state)

    asyncio.create_task(go())


async def _download(state: Dict, filled: bool):
    a = state['assets']
    names = sites.options()
    rows = a['rows'] if filled else []
    # Built in a worker. Twelve hundred assets is a workbook openpyxl takes a
    # noticeable while over, and on the event loop that while is every other
    # browser on the server standing still. The handler is a coroutine so
    # NiceGUI keeps it in the page's slot, and the download goes to the right
    # browser after the wait.
    blob = await asyncio.to_thread(sheet.write, rows, names)
    stamp = datetime.now().strftime('%Y%m%d-%H%M')
    ui.download(blob, f'bolt-insert-assets-{stamp}.xlsx' if filled
                else 'bolt-insert-assets-template.xlsx')
    a['took_sheet'] = True
    _draw_sheet_box(state)


# ---------------------------------------------------------------- the sheet

def _sheet(state: Dict, said):
    a = state['assets']
    if not isinstance(said, dict) or a['busy']:
        return
    raw = str(said.get('data') or '')
    try:
        blob = base64.b64decode(raw.split(',', 1)[-1])
    except Exception as exc:                                  # noqa: BLE001
        a['sheet'] = sheet.Read(False, f'That file could not be read: {exc}')
        _draw_sheet_box(state)
        return
    a['sheet'] = sheet.read(blob)
    a['sheet_name'] = str(said.get('name') or 'the sheet')
    a['plan'] = None
    a['outcome'] = None
    a['left_out'] = set()
    _draw_sheet_box(state)
    if a['sheet'].ok and not a['read'] and a['sites'] and not a['busy']:
        # Nothing can be said about a sheet until the assets are read, and a
        # sheet arriving is somebody asking for that. Reading changes
        # nothing, so it does not wait to be asked twice.
        _read(state)
        return
    if a['sheet'].ok and a['read']:
        a['busy'] = 'planning'
        _draw_right(state)

        async def go():
            try:
                await _plan(state)
            finally:
                a['busy'] = ''
            _draw_right(state)

        asyncio.create_task(go())
    else:
        _draw_right(state)


#: Records read at once. The client runs six requests in parallel; a batch
#: is four rounds of that, which is often enough to move the line and rarely
#: enough that redrawing the column is not the cost of the read.
AT_A_TIME = 24


async def _plan(state: Dict):
    """
    Match the sheet to the assets, then read each matched asset whole and
    diff it. Whole records, because a search row does not carry most of the
    fields and a change is only a change against what Merit holds now.

    A batch at a time, in parallel. One at a time, two hundred and forty
    rows was two hundred and forty round trips end to end, and the column
    was redrawn every fifth of them.
    """
    a = state['assets']
    read = a['sheet']
    if read is None or not read.ok:
        return
    plan = changes.match(read.rows, a['rows'])
    # A Stop pressed on an earlier run left this set, and the loop below
    # then read nothing at all: every asset kept an empty diff and the
    # panel said "nothing on the sheet changes anything", which was untrue.
    a['stop'] = False
    api = MeritAPIClient(session.get_auth())
    waiting = list(plan.matched)
    done = 0
    while waiting and not a['stop']:
        batch, waiting = waiting[:AT_A_TIME], waiting[AT_A_TIME:]
        records = await asyncio.to_thread(
            lambda b=batch: api.spread(
                [(lambda i=p.asset_id: api.get_bolt_asset(i)) for p in b]))
        for planned, record in zip(batch, records):
            if record:
                changes.settle(planned, record)
        done += len(batch)
        a['planning'] = (done, len(plan.matched))
        if waiting:
            _draw_right(state)
    a['plan'] = plan


# ----------------------------------------------------------------- applying

def _confirm(state: Dict):
    a = state['assets']
    plan = _wanted(a)
    if plan is None or not plan.to_do or not a['whole'] or a['busy']:
        return
    n = len(plan.to_do)
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html('<div class="ndt-dlg-title"><span class="bi-mark bad" '
                'style="width:22px;height:22px;font-size:.8rem;margin-right:8px">'
                '!</span>Change these assets in Merit</div>'
                f'<p class="ndt-dlg-said">{html.escape(changes.sentence(plan, _site_names(a)))}</p>'
                # Only what is about to happen. What the sheet asked for and
                # could not have is on the panel behind this, and in the
                # moment before typing a number it is somebody else's news.
                + '<p class="ndt-dlg-said">Each asset is read, changed on a '
                'full copy, saved, and read back. If Merit changes anything '
                'that was not asked for, the run stops on that asset.</p>'
                f'<p class="ndt-dlg-said">Type <b>{n:,}</b> to confirm.</p>')
        typed = ui.input(placeholder=str(n)) \
            .props('outlined dense hide-bottom-space')
        note = ui.html('<div class="bi-typed">The button stays inert until '
                       'the number matches.</div>')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancel', on_click=dialog.close).props('flat no-caps')
            go = ui.button(f'Change {n:,} assets',
                           on_click=lambda: (dialog.close(),
                                             _apply(state, plan))) \
                .props('unelevated no-caps').classes('bi-danger')
            go.disable()

        def typed_changed(e):
            text = str(e.value or '').replace(',', '').strip()
            if text == str(n):
                note.content = ('<div class="bi-typed ok">That matches. The '
                                'button below is live.</div>')
                go.enable()
            else:
                note.content = ('<div class="bi-typed">The button stays inert '
                                'until the number matches.</div>' if not text
                                else f'<div class="bi-typed no">That is not '
                                     f'{n:,}.</div>')
                go.disable()

        typed.on_value_change(typed_changed)
    dialog.open()


def _apply(state: Dict, plan=None):
    a = state['assets']
    plan = plan if plan is not None else _wanted(a)
    if a['busy'] or plan is None or not plan.to_do or not a['whole']:
        return
    a['busy'] = 'applying'
    # The run's own stop flag, in an object the loop holds, for the reason
    # the deleting side has one: Start over cleared the dict the loop read
    # it from and the run carried on writing.
    stopper = a['stopper'] = {'stop': False}
    a['run'] = {'total': len(plan.to_do), 'done': [], 'current': '',
                'halted': ''}
    _draw_right(state)

    async def go():
        api = MeritAPIClient(session.get_auth())
        run = a['run']
        stopped = False
        last = 0.0
        try:
            for planned in plan.to_do:
                if stopper['stop']:
                    stopped = True
                    break
                run['current'] = planned.serial
                outcome = await asyncio.to_thread(
                    lambda p=planned: _change_one(api, p))
                run['done'].append(outcome)
                if outcome[1] == 'drifted':
                    # Merit moved something nobody asked it to. This is the
                    # answer to the open question, and it is the wrong one:
                    # nothing further is sent.
                    run['halted'] = outcome[2]
                    break
                now = time.monotonic()
                if now - last > 0.25:
                    last = now
                    _draw_right(state)
        finally:
            a['busy'] = ''
        a['outcome'] = {'done': list(run['done']), 'stopped': stopped,
                        'halted': run['halted'], 'total': run['total']}
        a['run'] = None
        _draw_right(state)

    asyncio.create_task(go())


def _change_one(api, planned: changes.Planned):
    """
    One asset: read fresh, change on a full copy, save whole, read back,
    check. Returns (planned, how, why): how is done, refused, drifted or
    unread.
    """
    before = api.get_bolt_asset(planned.asset_id)
    if not before:
        return planned, 'unread', 'Merit would not give the asset back'
    asked = {c.field.key: c.after for c in planned.changes}
    ok, said = api.save_bolt_asset(fields.to_save(before, asked))
    if not ok:
        logger.warning(f'Merit refused to change {planned.asset_id} '
                       f'({planned.serial}): {said}')
        return planned, 'refused', said
    after = api.get_bolt_asset(planned.asset_id)
    if not after:
        return planned, 'unread', 'Saved, but Merit would not give it back to check'
    wrong = changes.verify(before, after, planned.changes)
    # Against the record as it was a moment ago, not as it was when the
    # sheet was planned: if somebody else moved the asset in between, the
    # log should say what this run actually wrote over.
    landed = changes.diff_said(before, asked)
    logger.info(f'Changed bolt/insert asset {planned.asset_id} '
                f'({planned.serial}): ' + '; '.join(landed)
                + (' -- BUT ' + '; '.join(wrong) if wrong else ''))
    if wrong:
        return planned, 'drifted', '; '.join(wrong)
    return planned, 'done', ''


def _log(state: Dict):
    """What changed, as a sheet: serial, field, before, after, result."""
    a = state['assets']
    out = a.get('outcome')
    if not out:
        return
    from openpyxl import Workbook
    book = Workbook()
    page = book.active
    page.title = 'What changed'
    page.append(['Serial', 'Site', 'Field', 'Before', 'After', 'Result',
                 'Note'])
    for planned, how, why in out['done']:
        for c in planned.changes:
            page.append([planned.serial, planned.site, c.field.label,
                         fields.shown(c.field, c.before),
                         fields.shown(c.field, c.after), how, why])
    blob = io.BytesIO()
    book.save(blob)
    ui.download(blob.getvalue(),
                f'bolt-insert-changes-{datetime.now():%Y%m%d-%H%M}.xlsx')


def reset(state: Dict):
    """Start over, from the switch's own row."""
    a = state['assets']
    held = {k: a.get(k) for k in ('picker', 'right', 'read_el', 'sheet_el',
                                  'scope_note', 'sheet_note', 'told')}
    a.clear()
    a.update(fresh())
    a.update(held)
    a['stopper'] = None
    if a['picker'] is not None:
        a['picker'].set([])
    _draw_read(state)
    _draw_sheet_box(state)
    _draw_right(state)


def started(state: Dict) -> bool:
    """Whether there is anything to start over from."""
    a = state.get('assets') or {}
    return bool(a.get('read') or a.get('sites'))


# ------------------------------------------------------------------ drawing

def _draw_read(state: Dict):
    a = state['assets']
    box = a.get('read_el')
    if not _alive(box):
        return
    box.clear()
    n = len(a['sites'])
    with box:
        waiting = a['sheet'] is not None and a['sheet'].ok and not a['read']
        if a['busy'] == 'reading':
            words = 'Reading every asset on the chosen rigs...'
        elif not n:
            words = ('A sheet is in hand. Choose a rig and the assets are '
                     'read.' if waiting else 'Choose a rig first.')
        elif a['read']:
            words = (f'{len(a["rows"]):,} assets read. Reading changes '
                     'nothing.')
        else:
            words = 'Reading changes nothing.'
        label = ('Reading the assets...' if a['busy'] == 'reading' else
                 'Read again' if a['read'] else 'Read the assets')
        ui.html(f'<button type="button" class="ndt-top-btn go bi-find'
                f'{" busy" if a["busy"] == "reading" else ""}" '
                f'data-ba-read{" disabled" if not n or a["busy"] else ""}>'
                + (('<span class="ndt-spinner"></span>'
                    if a['busy'] == 'reading' else '') + label)
                + f'</button><div class="bi-precount">{html.escape(words)}'
                '</div>')
    note = a.get('scope_note')
    if _alive(note):
        note.text = f'{n} rig{"" if n == 1 else "s"}'


def _draw_sheet_box(state: Dict):
    """
    Three steps, each filled once it has been done.

    Step 2 happens in Excel, where this page cannot see it, so it is
    treated as done once a sheet has been taken -- which is the only claim
    about it this page can honestly make, and is at least no longer a claim
    made before anything has happened.
    """
    a = state['assets']
    box = a.get('sheet_el')
    if not _alive(box):
        return
    box.clear()
    read = a['sheet']
    got = read is not None
    # Neither button downloads without a click, so a sheet having been
    # taken is knowable; what somebody then typed into it is not.
    took = bool(a.get('took_sheet'))
    with box:
        ui.html(
            '<div class="ba-step">' + step_html(1, took) +
            '<div class="ba-step-body">'
            '<div class="ba-step-name">Get a sheet</div>'
            '<div class="ba-acts">'
            + (f'<button type="button" class="ndt-top-btn go" data-ba-filled>'
               f'These {len(a["rows"]):,} assets</button>'
               if a['read'] and a['rows'] else '')
            + '<button type="button" class="ndt-only" data-ba-blank>'
            'Blank, with the columns</button></div>'
            + ('<div class="bi-note faint">The filled one carries what '
               'Merit already knows of each asset. Every other column is '
               'empty.</div>' if a['read'] and a['rows'] else
               '<div class="bi-note faint">Read the assets first for a sheet '
               'with them already in it.</div>')
            + '</div></div>'

            '<div class="ba-step">' + step_html(2, took) +
            '<div class="ba-step-body">'
            '<div class="ba-step-name">Fill in what should change</div>'
            '<div class="ba-rules">'
            '<div><b>Serial</b> says which asset a row is about.</div>'
            '<div>A <b>blank</b> cell leaves that field alone.</div>'
            '<div>A cell holding just <b>-</b> clears the field.</div>'
            '<div>Columns this page does not know are ignored, and named '
            'when the sheet comes back.</div>'
            '</div></div></div>'

            '<div class="ba-step">' + step_html(3, got) +
            '<div class="ba-step-body">'
            '<div class="ba-step-name">Bring it back</div>'
            '<input type="file" accept=".xlsx" data-ba-file hidden>'
            '<div class="ba-acts"><button type="button" '
            'class="ndt-top-btn" data-ba-pick>'
            + ('Choose another sheet' if got else 'Choose a filled sheet')
            + '</button></div>'
            + (_sheet_said(a, read) if got else '')
            + '</div></div>')
    note = a.get('sheet_note')
    if _alive(note):
        note.text = ('none yet' if read is None else
                     ('unreadable' if not read.ok else
                      f'{len(read.rows)} row{"" if len(read.rows) == 1 else "s"}'))


def _sheet_said(a: Dict, read) -> str:
    """
    What came of the sheet, under the button that took it.

    The columns somebody filled in, not the columns the sheet has. The
    sheet this page hands out carries all nineteen, and listing them back
    was the page reciting its own template rather than saying what was
    asked of it.
    """
    name = html.escape(a['sheet_name'])
    if not read.ok:
        return ('<div class="ba-sheet bad">'
                f'<span class="ba-sheet-name">{name}</span>'
                f'<span class="ba-sheet-count">{html.escape(read.trouble)}'
                '</span></div>')
    n = len(read.rows)
    filled = read.filled
    out = ['<div class="ba-sheet">'
           f'<span class="ba-sheet-name">{name}</span>'
           f'<span class="ba-sheet-count">{n:,} row'
           f'{"" if n == 1 else "s"} with something to change</span>']
    if filled:
        out.append('<div class="ba-sheet-row"><b>Filling in</b>'
                   '<span class="ba-sheet-cols">' + ''.join(
                       f'<span class="ba-col">{html.escape(f.label)}</span>'
                       for f in filled) + '</span></div>')
    if read.ignored:
        out.append('<div class="ba-sheet-row"><b>Ignoring</b>'
                   '<span class="ba-sheet-cols">' + ''.join(
                       f'<span class="ba-col off">{html.escape(one)}</span>'
                       for one in read.ignored) + '</span></div>')
    trouble = []
    if read.blank_serials:
        trouble.append(f'{read.blank_serials:,} rows have no serial and are '
                       'skipped')
    if read.problems:
        trouble.append(f'{len(read.problems):,} cells could not be read')
    if trouble:
        out.append('<span class="ba-sheet-note">'
                   + html.escape('; '.join(trouble)) + '.</span>')
    return ''.join(out) + '</div>'


def _draw_right(state: Dict):
    a = state['assets']
    right = a.get('right')
    if not _alive(right):
        return
    right.clear()
    with right:
        if a['busy'] == 'reading':
            ui.html('<div class="panel w-full"><div class="ndt-busy" '
                    'style="padding:22px 16px"><span class="ndt-spinner">'
                    '</span><span>Reading assets from Merit...</span></div></div>')
            return
        if a['busy'] == 'planning':
            done, whole = a.get('planning', (0, 0))
            ui.html('<div class="panel w-full"><div class="ndt-busy" '
                    'style="padding:22px 16px"><span class="ndt-spinner">'
                    f'</span><span>Reading the matched assets in full, '
                    f'{done} of {whole}...</span></div></div>')
            return
        if a['busy'] == 'applying' and a['run']:
            _draw_run(state)
            return
        if a['outcome']:
            _draw_outcome(state)
            return
        if not a['read']:
            ui.html('<div class="bi-empty"><div class="bi-empty-head">'
                    'Nothing read yet</div><p>Choose rigs and read the '
                    'assets. Then get a sheet, fill in what should change, '
                    'and bring it back. Nothing is changed until the number '
                    'is typed.</p></div>')
            return
        _draw_read_summary(state)
        if a['sheet'] is not None and a['sheet'].ok and a['plan'] is not None:
            _draw_plan(state)


def _draw_read_summary(state: Dict):
    a = state['assets']
    ui.html(_summary_html(a['rows'], _site_names(a), a['whole'],
                          a['trouble']))


def _summary_html(rows: List[Dict], site_names: List[str], whole: bool,
                  trouble: str) -> str:
    """How many assets were read, of which kinds, as markup."""
    n = len(rows)
    kinds = {}
    for row in rows:
        kinds[row.get('assetType')] = kinds.get(row.get('assetType'), 0) + 1
    words = ', '.join(f'{c:,} {fields.shown(fields.FIELDS[0], k).lower()}s'
                      for k, c in sorted(kinds.items(),
                                         key=lambda kv: str(kv[0])))
    return ('<div class="panel w-full"><div class="bi-bar">'
            f'<span class="bi-big">{n:,}</span><span class="bi-bar-words">'
            f'assets on {html.escape(" and ".join(site_names))}'
            + (f' ({html.escape(words)})' if words else '') + '</span></div>'
            + ('' if whole else
               '<div class="ndt-warn" style="margin:0 16px 14px">'
               + html.escape(trouble or 'Merit did not confirm this is '
                                        'every asset.')
               + ' A sheet against a short list would edit the wrong half '
               'of a rig, so nothing can be applied until a read '
               'completes.</div>')
            + '</div>')


def _draw_plan(state: Dict):
    a = state['assets']
    plan = a['plan']
    gone = a['left_out']
    lines = _plan_lines(plan, gone)
    notes = _plan_notes(plan, a['sheet'])
    all_on = not gone
    n_out = len(gone)
    with ui.element('div').classes('panel w-full'):
        _draw_plan_body(state, plan, lines, notes, all_on, n_out)
        a['plan_bar'] = ui.element('div')
        _draw_plan_bar(state)


def _plan_lines(plan, gone) -> List[str]:
    """One line of markup per change, struck through where left out."""
    lines = []
    for p in plan.to_do:
        for c in p.changes:
            mark = changes.mark(p, c)
            out = mark in gone
            was = fields.shown(c.field, c.before)
            now = fields.shown(c.field, c.after)
            hay = ' '.join((p.serial, p.site, c.field.label, was,
                            now)).lower()
            lines.append(
                f'<div class="ba-change{" out" if out else ""}" '
                f'data-ba-row="{html.escape(mark)}" '
                f'data-hay="{html.escape(hay)}">'
                f'<button type="button" class="ba-tick" '
                f'data-ba-tick="{html.escape(mark)}" '
                f'title="{"Put back" if out else "Leave this change out"}">'
                f'<span class="ndt-tick{"" if out else " on"}"></span>'
                '</button>'
                f'<span class="s" title="{html.escape(p.serial)}">'
                f'{html.escape(p.serial)}</span>'
                f'<span class="w" title="{html.escape(p.site)}">'
                f'{html.escape(finder_short(p.site))}</span>'
                f'<span class="f">{html.escape(c.field.label)}</span>'
                f'<span class="was" title="{html.escape(was)}">'
                f'{html.escape(was)}</span>'
                f'<span class="now" title="{html.escape(now)}">'
                f'{html.escape(now)}</span>'
                '</div>')
    return lines


def _plan_notes(plan, read) -> List[str]:
    """What on the sheet could not be used, a line each."""
    notes = []
    for row in plan.unmatched:
        notes.append(f'line {row.line}: {row.serial} is not an asset on '
                     'these rigs')
    for doubt in plan.ambiguous:
        notes.append(f'line {doubt.row.line}: {doubt.why}')
    notes.extend(read.problems)
    for p in plan.already_so:
        notes.append(f'line {p.line}: {p.serial} already says what Merit '
                     'holds; nothing to change')
    return notes


def _draw_plan_body(state, plan, lines, notes, all_on, n_out):
    """Everything above the bar: the head, the sentence, the changes."""
    a = state['assets']
    ui.html(_plan_body_html(plan, _wanted(a), _site_names(a), lines, notes,
                            all_on, n_out))


def _plan_body_html(plan, wanted, site_names, lines, notes, all_on,
                    n_out) -> str:
    """The head, the sentence and the changes, as markup."""
    return (
        '<div class="ndt-panel-head">'
        '<span class="ndt-panel-name">What the sheet asks</span>'
        f'<span class="ndt-panel-note">{plan.change_count:,} change'
        f'{"" if plan.change_count == 1 else "s"} on '
        f'{len(plan.to_do):,} asset'
        f'{"" if len(plan.to_do) == 1 else "s"}</span>'
        '<span class="ndt-panel-acts">'
        '<input class="ndt-look" type="text" data-ba-look '
        'placeholder="Search serial, field or value" '
        'aria-label="Search the changes">'
        + (f'<button type="button" class="ndt-only" data-ba-putback>'
           f'Put {n_out} back</button>' if n_out else '')
        + '</span></div>'
        f'<p class="bi-sentence" style="padding:12px 16px 6px">'
        f'{html.escape(changes.sentence(wanted, site_names))}</p>'
        + (('<div class="ba-asides">' + ''.join(
            f'<div>{html.escape(one)}</div>'
            for one in changes.asides(plan)) + '</div>')
           if changes.asides(plan) else '')
        + (f'<div class="ba-head"><button type="button" class="ba-tick" '
           f'data-ba-tickall="{"0" if all_on else "1"}" '
           f'title="{"Leave every change out" if all_on else "Put them back"}">'
           f'<span class="ndt-tick{" on" if all_on else ""}"></span></button>'
           '<span>Serial</span><span>Rig</span><span>Field</span>'
           '<span>Now</span><span>Becomes</span></div>' if lines else '')
        + '<div class="bi-scroll">' + ''.join(lines)
        + ('<div class="bi-none" data-ba-nomatch hidden><b>No change matches '
           'that search</b>The search only changes what is drawn here.</div>'
           if lines else '')
        + ('' if lines else '<div class="bi-none"><b>Nothing on the sheet '
                            'changes anything</b>Every cell already says '
                            'what Merit holds.</div>')
        + '</div>'
        + (('<div class="ba-notes"><div class="ba-notes-head">Not used, and '
            'why</div>' + ''.join(
                f'<div>{html.escape(w)}</div>' for w in notes) + '</div>')
           if notes else ''))


def _draw_plan_bar(state: Dict):
    """
    The number and the button, redrawn on their own when a tick moves.

    Its own element because a tick must not rebuild the list underneath the
    hand that ticked it, and the browser has already struck the row through.
    """
    a = state['assets']
    bar = a.get('plan_bar')
    if not _alive(bar) or a.get('plan') is None:
        return
    wanted = _wanted(a)
    bar.clear()
    with bar:
        ui.html(_plan_bar_html(len(wanted.to_do), len(a['left_out']),
                               a['whole']))


def _plan_bar_html(n: int, n_out: int, whole: bool) -> str:
    """The number of assets to change, and the button, as markup."""
    return (
        f'<div class="bi-bar"><span class="bi-big">{n:,}</span>'
        '<span class="bi-bar-words">assets to change'
        + (f', after {n_out:,} change{"" if n_out == 1 else "s"} left '
           'out by hand' if n_out else '') + '</span>'
        '<span class="bi-bar-acts">'
        + (f'<button type="button" class="ndt-top-btn bi-danger" '
           f'data-ba-apply{"" if n and whole else " disabled"}>'
           f'Change {n:,}...</button>')
        + '</span></div>')


def _draw_run(state: Dict):
    a = state['assets']
    run = a['run']
    done = run['done']
    good = sum(1 for _p, how, _w in done if how == 'done')
    bad = len(done) - good
    ui.html(
        '<div class="panel w-full"><div class="ndt-panel-head">'
        '<span class="ndt-panel-name">Changing</span>'
        f'<span class="ndt-panel-note">{len(done):,} of {run["total"]:,}</span>'
        '<span class="ndt-panel-acts"><button type="button" '
        'class="ndt-run-stop" data-ba-stop>Stop</button></span></div>'
        f'<div class="ndt-run"><span>{html.escape(run["current"])}</span>'
        '<span class="ndt-run-bar"><i style="width:'
        f'{int(len(done) / max(run["total"], 1) * 100)}%"></i></span></div>'
        '<div class="bi-stats">' + _stat(good, 'changed and checked', 'good')
        + _stat(bad, 'not changed', 'bad' if bad else 'faint')
        + _stat(run['total'] - len(done), 'to go', '') + '</div></div>')


def _draw_outcome(state: Dict):
    a = state['assets']
    out = a['outcome']
    done = out['done']
    good = [d for d in done if d[1] == 'done']
    bad = [d for d in done if d[1] != 'done']
    head = f'{len(good):,} changed and checked'
    if bad:
        head += f', {len(bad):,} not'
    if out['halted']:
        head += ', then stopped by the check'
    elif out['stopped']:
        head += ', then stopped'
    ui.html(
        '<div class="panel w-full"><div class="bi-done-head">'
        f'<span class="bi-mark{" bad" if bad or out["halted"] else ""}">'
        f'{"!" if bad or out["halted"] else "&#10003;"}</span>'
        f'<div><b>{html.escape(head)}</b><br><span>Every change was written '
        'to the server log with the asset, the field, before and after.'
        '</span></div></div>'
        + (('<div class="ndt-warn" style="margin:0 16px 12px"><b>Merit '
            'changed something that was not asked for, so the run stopped.'
            '</b> ' + html.escape(out['halted']) + ' This is the answer to '
            'whether a save is a patch or a replacement, and it is the '
            'wrong one: nothing further was sent.</div>')
           if out['halted'] else '')
        + '<div class="bi-stats">' + _stat(len(good), 'changed', 'good')
        + _stat(len(bad), 'not changed', 'bad' if bad else 'faint')
        + _stat(out['total'] - len(done), 'not attempted', '') + '</div>'
        + (('<div class="bi-refused"><div class="bi-refused-head">Not '
            'changed, and why</div>' + ''.join(
                f'<div class="bi-refusal"><span class="s">'
                f'{html.escape(p.serial)}</span><span class="w">'
                f'{html.escape(how)}: {html.escape(why)}</span></div>'
                for p, how, why in bad) + '</div>') if bad else '')
        + '<div class="bi-bar"><span class="bi-bar-words">Read again to see '
        'what the assets hold now.</span><span class="bi-bar-acts">'
        '<button type="button" class="ndt-top-btn" data-ba-log>Download '
        'what changed</button>'
        '<button type="button" class="ndt-top-btn go" data-ba-read>Read '
        'again</button></span></div></div>')


def _stat(value, label: str, tone: str) -> str:
    shown = f'{value:,}' if isinstance(value, int) else str(value)
    return (f'<div class="bi-stat {tone}"><div class="v">{html.escape(shown)}'
            f'</div><div class="l">{html.escape(label)}</div></div>')


def _alive(element) -> bool:
    if element is None:
        return False
    try:
        element.client
    except RuntimeError:
        return False
    return True
