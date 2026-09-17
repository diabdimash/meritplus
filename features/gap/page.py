"""
Inspection Gap Analysis: what changed on a site since last time.

Merit holds every inspection and shows them one at a time. The question
somebody actually has -- "what is worse on this rig than it was?" -- needs
two inspections side by side for every joint, and answering it by hand is
a morning with a notepad.

Pick a site. Every inspection on it is read once, grouped by riser, and
the newest two of each are compared sub-component by sub-component. What
comes back is one row per joint, worst first, saying what moved; opening a
row shows every part. Tick the joints that belong in the report, and export.

Two columns, like the other tools. The left names what is being looked at;
the right is what came of it. Reading asks Merit once for the inspection
list and twice per joint for the detail, in batches, with the count moving
as they land.

This page only reads. Nothing here writes to Merit, deletes anything or
uploads anything, which is why there is no typed confirmation anywhere in
it -- the worst a wrong click costs is a workbook somebody throws away.

The rows are one block of markup with one delegated handler, and opening a
row is a class the browser toggles: the detail is drawn with the row and
hidden, so expanding forty joints costs no round trips. Nothing here runs
JavaScript from the server, because a background task has no page to run it
in; the notes a task changes are elements it holds.
"""

import asyncio
import html
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from domain import catalog
from domain import comparison as compare
from features.gap import export, look
from ui import blocks, inspection_form, record_window, sitepicker
from ui.layout import app_shell, require_sign_in

#: Risers per batch. Each costs two requests and the client runs six at
#: once, so twelve is four rounds -- often enough to move the count, rarely
#: enough that redrawing the column is the cost of the read.
AT_A_TIME = 12

#: The browser's half: one delegated handler for the whole page, and a row
#: search that never leaves the browser.
WIRING = """<script>
(function () {
  if (window.igWired) { return; }
  window.igWired = true;
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t.closest) { return; }
    var hit = t.closest('button');
    if (hit && hit.disabled) { return; }
    var el;
    /* The tick sits inside the row, and the row opens on click. Answer the
       tick first and stop, or leaving a joint out would also open it. */
    if ((el = t.closest('[data-ig-tick]'))) {
      var row = el.closest('[data-ig-row]');
      var out = row.classList.toggle('out');
      var tick = el.querySelector('.ndt-tick');
      if (tick) { tick.classList.toggle('on', !out); }
      el.title = out ? 'Put back' : 'Leave this one out';
      emitEvent('ig_tick', el.dataset.igTick);
      e.stopPropagation();
      return;
    }
    /* The dates open the two inspections they name. Answered before the
       row, which opens on click, and stopped, or opening the form would
       unfold the summary underneath it at the same time. */
    if ((el = t.closest('[data-ig-form]'))) {
      emitEvent('ig_form', el.dataset.igForm);
      e.stopPropagation();
      return;
    }
    if ((el = t.closest('[data-ig-tickall]'))) {
      var on = el.dataset.igTickall === '1';
      document.querySelectorAll('[data-ig-row]').forEach(function (r) {
        r.classList.toggle('out', !on);
        var b = r.querySelector('.ndt-tick');
        if (b) { b.classList.toggle('on', on); }
      });
      var box = el.querySelector('.ndt-tick');
      if (box) { box.classList.toggle('on', on); }
      el.dataset.igTickall = on ? '0' : '1';
      el.title = on ? 'Leave every joint out' : 'Put every joint back';
      emitEvent('ig_tickall', on ? 1 : 0);
      e.stopPropagation();
      return;
    }
    /* Opening a row is the browser's business alone. The detail is already
       drawn underneath it. */
    if ((el = t.closest('[data-ig-open]'))) {
      el.closest('[data-ig-row]').classList.toggle('open');
      return;
    }
    var pairs = [['ig-read', 'ig_read'], ['ig-stop', 'ig_stop'],
                 ['ig-reset', 'ig_reset'], ['ig-export', 'ig_export'],
                 ['ig-putback', 'ig_putback']];
    for (var i = 0; i < pairs.length; i++) {
      if (t.closest('[data-' + pairs[i][0] + ']')) {
        emitEvent(pairs[i][1], 1); return;
      }
    }
  });
  document.addEventListener('input', function (e) {
    var t = e.target;
    if (!t.matches || !t.matches('[data-ig-look]')) { return; }
    var want = t.value.trim().toLowerCase();
    var shown = 0;
    document.querySelectorAll('[data-ig-row]').forEach(function (r) {
      var ok = !want || (r.dataset.hay || '').indexOf(want) >= 0;
      r.hidden = !ok; if (ok) { shown += 1; }
    });
    var none = document.querySelector('[data-ig-nomatch]');
    if (none) { none.hidden = shown > 0; }
  });
})();
</script>"""


def _fresh() -> Dict:
    return {'sites': [], 'confirmed_only': True,
            'pairing': None, 'gaps': [], 'out': set(),
            'found': False, 'stopped': False, 'trouble': '',
            'busy': '', 'stopper': None, 'step': (0, 0)}


def create_gap_page():
    """Compose the page."""
    if not require_sign_in():
        return
    app_shell('Inspection Gap Analysis',
              'Compare each joint on a site against its own previous '
              'inspection, and export what moved.', current='/gap')
    # The picker's stylesheet carries the tick box as well as the picker, and
    # this page draws its own ticks in its own markup from the same rules.
    # The inspection form's own assets, because a joint's dates open it
    # here as well as on the analytics page. From one name: adding its
    # parts by hand is how this page came to have the stylesheet and not
    # the zoom engine, and a photograph opened onto a viewer with nothing
    # behind it.
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + '</style>'
                     + look.CSS + inspection_form.head_html())
    ui.add_body_html(sitepicker.JS + WIRING + inspection_form.body_html())

    state: Dict = _fresh()
    with ui.element('div').classes('page-width w-full'):
        with ui.element('div').classes('ig-cols'):
            with ui.element('div').classes('ig-col'):
                _site_panel(state)
                _read_panel(state)
            state['right'] = ui.element('div').classes('ig-col')
    _wire(state)
    _draw_find(state)
    _draw_right(state)


def _wire(state: Dict):
    on = ui.on
    on('ig_read', lambda _e: _read(state))
    on('ig_stop', lambda _e: _stop(state))
    on('ig_reset', lambda _e: _reset(state))
    on('ig_export', lambda _e: _export(state))
    on('ig_tick', lambda e: _tick(state, getattr(e, 'args', '')))
    on('ig_tickall', lambda e: _tick_all(state, getattr(e, 'args', 0)))
    on('ig_putback', lambda _e: _put_back(state))
    on('ig_form', lambda e: _open_form(state, getattr(e, 'args', '')))
    # Returned, not started: NiceGUI awaits a coroutine an event
    # handler hands back, inside the client's context, which is what
    # gives the dialog at the end of it a slot to be built in.


def _alive(element) -> bool:
    """
    Whether an element still has a page under it.

    A background task can outlive the browser that started it. Drawing into
    an element whose client has gone raises from inside the task, which
    takes the rest of the handler with it.
    """
    if element is None:
        return False
    try:
        element.client                                    # noqa: B018
    except Exception:                                     # noqa: BLE001
        return False
    return True


# ------------------------------------------------------------ the left column

def _site_panel(state: Dict):
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Which site</span>')
            state['site_note'] = ui.label('').classes('ndt-panel-note')
        with ui.element('div').classes('ig-body'):
            ui.html('<div class="ig-label">Sites</div>')
            # The house picker, the same one the NDT loader and the bolts
            # page use. It draws itself, and tells us after.
            state['picker'] = sitepicker.Picker(
                sites.options(), [],
                lambda chosen: _sites_changed(state, chosen),
                empty_words='No site chosen. Nothing can be compared.')
            state['picker'].draw()
            # Quasar, and outside anything that redraws: a checkbox rebuilt
            # under the pointer loses the click that was being made.
            state['confirmed_box'] = ui.checkbox(
                'Confirmed inspections only',
                value=True,
                on_change=lambda e: _confirmed_changed(state, e.value)) \
                .props('dense size=xs')
            ui.html(
                '<div class="ig-note faint">A rejected inspection is never '
                'used either way. Untick to include drafts and pending '
                'records, which on a rig mid-campaign are often the newest '
                'thing there is.</div>')


def _read_panel(state: Dict):
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Read and compare</span>')
            state['find_note'] = ui.label('').classes('ndt-panel-note')
        with ui.element('div').classes('ig-body'):
            state['find_el'] = ui.element('div').classes('ig-find')


def _draw_find(state: Dict):
    spot = state.get('find_el')
    if not _alive(spot):
        return
    spot.clear()
    busy, site = state.get('busy'), bool(state.get('sites'))
    with spot:
        if busy:
            done, all_of = state.get('step') or (0, 0)
            said = (f'Comparing joint {done} of {all_of}' if all_of
                    else 'Reading the inspections')
            ui.html('<div class="ndt-busy"><span class="ndt-spinner"></span>'
                    f'<span>{html.escape(said)}</span></div>'
                    '<button type="button" class="ndt-only ndt-run-stop" '
                    'data-ig-stop>Stop</button>')
        else:
            ui.html(
                '<button type="button" class="ndt-top-btn" data-ig-read'
                f'{"" if site else " disabled"}>Read and compare</button>')
            if not state.get('sites'):
                ui.html('<div class="ig-note faint">Choose a site '
                        'first.</div>')
        if state.get('trouble'):
            ui.html('<div class="ndt-warn">'
                    f'{html.escape(state["trouble"])}</div>')
        if state.get('found') and not busy:
            ui.html('<button type="button" class="ndt-only" data-ig-reset>'
                    'Start over</button>')


def _sites_changed(state: Dict, chosen: List[str]):
    """
    The sites changed, so what was found is about other sites.

    Thrown away rather than left on screen: the rows would go on showing one
    rig's joints while the panel named another, and the export would carry
    the first rig's findings under the second one's filename.
    """
    state['sites'] = list(chosen)
    _forget(state)
    _draw_find(state)
    _draw_right(state)
    note = state.get('site_note')
    if _alive(note):
        note.set_text(f'{len(chosen)} chosen' if chosen else 'none chosen')


def _confirmed_changed(state: Dict, value):
    """
    The rule changed, so the pairs would be different.

    What is on screen was paired under the old rule -- a different newest
    two per joint, and in places a different joint entirely. Keeping it
    beside the new setting would show one thing and mean another.
    """
    if state.get('busy'):
        # Put the box back rather than letting a mid-run change sit there
        # describing a read it had no part in.
        box = state.get('confirmed_box')
        if _alive(box):
            box.set_value(state['confirmed_only'])
        return
    state['confirmed_only'] = bool(value)
    _forget(state)
    _draw_right(state)
    _draw_find(state)


def _forget(state: Dict):
    """Throw away what was read. Called whenever it stops being about it."""
    state['pairing'] = None
    state['gaps'] = []
    state['out'] = set()
    state['found'] = False
    state['stopped'] = False
    state['trouble'] = ''
    state['step'] = (0, 0)


# ---------------------------------------------------------------- the reading

def _details(api: MeritAPIClient, group: Sequence[Tuple]) -> List[compare.Gap]:
    """
    Both inspections of every riser in a batch, compared.

    Runs in a worker thread. The two requests per riser are handed to the
    client's own pool together rather than one riser at a time, because the
    round trip dominates: twenty-four requests six at a time is four waits,
    and twelve risers one after another is twenty-four.
    """
    jobs = []
    for _riser, latest, previous in group:
        jobs.append(lambda i=latest.id: api.get_inspection_detail(i))
        jobs.append(lambda i=previous.id: api.get_inspection_detail(i))
    found = api.spread(jobs)
    out = []
    for index, (riser, latest, previous) in enumerate(group):
        out.append(compare.compare(riser, latest, previous,
                                   found[index * 2], found[index * 2 + 1]))
    return out


def _read(state: Dict):
    """Read every inspection on the site, then compare joint by joint."""
    if state.get('busy') or not state.get('sites'):
        return
    # Taken at the click. Read inside the worker, sites changed while Merit
    # was answering would have the answer filed under the new names.
    asked_for = list(state['sites'])
    confirmed_only = bool(state.get('confirmed_only'))
    _forget(state)
    state['busy'] = 'reading'
    # The loop reads the flag it was handed, not the one in the state dict:
    # Start over empties that dict, and a loop reading it would find False
    # and carry on with nothing on screen saying so.
    stopper = state['stopper'] = {'stop': False}
    _draw_find(state)
    _draw_right(state)
    api = MeritAPIClient(session.get_auth())

    async def go():
        try:
            rows = await asyncio.to_thread(
                lambda: api.inspection_rows(asked_for))
            if state.get('sites') != asked_for:
                logger.info('Gap read dropped: the sites changed while '
                            'Merit was answering')
                return
            pairing = compare.pair_up(rows, confirmed_only)
            state['pairing'] = pairing
            state['step'] = (0, len(pairing.pairs))
            _draw_right(state)
            _draw_find(state)

            gaps: List[compare.Gap] = []
            for start in range(0, len(pairing.pairs), AT_A_TIME):
                if stopper['stop']:
                    break
                group = pairing.pairs[start:start + AT_A_TIME]
                gaps.extend(await asyncio.to_thread(_details, api, group))
                if state.get('sites') != asked_for:
                    return
                state['gaps'] = sorted(gaps, key=lambda g: g.rank,
                                       reverse=True)
                state['step'] = (len(gaps), len(pairing.pairs))
                _draw_right(state)
                _draw_find(state)

            state['gaps'] = sorted(gaps, key=lambda g: g.rank, reverse=True)
            state['stopped'] = bool(stopper['stop'])
            state['found'] = True
            logger.info(f'Gap analysis: {len(gaps)} joints compared, '
                        f'{len(pairing.lone)} could not be')
        except Exception as exc:                          # noqa: BLE001
            logger.error(f'Gap analysis failed: {exc}')
            state['trouble'] = f'The read failed: {exc}'
        finally:
            state['busy'] = ''
        _draw_find(state)
        _draw_right(state)

    asyncio.create_task(go())


def _stop(state: Dict):
    stopper = state.get('stopper')
    if stopper:
        stopper['stop'] = True


def _reset(state: Dict):
    """Start over. A read in flight is told to stop before its state goes."""
    _stop(state)
    state['busy'] = ''
    state['sites'] = []
    state['confirmed_only'] = True
    _forget(state)
    box = state.get('confirmed_box')
    if _alive(box):
        box.set_value(True)
    picker = state.get('picker')
    if picker is not None:
        picker.set([])
    note = state.get('site_note')
    if _alive(note):
        note.set_text('none chosen')
    _draw_find(state)
    _draw_right(state)


# ----------------------------------------------------------------- what is in

def _wanted(state: Dict) -> List[compare.Gap]:
    """The joints still ticked: what is counted and what is exported."""
    out = state.get('out') or set()
    return [g for g in state.get('gaps') or [] if g.riser_id not in out]


def _tick(state: Dict, said):
    rid = str(said or '')
    if not rid:
        return
    out = state.setdefault('out', set())
    if rid in out:
        out.discard(rid)
    else:
        out.add(rid)
    # The row struck itself through in the browser. Only the bar is told.
    _draw_bar(state)


def _tick_all(state: Dict, said):
    on = str(said) in ('1', 'True', 'true')
    state['out'] = (set() if on
                    else {g.riser_id for g in state.get('gaps') or []})
    _draw_bar(state)


def _put_back(state: Dict):
    state['out'] = set()
    _draw_right(state)


# ----------------------------------------------------------- the right column

def _draw_right(state: Dict):
    spot = state.get('right')
    if not _alive(spot):
        return
    spot.clear()
    with spot:
        if state.get('busy') and not state.get('gaps'):
            _waiting(state)
            return
        if not state.get('gaps') and not state.get('found'):
            _intro(state)
            return
        _figures(state)
        _rows(state)


def _intro(state: Dict):
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ig-body'):
            ui.html(
                '<div class="ig-eyebrow">What this does</div>'
                '<p class="ig-intro">Every joint on the site is looked up '
                'once. Where a joint has been inspected at least twice, its '
                'newest two inspections are compared sub-component by '
                'sub-component, and what moved is listed worst first.</p>'
                '<p class="ig-intro">Merit grades a part 1 (no damage) to 5 '
                '(severe). <b>0 means nobody could reach it</b> &mdash; so a '
                'part that was 4 and now reads 0 has not been repaired, it '
                'has not been looked at. Those are reported separately and '
                'never counted as an improvement.</p>'
                '<p class="ig-intro">Joints inspected only once are listed '
                'too, on their own, because a report that quietly drops them '
                'reads as though the whole site were covered.</p>'
                '<p class="ig-intro">Every part the inspection carries is '
                'listed, graded or not, so this holds the same parts the '
                'inspection form does. Weld conditions are the exception '
                'and each joint says how many it passed over.</p>')


def _waiting(state: Dict):
    done, all_of = state.get('step') or (0, 0)
    pairing = state.get('pairing')
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ig-body'):
            if pairing is None:
                ui.html('<div class="ig-eyebrow">Reading</div>'
                        '<p class="ig-intro">Asking Merit for every '
                        'inspection on the site.</p>')
                return
            ui.html('<div class="ig-eyebrow">Comparing</div>'
                    f'<p class="ig-intro">{done} of {all_of} joints. Each '
                    'needs both of its inspections read whole.</p>')
            width = int(100 * done / all_of) if all_of else 0
            ui.html('<div class="ndt-progress"><div class="ndt-progress-bar" '
                    f'style="width:{width}%"></div></div>')


def _figures(state: Dict):
    gaps = state.get('gaps') or []
    pairing = state.get('pairing')
    lone = list(pairing.lone) if pairing else []
    figures = compare.summary(gaps)
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">What came back</span>')
            said = ('stopped part-way' if state.get('stopped')
                    else 'confirmed inspections only'
                    if state.get('confirmed_only') else 'any status but '
                    'rejected')
            ui.label(said).classes('ndt-panel-note')
        ui.html(
            '<div class="ig-stats">'
            f'<div class="ig-stat"><div class="v">{figures["risers"]}</div>'
            '<div class="l">Joints compared</div></div>'
            f'<div class="ig-stat"><div class="v">{figures["worsened"]}</div>'
            '<div class="l">With something worse</div></div>'
            '<div class="ig-stat"><div class="v">'
            f'{figures[compare.BLOCKED]}</div>'
            '<div class="l">Parts not reached</div></div>'
            f'<div class="ig-stat"><div class="v">{len(lone)}</div>'
            '<div class="l">Not compared</div></div>'
            '</div>')
        if lone:
            names = ', '.join(one.joint or one.serial or one.riser_id[:8]
                              for one in lone[:12])
            more = f' and {len(lone) - 12} more' if len(lone) > 12 else ''
            ui.html('<div class="ig-legend">'
                    f'<span>Inspected once, so nothing to compare: '
                    f'{html.escape(names)}{more}. They are on their own sheet '
                    'in the export.</span></div>')
        if figures['not_like_for_like']:
            ui.html('<div class="ig-legend"><span>'
                    f'{figures["not_like_for_like"]} of these compare two '
                    'different kinds of inspection, which do not examine the '
                    'same amount of riser. Those rows are marked.'
                    '</span></div>')


_GRADE_CLASS = {0: 'g0', 1: 'g1', 2: 'g2', 3: 'g3', 4: 'g4', 5: 'g5'}


def _chip(grade: Optional[int], small: bool = False) -> str:
    """One grade as a coloured chip; 0 outside the colour run, absence empty."""
    tiny = ' sm' if small else ''
    if grade is None:
        return (f'<span class="ig-grade none{tiny}" title="not recorded">'
                '&ndash;</span>')
    kind = _GRADE_CLASS.get(int(grade), '') + tiny
    text = ('&ndash;' if int(grade) == 0 else str(int(grade)))
    title = ('Access Not Permitted' if int(grade) == 0
             else html.escape(catalog.condition_summary(int(grade)) or ''))
    return f'<span class="ig-grade {kind}" title="{title}">{text}</span>'


def _badges(gap: compare.Gap) -> str:
    counts = gap.counts
    out = []
    if counts[compare.WORSE]:
        out.append(f'<span class="ig-badge worse">{counts[compare.WORSE]} '
                   'worse</span>')
    if counts[compare.BLOCKED]:
        out.append(f'<span class="ig-badge blocked">{counts[compare.BLOCKED]} '
                   'not reached</span>')
    if counts[compare.DROPPED]:
        out.append(f'<span class="ig-badge dropped">{counts[compare.DROPPED]} '
                   'dropped</span>')
    if counts[compare.BETTER] and not counts[compare.WORSE]:
        out.append(f'<span class="ig-badge better">{counts[compare.BETTER]} '
                   'better</span>')
    if not out:
        out.append('<span class="ig-badge quiet">no change</span>')
    return '<div class="ig-badges">' + ''.join(out) + '</div>'


def _findings_html(findings, then: bool) -> str:
    """
    One inspector's note as the findings it is made of.

    A note is not a paragraph. Merit keeps the inspector's own lines, and
    several findings to a line besides -- "Condition 5: Spirolox - #8 not
    engaged Condition 3: Thrust Collar - ..." -- so shown as one string it
    is a wall nobody reads. Each finding gets its own line, its own grade
    where it stated one, and its subject in front of it.
    """
    out = []
    for one in findings:
        said = compare.said_shortly(one)
        grade = _chip(one.grade, small=True) if one.grade is not None else ''
        about = (f'<b>{html.escape(one.about)}</b> '
                 if one.about else '')
        where = (f'<span class="fe">{html.escape(one.end)}</span> '
                 if one.end else '')
        out.append(f'<div class="f{" quiet" if one.is_boilerplate else ""}">'
                   f'{grade}<span class="ft">{where}{about}'
                   f'{html.escape(said)}</span></div>')
    return ''.join(out)


def _notes_block(shift, then_said: str, now_said: str) -> str:
    """
    What both inspectors wrote, each under the date they wrote it.

    Both, because one alone does not say what changed. A part reading 3 on
    each visit, noted "slight crack at booster line pocket" then and
    "crack, 40mm, monitored" now, has not moved a grade and is not the same
    part it was.

    Written once when the two are the same word for word: an inspector who
    copied the note forward is not saying it twice, and printing it twice
    reads as though something had changed.
    """
    now, then = shift.findings, shift.findings_before
    if not now and not then:
        return ''
    same = (compare.plain_words(shift.notes)
            == compare.plain_words(shift.notes_before))
    out = ['<div class="nt">']
    if now and same:
        out.append('<div class="nt-when">both</div>')
        out.append(_findings_html(now, False))
    else:
        if now:
            out.append(f'<div class="nt-when">{html.escape(now_said)}</div>')
            out.append(_findings_html(now, False))
        if then:
            out.append('<div class="nt-when then">'
                       f'{html.escape(then_said)}</div>')
            out.append(_findings_html(then, True))
    out.append('</div>')
    return ''.join(out)


def _part_line(shift, then_said: str = 'then', now_said: str = 'now') -> str:
    """One sub-component: its name, then and now, and what that was."""
    moved = shift.verdict != compare.SAME
    said = compare.VERDICT_WORDS.get(shift.verdict, '')
    return (
        f'<div class="ig-part{" moved" if moved else ""}">'
        f'<div class="nm" title="{html.escape(shift.part)}">'
        f'{html.escape(shift.part)}</div>'
        f'<div class="pair">{_chip(shift.before)}'
        '<span class="arrow">&rarr;</span>'
        f'{_chip(shift.after)}</div>'
        f'<div class="vd {html.escape(shift.verdict)}">{html.escape(said)}</div>'
        + _notes_block(shift, then_said, now_said)
        + '</div>')


def _detail(gap: compare.Gap) -> str:
    """
    The joint itself, then and now, laid out as the thing it is.

    A riser is two ends and a body, and that is how somebody holds one in
    their head. So the parts sit under Box-End, Main Tube and Pin-End
    rather than in one list sorted by severity -- a flat list mixes the
    three, and reading it means sorting the joint back into its parts by
    eye, which is the work this tool exists to save.

    Every part is here, not only the ones that moved. Grouped this way the
    panel stops being a list of changes and becomes a picture of the joint,
    with the changes standing out of it.
    """
    columns = []
    for name, parts in gap.by_component:
        moved = sum(1 for one in parts if one.verdict != compare.SAME)
        said = (f'{moved} of {len(parts)} moved' if moved
                else f'{len(parts)} unchanged')
        columns.append(
            f'<div class="ig-partcol{" still" if not moved else ""}">'
            '<div class="ig-partcol-head">'
            f'<span class="nm">{html.escape(name)}</span>'
            f'<span class="ct">{said}</span></div>'
            + ''.join(_part_line(one, gap.previous.short_day,
                                 gap.latest.short_day)
                      for one in parts)
            + '</div>')
    if not columns:
        columns.append('<div class="ig-partcol"><div class="ig-partcol-head">'
                       '<span class="nm">Nothing recorded</span></div>'
                       '<div class="ig-part"><div class="nm">Neither '
                       'inspection recorded anything about this joint.'
                       '</div></div></div>')
    # Said rather than hidden. A panel that quietly drops the parts nobody
    # graded reads as though the joint had only these parts on it.
    aside = []
    if gap.skipped:
        aside.append(f'{gap.skipped} weld and NDT condition'
                     f'{"s" if gap.skipped != 1 else ""}, not compared')
    said = ('<div class="ig-aside">Left out: ' + html.escape(
        '; '.join(aside)) + '</div>') if aside else ''
    return ('<div class="ig-shifts"><div class="ig-parts">'
            + ''.join(columns) + '</div>' + said + '</div>')


def _row(gap: compare.Gap, left_out: bool) -> str:
    hay = f'{gap.joint} {gap.serial} {gap.headline}'.lower()
    # The kind has a column of its own rather than a badge. It is the first
    # thing asked about a comparison -- an annual against a major is not the
    # same question as two majors -- and putting it in the row means the
    # not-like-for-like case needs no badge: the column says it, and says
    # which two kinds.
    # The kinds lead the tooltip as well, because the cell is the one that
    # truncates first on a narrow page and a hover should still answer it.
    kind_title = gap.kinds + (
        '. Both the same kind of inspection' if gap.like_for_like
        else '. Different kinds of inspection do not examine the same amount '
             'of riser, so a part can read as improved when it was simply '
             'looked at harder')
    days = gap.days_between
    rid = html.escape(gap.riser_id)
    # Each date opens its own inspection and the pair between them opens
    # both. One control for all three was a guess at which was wanted.
    span = (
        f'<button type="button" class="ig-date" data-ig-form="{rid}|then" '
        f'title="Open the {html.escape(gap.previous.kind or "earlier")} '
        f'inspection of {gap.previous.short_day} on its own">'
        f'{gap.previous.short_day}</button>'
        f'<button type="button" class="ig-both" data-ig-form="{rid}" '
        'title="Open both inspections side by side">&#8646;</button>'
        f'<button type="button" class="ig-date" data-ig-form="{rid}|now" '
        f'title="Open the {html.escape(gap.latest.kind or "newer")} '
        f'inspection of {gap.latest.short_day} on its own">'
        f'{gap.latest.short_day}</button>'
        + (f'<span class="to">&middot; {days}d</span>'
           if days is not None else ''))
    quiet = '' if gap.moved else ' quiet'
    return (
        f'<div class="ig-row{quiet}{" out" if left_out else ""}" data-ig-row '
        f'data-hay="{html.escape(hay)}">'
        '<div class="ig-row-top" data-ig-open>'
        f'<button type="button" class="ig-tick" data-ig-tick='
        f'"{html.escape(gap.riser_id)}" title='
        f'"{"Put back" if left_out else "Leave this one out"}">'
        f'<span class="ndt-tick{"" if left_out else " on"}"></span></button>'
        '<div class="ig-who">'
        f'<div class="c mono">{html.escape(gap.joint or "no joint number")}'
        '</div>'
        f'<div class="c faint">{html.escape(gap.serial)}</div>'
        '</div>'
        f'<div class="ig-span">{span}</div>'
        f'<div class="ig-kinds{"" if gap.like_for_like else " odd"}" '
        f'title="{html.escape(kind_title)}">{html.escape(gap.kinds)}</div>'
        f'{_badges(gap)}'
        f'<div class="ig-said">{html.escape(gap.headline)}</div>'
        '<div class="ig-caret">&#9656;</div>'
        '</div>'
        f'{_detail(gap)}'
        '</div>')


def _rows(state: Dict):
    gaps = state.get('gaps') or []
    out = state.get('out') or set()
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Joint by joint</span>')
            ui.html('<div class="ndt-panel-acts">'
                    '<input class="ndt-look" data-ig-look '
                    'placeholder="Find a joint">'
                    '</div>')
        if not gaps:
            ui.html('<div class="ig-none"><b>Nothing to compare</b>'
                    'No joint on this site has two inspections that '
                    'qualify. Untick "Confirmed inspections only" if the '
                    'newest ones are still pending.</div>')
            return
        ui.html(
            '<div class="ig-rhead">'
            f'<button type="button" class="ig-tick" data-ig-tickall="'
            f'{"0" if not out else "1"}" title="Leave every joint out">'
            f'<span class="ndt-tick{"" if out else " on"}"></span></button>'
            '<div>Joint</div><div>Then and now</div><div>Inspections</div>'
            '<div>What moved</div><div>Worst of it</div><div></div>'
            '</div>'
            '<div class="ig-scroll">'
            + ''.join(_row(gap, gap.riser_id in out) for gap in gaps)
            + '<div class="ig-none" data-ig-nomatch hidden>'
              'No joint matches that.</div>'
            '</div>')
        ui.html('<div class="ig-legend">'
                + ''.join(f'<span>{_chip(n)} {html.escape(name)}</span>'
                          for n, name in ((1, 'no damage'), (3, 'moderate'),
                                          (5, 'severe'), (0, 'not reached')))
                + '<span class="ig-hint">Press a date to open that '
                  'inspection, or &#8646; for both side by side. Press the '
                  'row itself for what moved.</span>'
                + '</div>')
        state['bar'] = ui.element('div')
        _draw_bar(state)


def _draw_bar(state: Dict):
    spot = state.get('bar')
    if not _alive(spot):
        return
    spot.clear()
    kept = _wanted(state)
    all_of = len(state.get('gaps') or [])
    changes = sum(len([s for s in g.shifts if s.verdict != compare.SAME])
                  for g in kept)
    worse = sum(1 for g in kept if g.counts[compare.WORSE])
    left_out = all_of - len(kept)
    with spot:
        said = (f'joint{"s" if len(kept) != 1 else ""} to export, '
                f'{worse} with something worse, {changes} change'
                f'{"s" if changes != 1 else ""} between them')
        if left_out:
            said += f'. {left_out} left out by hand'
        ui.html(
            '<div class="ig-bar">'
            f'<span class="ig-big">{len(kept)}</span>'
            f'<span class="ig-bar-words">{html.escape(said)}</span>'
            '<span class="ig-bar-acts">'
            + ('<button type="button" class="ndt-only" data-ig-putback>'
               'Put them all back</button>' if left_out else '')
            + '<button type="button" class="ndt-top-btn" data-ig-export'
            + ('' if kept else ' disabled') + '>Export to Excel</button>'
            '</span></div>')


# ------------------------------------------------------------------- the file

def _export(state: Dict):
    kept = _wanted(state)
    if not kept:
        return
    pairing = state.get('pairing')
    roster = sites.options()
    site = ', '.join(roster.get(one, one) for one in state.get('sites') or [])
    now = datetime.now()
    blob = export.write(site, kept,
                        list(pairing.lone) if pairing else [],
                        confirmed_only=bool(state.get('confirmed_only')),
                        now=now)
    ui.download(blob, export.filename(site, now))
    logger.info(f'Gap analysis exported: {len(kept)} joints on {site}')


# ----------------------------------------------------------------- the form

async def _open_form(state: Dict, said):
    """
    Open a joint's inspections in the shared window.

    `said` is the riser id, optionally with which of the two is wanted:
    "<id>" for both side by side, "<id>|now" or "<id>|then" for one on its
    own. The comparison says which parts moved; the form is the rest of the
    answer -- the readings, the notes, the photographs.

    The window is ui/record_window.py, the same frame the analytics record
    rail opens. This page had a smaller one of its own for a commit, which
    is two answers to what an inspection looks like.

    Details are read again rather than kept from the comparison. They were
    read once already, but keeping a hundred joints' worth of inspections --
    every reading and every attachment on both visits -- to save two
    requests on the few somebody opens is the wrong side of that trade.
    """
    rid, _, which = str(said or '').partition('|')
    gap = next((one for one in state.get('gaps') or []
                if one.riser_id == rid), None)
    if gap is None or state.get('form_busy'):
        return
    state['form_busy'] = True
    api = MeritAPIClient(session.get_auth())
    photos = inspection_form.photo_api()
    wanted = [gap.latest.id] if which == 'now' else (
        [gap.previous.id] if which == 'then'
        else [gap.latest.id, gap.previous.id])
    try:
        read = await asyncio.to_thread(
            lambda: [api.get_inspection_detail(one) for one in wanted])
    except Exception as exc:                              # noqa: BLE001
        logger.error(f'Could not open the inspection form: {exc}')
        read = []
    finally:
        state['form_busy'] = False
    _draw_form(state, gap, which, read, photos)


def _facts(seen) -> inspection_form.PaneFacts:
    """One inspection as its own column describes it."""
    return inspection_form.PaneFacts(
        when=seen.when.strftime('%d %b %Y') if seen.when else 'undated',
        kind=seen.kind or '', state=(seen.status or '').title(),
        inspector=seen.by or '', approved_by=seen.confirmed_by or '')


def _draw_form(state: Dict, gap, which: str, read, photos):
    """The window: one inspection, or both of them side by side."""
    from domain.model import Inspection
    held = [Inspection.from_merit(one) if one else None for one in read]
    if not held or held[0] is None:
        ui.notify('Merit did not answer for that inspection. '
                  'The log has the status.', type='warning')
        return

    # Replaced rather than stacked: opening a second joint while the first
    # was still on screen left two windows, and closing the top one
    # revealed a joint somebody had stopped looking at.
    previous = state.pop('form_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:                                 # noqa: BLE001
            pass

    one = gap.latest if which != 'then' else gap.previous
    subject = record_window.Subject(
        joint=gap.joint, serial=gap.serial, rig=gap.site,
        kind=one.kind or '', state=(one.status or 'UNKNOWN').upper(),
        what='inspection')
    both = which == '' and len(held) > 1 and held[1] is not None
    with record_window.page_root():
        state['form_dialog'] = record_window.show(
            subject=subject, held=held[0], api=photos,
            facts=_facts(gap.latest),
            older=held[1] if both else None,
            older_facts=_facts(gap.previous) if both else None,
            facts_rows=() if both else (
                ('Inspector', one.by or '-'),
                ('Approved by', one.confirmed_by or '-'),
                ('Dated', _facts(one).when),
                ('Rig', gap.site or '-'),
            ),
            # The same control the analytics window offers, so the form
            # behaves the same wherever it was opened from: one inspection
            # can be paired with its predecessor, and a pair can be put
            # back to one.
            foot=lambda dialog: _form_foot(state, gap, which, both))


def _form_foot(state: Dict, gap, which: str, both: bool):
    """
    The same control the analytics window puts here.

    A form opened from this page and one opened from the rail should not
    differ, so a single inspection can be paired with the one before it and
    a pair can be put back to one. The button is on the far left, which is
    where the thing somebody reaches for while reading belongs.
    """
    if both:
        ui.html('<button class="rec-btn rec-btn-sm" type="button">'
                'Show just this one</button>').on(
            'click', lambda _e: _reopen(state, gap, 'now'))
        return
    if gap.previous.id:
        ui.html('<button class="rec-btn rec-btn-sm" type="button">'
                'Compare with previous</button>').on(
            'click', lambda _e: _reopen(state, gap, ''))


def _reopen(state: Dict, gap, which: str):
    """Open the same joint the other way round."""
    return _open_form(state, f'{gap.riser_id}|{which}' if which
                      else gap.riser_id)

