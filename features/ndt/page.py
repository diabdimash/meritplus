"""
The NDT file loader: a campaign's scans, sorted onto the joints they belong to.

An NDT campaign comes back as several hundred files with no usable folder
structure and no two inspectors naming things the same way. What somebody needs
from that pile is one answer, which joints are finished, and then for the
finished ones to reach Merit without being dragged there by hand.

The page is built around that, in the order the work happens:

    1  which rig      so there is a roster to match against
    2  the files      dropped in, however they are organised
    3  what they are  every joint, tube by tube, with the filenames written out

The third part is a table rather than a summary because at sixty joints and
eight hundred files a summary answers nothing. The question is which files
landed on which joint, and a gap in a column is the thing being looked for, so
every tube gets a row whether or not there is a file for it.

Anything the parser got wrong can be corrected, and the correction changes the
counts. Corrections are decisions kept in an Edits and applied on a fresh read
of the filenames, never written over the parse, so one can be undone and a bad
one costs nothing.

The parts that decide anything are not here. Reading a filename is in
naming.py, laying the pile out is in gather.py, placing it on the rig is in
match.py and the corrections are in edits.py, all four pure and none importing
NiceGUI. This module draws the answer and takes the instructions.
"""

import asyncio
from collections import Counter
from collections.abc import MutableMapping
import json
import time
from datetime import datetime
from types import SimpleNamespace
from typing import Dict, List

from nicegui import ui
from nicegui.element import Element

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import (carry, dropzone, filing, gather, grid, layout, match, naming,
                          report)
from features.ndt import edits as corrections
from features.ndt import route as file_route
from features.ndt import sheet
from features.ndt import tofile
from ui.controls import group, hint, row, section
from ui.layout import app_shell, require_sign_in


def create_ndt_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('NDT File Loader',
              'Scans sorted onto the joints they belong to, and filed')

    # The work is held on the browser's session rather than in this closure,
    # so a reconnect finds it again. A NiceGUI page that loses its socket is
    # rebuilt from scratch, and eight hundred filenames and an afternoon of
    # corrections are not something to lose to one dropped connection.
    mine = session.current()
    kept = mine.notes.get('ndt')
    if kept is None:
        kept = mine.notes['ndt'] = {
            'filenames': [],  # every path dropped in, in the order it arrived
            'sites': [],      # every rig chosen
            'risers': [],     # their joints, from Merit
            'edits': corrections.Edits(),
            'plan': layout.Plan(),
            'again': 0,       # duplicates ignored on the last drop
            'view': 'lines',  # which table is showing
            'order': 'joint',  # which column the table is by
            'down': False,
            'look': '',       # the joint being searched for
            'open': {},       # which sections are unfolded
            'opened': set(),  # which joints are expanded
            'tab': None,      # which did-not-count list is showing
            'rig_list': False,  # whether the rig list is open
            'hide_done': False,
            'owner': mine.id,
        }
    # The session keeps the work; this page keeps its own elements. See
    # `_OnePage`: everything set below that is a piece of this page lands on
    # it, and the rest goes through to the session's dict.
    state = _OnePage(kept)
    # Never carried across: these are rebuilt from the filenames every draw,
    # and holding them would keep a page's worth of objects alive for nothing.
    # A session saved before rigs could be chosen in the plural has no
    # such key, and its page would fail on the first read rather than
    # the upgrade being invisible.
    state.setdefault('sites', [])
    state.setdefault('sizes', {})
    state.setdefault('open', {})
    state.setdefault('order', 'joint')
    state.setdefault('down', False)
    state.setdefault('look', '')
    state.setdefault('opened', set())
    state.setdefault('tab', None)
    state.setdefault('rig_list', False)
    state['gathering'] = None
    state['survey'] = None
    state['shape'] = None
    state['tree'] = None
    state['matches'] = []
    state['asides'] = []

    ui.add_head_html(report.CSS)
    dropzone.wire(lambda names: _take(state, names))
    _fix_wiring(state)

    with ui.column().classes('w-full gap-0 page-width'):
        with ui.element('div').classes('ndt-shell w-full'):
            with ui.element('div').classes('ndt-rail'):
                with _card(state, '1', 'WHICH RIGS', 'rigs',
                           done=bool(state['sites'])):
                    _rig_fields(state)
                with _card(state, '2', 'THE FILES', 'files',
                           done=bool(state['filenames'])):
                    _file_fields(state)
                state['setup'] = ui.element('div')
            # A column with a gap, like the rail beside it. Left as a
            # plain div the three panels sat flush against each other
            # and read as one long panel with rules through it.
            state['answer'] = ui.element('div').classes('ndt-answer')

    # Whatever was read before the reload is still here; put it back on screen.
    _rematch(state) if state['filenames'] else _draw(state)


class _OnePage(MutableMapping):
    """
    One page's view of the session's NDT work: the work passes through to
    the session, the page's own pieces stay with the page.

    The work is held on the session so a reconnect finds it -- but the dict
    it was held in also held the page: the rail, the answer column, dialogs,
    every label a redraw writes to. NiceGUI 2.22 does not clear a deleted
    element's children, so each of those kept its whole subtree alive, and
    the session keeps notes for up to twelve hours. Every reload left
    another page's worth of elements behind it.

    So a value that is an element is kept here, on this page, and dies with
    it; so is anything worked out from the filenames on every draw. The rest
    -- filenames, sites, corrections, what Merit said -- is written straight
    through to the session's dict, which is what the next page is built
    from. The page's code reads and writes one mapping as it always did.
    """

    #: Worked out again on every draw, so never worth keeping between pages.
    #: They hold the parsed campaign -- objects per file -- and kept in the
    #: session they outlived the page that made them.
    PAGE_ONLY = frozenset({'gathering', 'survey', 'shape', 'tree', 'matches',
                           'asides', 'shown', '_suggest', '_suggest_at'})

    def __init__(self, kept: dict):
        self.kept = kept
        self.here: dict = {}
        # A session saved before this held its pages in the same dict. Those
        # are let go now, rather than carried for the rest of its twelve
        # hours.
        for key in [k for k, v in kept.items()
                    if k in self.PAGE_ONLY or _of_a_page(v)]:
            del kept[key]

    def __getitem__(self, key):
        if key in self.here:
            return self.here[key]
        return self.kept[key]

    def __setitem__(self, key, value):
        if key in self.here or key in self.PAGE_ONLY or _of_a_page(value):
            self.here[key] = value
            self.kept.pop(key, None)
        else:
            self.kept[key] = value

    def __delitem__(self, key):
        found = self.here.pop(key, _MISSING) is not _MISSING
        found = (self.kept.pop(key, _MISSING) is not _MISSING) or found
        if not found:
            raise KeyError(key)

    def __iter__(self):
        yield from self.here
        yield from (key for key in self.kept if key not in self.here)

    def __len__(self):
        return len(self.here) + sum(1 for key in self.kept
                                    if key not in self.here)


_MISSING = object()


def _of_a_page(value) -> bool:
    """Whether a value is a piece of one page rather than of the work."""
    return isinstance(value, Element)


def _card(state: dict, step: str, name: str, key: str, done: bool = False):
    """
    One step in the rail: its number, its name, and what it has been told.

    The note is kept as its own element rather than written into the heading,
    because the rail is built once and the page redraws around it. Written in,
    it would say "none chosen" for the rest of the session.
    """
    with ui.element('div').classes('ndt-card'):
        with ui.element('div').classes('ndt-card-head'):
            # The step number is kept as its own element for the same
            # reason the note is: the rail is built once and the page redraws
            # around it, so a number written in stays grey however far
            # somebody gets.
            state[f'step_{key}'] = ui.html(
                f'<span class="ndt-step{"" if done else " todo"}">'
                f'{report._esc(step)}</span>')
            ui.html(f'<span class="ndt-card-name">'
                    f'{report._esc(name)}</span>')
            state[f'note_{key}'] = ui.label('').classes('ndt-card-note')
        return ui.element('div').classes('ndt-card-body')


def _alive(element) -> bool:
    """
    Whether an element still has a page to be drawn on.

    The work is held on the session so a reconnect finds it, and the
    elements to draw it into are held beside it. That is what lets a redraw
    arrive for a page that has gone: a second tab on the same session that
    was since closed, a run's ending or the reader loop finishing after the
    tab did, a handler on one page drawing into elements the other page
    made. NiceGUI answers that with "the client this element belongs to has
    been deleted", from wherever the element was first touched -- and
    everything after it on the page stopped.

    Asked here rather than caught there, so a draw for a page that is gone
    is a draw that quietly does not happen.
    """
    if element is None:
        return False
    try:
        element.client
    except RuntimeError:
        return False
    return True


def _rail_notes(state: dict):
    """Bring the rail up to date. Cheap, and called on every draw."""
    for key, said, done in (('rigs', _rig_note(state), bool(state['sites'])),
                           ('files', _files_note(state),
                            bool(state['filenames']))):
        spot = state.get(f'note_{key}')
        if _alive(spot):
            spot.text = said
        step = state.get(f'step_{key}')
        if _alive(step):
            step.content = (f'<span class="ndt-step{"" if done else " todo"}">'
                            f'{"1" if key == "rigs" else "2"}</span>')

    read = state['filenames']
    spot = state.get('drop_zone')
    if _alive(spot):
        spot.set_visibility(not read)
    done = state.get('file_done')
    if _alive(done):
        done.clear()
        if read:
            with done:
                _what_was_read(state)


def _what_was_read(state: dict):
    """
    What the drop came to, where the drop target was.

    The size and the folder count are what somebody checks the drop against:
    a campaign that should be a gigabyte and reads as forty megabytes was half
    copied, and no other number on this page would say so.
    """
    total = sum(state['sizes'].get(f, 0) for f in state['filenames'])
    # Every folder, not just the top one. "1 top folder" is true of almost
    # every drop and so says nothing; twenty six folders against a campaign
    # somebody remembers as three days of work is worth a second look.
    seen = set()
    for one in state['filenames']:
        parts = layout.folders(one)
        for depth in range(len(parts)):
            seen.add('/'.join(parts[:depth + 1]))
    said = [report._size({'x': total}, 'x')] if total else []
    said.append(f'{len(seen)} folder{"" if len(seen) == 1 else "s"}')
    said.append(f'read {state.get("read_at") or ""}'.strip())
    # A campaign often arrives in several drops. Saying how many of the last
    # one had already been read is the difference between a drop that did
    # nothing and a drop that was the wrong folder.
    again = state.get('again') or 0
    if again:
        said.append(f'{again} already seen')
    with ui.element('div').classes('ndt-read'):
        ui.html(f'<div><div class="ndt-read-n">'
                f'{len(state["filenames"])} files read</div>'
                f'<div class="ndt-read-l">'
                f'{report._esc(" · ".join(x for x in said if x))}</div>'
                f'</div>')
        # Markup rather than a ui.button. A Quasar button arrives with its own
        # weight and accent colour and became the loudest thing on a card
        # whose whole job is to be finished with.
        ui.html('<button type="button" data-ndt-forget>Start again</button>')


def _rig_note(state: dict) -> str:
    """
    How many rigs of how many, on the card's own heading.

    "0 of 52" rather than nothing, because a step that has not been done yet
    still has to say what it is waiting for, and how much there is to choose
    from is the thing somebody wants to know before opening the list.
    """
    chosen = len(state['sites'])
    available = len(_roster(state))
    return f'{chosen} of {available}' if available else f'{chosen} chosen'


def _files_note(state: dict) -> str:
    return f'{len(state["filenames"])} read' if state['filenames']         else 'nothing yet'


# ------------------------------------------------------------------ the rig

def _rig_fields(state: dict):
    """
    Which rigs the files belong to: what is chosen, and a box to add another.

    Chips and a plain input rather than a select. A select puts what is chosen
    behind a control that has to be opened to be read, and the rigs a campaign
    covers are the first thing somebody checks against the folder in front of
    them.

    The input and the list are drawn once and never redrawn. That is the whole
    reason this is split in two: redrawing the box to open the list destroyed
    the input somebody had just clicked into, so the list opened, the focus
    went, and typing did nothing at all. Only the chips come from the server
    now; opening, filtering and ticking are the browser's business.
    """
    state['rig_box'] = ui.element('div').classes('ndt-rigs')
    with state['rig_box']:
        state['rig_chips'] = ui.element('div').classes('ndt-chips')
        _draw_chips(state)
        _draw_rig_list(state)
    ui.html('<p class="ndt-hint">Files are matched against the joints on '
            'these rigs, which is what settles a joint number somebody '
            'mistyped.</p>')
    state['site_note'] = ui.label('').classes('ndt-hint')


def _draw_chips(state: dict):
    """The rigs chosen so far. The only part of the picker the server draws."""
    spot = state.get('rig_chips')
    if spot is None:
        return
    spot.clear()
    roster = _roster(state)
    with spot:
        if not state['sites']:
            ui.html('<span class="ndt-rig-empty">No rig chosen. '
                    'Nothing can be matched.</span>')
            return
        ui.html(''.join(
            f'<span class="ndt-rig">'
            f'<span>{report._esc(roster.get(one, one))}</span>'
            f'<button type="button" aria-label="Remove rig" '
            f'data-ndt-unrig="{report._esc(one)}">&times;</button></span>'
            for one in state['sites']))


def _draw_rig_list(state: dict):
    """
    Every rig, once, with a tick beside the chosen ones.

    Drawn whole rather than filtered here: the whole roster is a few dozen
    names, and asking the server on every keystroke is what took the caret
    out of the analytics rig menu.
    """
    roster = _roster(state)
    known = _joint_counts(state)
    chosen = set(state['sites'])
    options = ''.join(
        f'<button type="button" class="ndt-rig-opt'
        f'{" on" if rid in chosen else ""}" data-ndt-rig="{report._esc(rid)}" '
        f'data-name="{report._esc(str(name).lower())}">'
        f'<span class="ndt-tick"></span>'
        f'<span>{report._esc(name)}</span>'
        f'<span class="ndt-rig-n">'
        f'{f"{known[rid]} joints" if known.get(rid) else ""}</span></button>'
        for rid, name in roster.items())
    ui.html(
        f'<input class="ndt-rig-in" type="text" placeholder="Add a rig" '
        f'aria-label="Add a rig" data-ndt-rigfilter>'
        f'<div class="ndt-rig-list" hidden><div class="ndt-rig-scroll">'
        f'{options}<div class="ndt-rig-none" hidden>No rig matches that.</div>'
        f'</div><div class="ndt-rig-foot">'
        f'<span data-ndt-rigcount>0 chosen of {len(roster)} rig'
        f'{"" if len(roster) == 1 else "s"}</span>'
        f'<button type="button" data-ndt-riglist="shut">Done</button>'
        f'</div></div>')
    _push_counts(state)


def _roster(state: dict) -> dict:
    """
    Every rig, id to name.

    The rig's own name rather than the picker label, which carries the
    customer in brackets after it. In a rail this narrow "Deepwater Aquila
    (Transocean)" is ellipsised down to the customer being invisible and the
    rig being half readable, and the customer is not what is being chosen.
    """
    try:
        return {one.id: one.name or one.label for one in sites.sites()}
    except Exception:                                         # noqa: BLE001
        return {}


def _joint_counts(state: dict) -> dict:
    """
    How many joints each rig has, as far as anybody here knows.

    Merit is not asked for this. There are fifty two rigs and no count-only
    call, so a number beside every name would cost fifty two roster reads to
    fill a column nobody has looked at yet. What is shown instead is what has
    already been read: choose a rig once and its count is known for the rest
    of the session, which is the case that matters, because the rigs somebody
    picks between are the ones they work on.
    """
    return state.setdefault('rig_joints', {})


def _learn_counts(state: dict) -> None:
    """
    Remember what the roster just read came to, per rig.

    Counted by the rig each joint names rather than by which rigs were asked
    for, so reading four at once teaches four numbers rather than one total
    divided four ways.
    """
    kept = _joint_counts(state)
    by_name: Dict[str, int] = {}
    for r in state['risers']:
        rig = r.get('rig')
        name = str(rig.get('name', '')) if isinstance(rig, dict) else ''
        if name:
            by_name[name] = by_name.get(name, 0) + 1
    for rid, name in _roster(state).items():
        if name in by_name:
            kept[rid] = by_name[name]
    _push_counts(state)


def _push_counts(state: dict) -> None:
    """
    Write the counts into a list the server does not redraw.

    The list is drawn once on purpose: rebuilding it takes the caret out of
    the box somebody is typing in. So a count learned later is put in place
    rather than rendered, which is the price of the box staying put.
    """
    known = {k: v for k, v in _joint_counts(state).items() if v}
    if not known:
        return
    try:
        ui.run_javascript(
            'Object.entries(' + json.dumps(known) + ').forEach(function (p) {'
            '  var s = document.querySelector('
            '    `.ndt-rig-opt[data-ndt-rig="${p[0]}"] .ndt-rig-n`);'
            '  if (s) { s.textContent = p[1] + " joints"; }'
            '});')
    except Exception:                                         # noqa: BLE001
        pass


def _rig_added(state: dict, site_id):
    one = str(site_id or '')
    if one and one not in state['sites']:
        _sites_chosen(state, list(state['sites']) + [one])
    _draw_chips(state)


def _rig_removed(state: dict, site_id):
    one = str(site_id or '')
    _sites_chosen(state, [s for s in state['sites'] if s != one])
    _draw_chips(state)


def _roster_note(state: dict):
    rigs = {r.get('rig', {}).get('name') for r in state['risers']
            if isinstance(r.get('rig'), dict)}
    rigs.discard(None)
    state['site_note'].text = (
        f'{len(state["risers"])} joints across '
        f'{len(rigs) or len(state["sites"])} rig'
        f'{"" if len(rigs) == 1 else "s"}.')


def _sites_chosen(state: dict, chosen):
    """
    Read every chosen rig's joints, and forget the ones no longer wanted.

    The roster is rebuilt from the choice rather than added to, so unticking a
    rig actually removes its joints. Added to, a joint would go on matching
    against a rig somebody had taken off the list, which is the sort of thing
    nobody notices until a scan is filed in the wrong place.
    """
    wanted = [s for s in (chosen or []) if s]
    state['sites'] = wanted
    if not wanted:
        state['risers'] = []
        state['site_note'].text = 'No rigs chosen'
        _rematch(state)
        return
    state['site_note'].text = (f'Reading the joints on {len(wanted)} rig'
                               f'{"" if len(wanted) == 1 else "s"}...')
    asyncio.create_task(_load_roster(state, wanted))


async def _load_roster(state: dict, site_ids: List[str]):
    """
    Every chosen rig's roster, in one request rather than one each.

    search_risers takes a list of sites and pages through the lot, which is
    what the analytics page learned the hard way: asked one rig at a time,
    reading ten rigs was ten round trips for an answer Merit will give in one.

    Every lifecycle state, not Merit's default. Its default leaves out
    scrapped and not-in-program joints, which is right for a page asking what
    the working fleet owes and wrong here: this roster is what filenames are
    matched against, and a scan taken before a joint was scrapped is still
    that joint's scan. Left on the default, those joints simply were not
    found, and their files went to the "not on this rig" pile with nothing
    saying why.
    """
    try:
        auth = session.get_auth()
        rows = await asyncio.to_thread(
            lambda: MeritAPIClient(auth).search_risers(
                list(site_ids), state=MeritAPIClient.EVERY_STATE))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not read the joints: {exc}")
        state['site_note'].text = f'Could not read those rigs from Merit: {exc}'
        return
    # A late answer for rigs nobody wants any more is dropped rather than
    # shown: two changes in quick succession would otherwise land out of order
    # and leave the roster describing the earlier choice.
    if list(site_ids) != list(state['sites']):
        return
    state['risers'] = rows or []
    _learn_counts(state)
    if state['risers']:
        _roster_note(state)
    else:
        state['site_note'].text = 'Merit returned no joints for those rigs'
    _rematch(state)


# ---------------------------------------------------------------- the files

def _file_fields(state: dict):
    """
    The drop target, and what has been dropped on it so far.

    No upload widget. Nothing here needs a byte of a .scn file, so asking the
    browser for the names and stopping there is both the honest thing and the
    fast one. It is also the only thing that works: a file input cannot take a
    folder, which is why dropping one on the old uploader did nothing at all.
    """
    # The target stands down once there are files. It is the biggest thing
    # in the rail and has nothing left to say after the drop; what somebody
    # wants there afterwards is what was read and a way to start over.
    state['drop_zone'] = ui.element('div').classes('w-full')
    with state['drop_zone']:
        dropzone.draw()
    state['file_done'] = ui.element('div').classes('w-full')


def _take(state: dict, arrived: List[tuple]) -> None:
    """
    Add what was just dropped to what is already there.

    A campaign often arrives in several drops, so they accumulate. The same
    path twice is the same file twice, and counting it twice would put a
    second scan against a tube that only had one, so duplicates are dropped
    and said out loud rather than silently.

    Sizes are kept beside the paths rather than in them. The path is the
    identity of a file and the size is a fact about it; put in the same
    string, a file that was dropped twice while somebody was still copying it
    would be two files.
    """
    already = set(state['filenames'])
    sizes = state.setdefault('sizes', {})
    fresh = []
    for path, size in arrived:
        if size is not None:
            sizes[path] = size
        if path not in already:
            fresh.append(path)
            already.add(path)
    state['again'] = len(arrived) - len(fresh)
    state['filenames'].extend(fresh)
    if fresh:
        state['read_at'] = datetime.now().strftime('%H:%M')
    _rematch(state)


def _forget(state: dict):
    state['filenames'] = []
    state['sizes'] = {}
    state['edits'] = corrections.Edits()
    _rematch(state)


# ---------------------------------------------------------------- the folds

def _fold(state: dict, key: str, name: str, note: str = '',
          shut_by_default: bool = True, step: str = '', done: bool = False,
          flush: bool = False):
    """
    A section that folds, remembering whether somebody had it open.

    The page rebuilds itself whenever a correction is made, so an open section
    would shut under the person who opened it. The state is kept here and put
    back on the element, and the browser tells us when it changes.

    Reference material starts shut and the answer starts open. What a shut
    section says on its summary line matters more than it looks: a section
    that has to be opened to find out whether it is worth opening is a section
    everybody opens.
    """
    opened = state.setdefault('open', {})
    is_open = opened.get(key, not shut_by_default)
    panel = ui.element('details').classes('ndt-fold w-full')
    panel._props['data-ndt-fold'] = key
    if is_open:
        panel._props['open'] = True
    with panel:
        with ui.element('summary'):
            # Each part its own ui.html. Emitted together they are wrapped in
            # one div and become a single flex item, and the gaps between the
            # number, the name and the note never fall.
            if step:
                ui.html(f'<span class="ndt-step{"" if done else " todo"}">'
                        f'{report._esc(step)}</span>')
            ui.html(f'<span class="ndt-fold-name">{report._esc(name)}</span>')
            if note:
                ui.html(f'<span class="ndt-fold-note">'
                        f'{report._esc(note)}</span>')
        body = ui.element('div').classes(
            'ndt-fold-body' + (' flush' if flush else ''))
    return body


def _folded(state: dict, said):
    """The browser saying a section was opened or shut."""
    if not isinstance(said, dict):
        return
    key = str(said.get('id') or '')
    if key:
        state.setdefault('open', {})[key] = bool(said.get('open'))


def _opened(state: dict, joint_id):
    """
    A joint was clicked: show its detail, or put it away again.

    Kept on the session like everything else on this page, so a correction
    made inside an open joint does not close the joint it was made in.
    """
    key = str(joint_id or '')
    if not key:
        return
    opened = state.setdefault('opened', set())
    opened.discard(key) if key in opened else opened.add(key)
    _draw(state)


def _sorted_by(state: dict, column):
    """
    A heading was clicked: sort by it, or turn it round if it already is.

    Turning it round on a second click is what everybody expects and what
    nothing tells them, so it is the behaviour rather than a tooltip.
    """
    column = str(column or '')
    if not column:
        return
    if state.get('order') == column:
        state['down'] = not state.get('down')
    else:
        state['order'], state['down'] = column, False
    _draw(state)


# ------------------------------------------------------------ what to scan

def _setup_note(state: dict) -> str:
    """
    What the setup section says while it is shut.

    A section that has to be opened to find out whether it is worth opening is
    a section everybody opens, so the three things it decides are written on
    the outside of it.
    """
    plan = state['plan']
    said = []
    said.append(f'labels like {plan.joint_shape}' if plan.joint_shape
                else 'labels worked out per file')
    if plan.skip:
        said.append(f'{len(plan.skip)} folder'
                    f'{"" if len(plan.skip) == 1 else "s"} ignored')
    named = [d for d, r in plan.roles.items() if r in layout.READ_FROM]
    if named:
        said.append(f'{len(named)} level{"" if len(named) == 1 else "s"} named')
    return ' · '.join(said)


def _setup(state: dict):
    """
    What was dropped, which folders to leave out, and what the levels mean.

    In that order, and the order is the whole design. Folders are excluded
    first and the structure is described second, over what is left, because a
    REGATED FILES folder that is still in the drop changes what the levels
    below it look like -- and the level that looks like the joints is the
    thing being worked out.

    Shown rather than asked, throughout. Describing a folder convention in the
    abstract is hard; recognising "AMS-001, AMS-002 and 22 more" is easy.
    """
    shape, found = state.get('shape'), state.get('survey')
    if shape is None or not shape.files or state.get('tree') is None:
        return
    # Filled in as soon as there is a drop to read, rather than waiting for
    # somebody to set a pattern. Every setting in here has a working default,
    # so a step nobody needs to touch must not sit greyed out saying the work
    # is unfinished.
    with _fold(state, 'setup', 'How to read them', _setup_note(state),
               step='3', done=True):
        ui.html('<div class="ndt-sub">How joints are labelled</div>')
        _shape(state)
        with ui.element('div').classes('ndt-block'):
            _ignore(state, shape)
        with ui.element('div').classes('ndt-block'):
            _structure(state, found)


def _shape(state: dict):
    """
    How the joints are labelled, which is the one setting that fixes a whole
    campaign at once.

    Everything else on this page is a rule about where to look. This is the
    answer to what to look for, and given it the rest stops mattering: the
    path is searched for the label and nothing else about the name is
    consulted, so a campaign that puts a date in front of some files, the
    joint on a folder for others and a scan number in the middle of the rest
    is read the same way throughout.

    The shapes are counted out of the drop and offered with their evidence,
    because a person who knows the campaign can recognise the right one much
    faster than they can describe it.
    """
    plan = state['plan']
    names = state['filenames']

    # A plain field, changed on Enter or on leaving it, rather than a Quasar
    # input reporting every keystroke. Every change re-reads the whole drop,
    # and re-reading three thousand six hundred names per character typed is
    # work nobody asked for on the way to a pattern that is not finished yet.
    ui.html(f'<input class="ndt-pattern" type="text" placeholder="AMS-###" '
            f'aria-label="Label pattern" data-ndt-shape '
            f'value="{report._esc(plan.joint_shape or "")}">')

    found = layout.shapes(names)
    if found:
        ui.html('<p class="ndt-found">Found in these files:</p>')
        ui.html('<div class="ndt-shapes">' + ''.join(
            f'<button type="button" class="ndt-shape'
            f'{" on" if shape == plan.joint_shape else ""}" '
            f'data-ndt-useshape="{report._esc(shape)}">{report._esc(shape)}'
            f'<span>{layout.matching(names, shape)}</span></button>'
            for shape, _times in found) + '</div>')

    hint('# is a run of digits, * is any run of letters or digits, and '
         'everything else is literal. Leave it empty to work each name out '
         'on its own, which is what happens now.')

    if plan.joint_shape:
        hits = layout.matching(names, plan.joint_shape)
        missed = len(names) - hits
        (hint(f'{hits} of {len(names)} files carry a label like that.')
         if not missed else
         ui.label(f'{hits} of {len(names)} files carry a label like that. '
                  f'The other {missed} are set aside, where they can be read.')
         .classes('text-xs').style('color: #9c6329;'))


def _set_shape(state: dict, value):
    state['plan'].joint_shape = str(value or '').strip()
    _rematch(state)


def _use_shape(state: dict, shape: str):
    state['plan'].joint_shape = str(shape or '')
    _rematch(state)


def _ignore(state: dict, shape):
    """
    The drop as a folder tree, with a button on each folder.

    Per folder and not per name, which is what was wanted and what is right:
    two folders called 01022026 under two different projects are two folders,
    and leaving one out must not leave out the other. Ignoring a folder takes
    everything under it, and the number beside each says what that costs.
    """
    skipped = state['plan'].skip
    left = (f'{len(skipped)} folder{"" if len(skipped) == 1 else "s"} ignored'
            if skipped else 'all folders read')
    ui.html('<div class="ndt-sub-row"><span class="ndt-sub">Folders to '
            f'ignore</span><span class="ndt-sub-note">{left}</span></div>')
    report.tree_html(state['tree'], state['plan'])
    hint('Ignoring a folder leaves out everything under it. This happens '
         'before the levels below are worked out, so a folder that is not '
         'part of this campaign cannot change what they look like.')
    if skipped:
        ui.html('<button type="button" class="ndt-shape" data-ndt-useall>'
                'Use them all again</button>')


def _skip(state: dict, path):
    """Toggle one folder, by the path the tree sent."""
    spot = str(path or '')
    if not spot:
        return
    skip = state['plan'].skip
    if spot in skip:
        skip.discard(spot)
    else:
        skip.add(spot)
    _rematch(state)


def _use_all(state: dict):
    state['plan'].skip.clear()
    _rematch(state)


def _structure(state: dict, found):
    """
    What each level is, over what is left after the ignoring.

    Only two of the answers change how a file is read: the level that names
    the joint and the level that names the scan type. The others are labels,
    and the panel says so -- a control that looks like it works and does not
    is worse than no control at all.
    """
    plan = state['plan']
    named = [d for d, r in plan.roles.items() if r in layout.READ_FROM]
    ui.html('<div class="ndt-sub-row"><span class="ndt-sub">What the levels '
            f'are</span><span class="ndt-sub-note">'
            f'{len(named)} named</span></div>')
    if found is None or not found.levels:
        hint('Nothing left to describe.')
        return
    guess = found.joint_depth

    for level in found.levels:
        role = plan.roles.get(level.depth, '')
        if not role and guess == level.depth:
            role = ''                     # left as auto, but named below
        with row(f'Level {level.depth + 1}'):
            with ui.element('div').style(
                    'display: flex; gap: 12px; align-items: center; '
                    'flex-wrap: wrap; width: 100%;'):
                ui.select(options=layout.ROLES, value=role,
                          on_change=lambda e, d=level.depth: _role(
                              state, d, e.value))                     .props('outlined dense options-dense hide-bottom-space')                     .style('min-width: 168px')
                ui.label(f'{level.count} folder'
                         f'{"" if level.count == 1 else "s"}: {level.sample}')                     .classes('text-xs ndt-dim')
                if guess == level.depth and not plan.roles.get(level.depth):
                    ui.label('looks like the joints')                         .classes('text-xs').style('color: #2f7d5f;')

    hint('Only "the joint" and "the scan type" change how a file is read, and '
         'only when the filename cannot say. Everything else here is a label. '
         'The filename always wins over a folder.')


def _role(state: dict, depth: int, value):
    plan = state['plan']
    if value:
        plan.roles[depth] = value
    else:
        plan.roles.pop(depth, None)
    # A level named as the joint replaces the per-file guess; unnaming it puts
    # the guess back rather than leaving the last answer stuck.
    plan.joint_depth = None
    _rematch(state)


# ----------------------------------------------------------------- the work

def _rematch(state: dict):
    """
    Read the pile again and place it again. Cheap: it is all strings.

    Read from the filenames every time, with the corrections applied on the
    way through, rather than edited in place. That is what lets a correction
    be undone, and what lets the same folder be dropped again without losing
    the work somebody has done on it.
    """
    names = state['filenames']
    # The joints are about to change, so anything worked out from them is
    # stale. Cleared here as well as at the top of a draw, because a caller
    # may read the new joints before the draw that follows.
    tofile.forget_suggestions(state)
    fixes, plan = state['edits'], state['plan']
    # Twice, and the order is the point. Everything, so a folder that has
    # been left out is still offered to put back; then only what is kept, so
    # the levels describe the campaign rather than the campaign plus whatever
    # was excluded from it. Surveying once over everything let an ignored
    # folder change which level looked like the joints.
    state['shape'] = layout.survey(names) if names else None
    state['tree'] = layout.tree(names) if names else None
    state['survey'] = (layout.survey(layout.keep(names, plan))
                       if names else None)
    state['gathering'] = gather.gather(names, fixes, plan) if names else None
    state['matches'] = (
        match.merge(match.resolve(state['gathering'].joints,
                                  state['risers'], fixes))
        if state['gathering'] and state['risers'] else [])
    _draw(state)


def _shown(state: dict) -> List:
    """
    The joints to draw: matched where a rig is chosen, gathered otherwise.

    Before a rig is chosen there is nothing to match against, so the gathered
    joints stand in with a placed=False shape the tables can read the same way.
    Absorbed joints are left out: they hold no files, having given them to the
    joint they turned out to be.
    """
    if state['matches']:
        return state['matches']
    found = state['gathering']
    return [SimpleNamespace(joint=j, placed=False, riser=None,
                            how='no rig chosen', ambiguous=False)
            for j in (found.joints if found else []) if not j.absorbed]


def _draw(state: dict):
    # For a page that is still there. The answer column is the last thing a
    # build makes, so it is the one to ask; a build that has not got that far
    # has nothing to draw into yet either.
    if not _alive(state.get('answer')):
        logger.info('Skipped a redraw: the page it was for is gone.')
        return
    # The joints as the tables show them, kept where every section can read
    # the same list. Filing offers exactly what the answer shows, so a joint
    # somebody can see is a joint somebody can file.
    state['shown'] = _shown(state)
    tofile.forget_suggestions(state)
    _rail_notes(state)
    setup = state.get('setup')
    if setup is not None:
        setup.clear()
        with setup:
            _setup(state)

    # Once there is a rig and a drop, the question is asked without anybody
    # having to find the button. A page holding everything it needs while
    # saying "no inspections" reads as an answer rather than as a question
    # nobody put.
    if state.get('sites') and state.get('filenames') \
            and not state.get('asked_merit') \
            and (state.get('window') or 'latest') != 'range':
        _look_for_inspections(state, again=False, quiet=True)

    # Before the panels are drawn, so the reading state is already set when
    # the filing panel says whether it is reading. After them, the panel
    # would say "not read yet" for the length of the first batch.
    _read_them(state, quiet=True)

    holder = state.get('answer')
    if holder is None:
        return
    holder.clear()
    state['asides'] = []
    with holder:
        found = state['gathering']
        if not found or not found.seen:
            # Drawn out empty rather than left blank. A page that shows a
            # heading and then stops reads as one that failed halfway through
            # loading; drawn out it reads as one waiting for its data, and it
            # says where every part of the answer will appear.
            _empty(state)
            return
        _headline(state, found)
        _tables(state, found)
        _weld_slot(state, found)
        _did_not_count(state, found)
        _to_merit(state)


def _empty(state: dict):
    """The dashboard and the table before there is anything in them."""
    waiting = ('Choose a rig, then drop the campaign folder in.'
               if not state['sites'] else
               'Drop the campaign folder in. Nothing is uploaded: only the '
               'filenames are read.')

    with ui.element('div').classes('panel w-full ndt-skel')             .style('overflow: hidden'):
        with ui.element('div').classes('ndt-figures'):
            _figure_bones('joints complete')
            for what in gather.OWED:
                _figure_bones(grid.HEADS[what])
            _figure_bones('girth welds')
        ui.html('<div class="ndt-acct" style="opacity:.55">'
                'Nothing read yet.</div>')

    with ui.element('div').classes('panel w-full ndt-skel'):
        # The same heading as the real table, and it keeps the export: a
        # workbook written with nothing in it is the template for filling one
        # in by hand, and that is exactly what somebody wants at the moment
        # there is nothing in the table. A button that appears only once you
        # have the answer is no use to somebody trying to describe a campaign
        # they cannot drop.
        ui.html('<div class="ndt-panel-head">'
                '<span class="ndt-panel-name">The joints</span>'
                '<span class="ndt-panel-note">none yet</span>'
                '<span class="ndt-panel-acts">'
                '<button type="button" class="ndt-only" data-ndt-toxl>'
                'Excel template</button>'
                '</span></div>')
        with ui.element('div').classes('panel-body'):
            ui.html('<div class="ndt-grid">'
                    + grid.heading('joint', False)
                    + report.skeleton_rows()
                    + '</div>'
                    + f'<div class="ndt-waiting">{report._esc(waiting)}</div>')
            # Whatever just happened, said here too. The empty state is the
            # one somebody is looking at when they fetch the template, and a
            # result with nowhere to appear is a button that does nothing as
            # far as anybody can tell.
            _result_line(state)


def _figure_bones(label: str):
    ui.html('<div class="ndt-fig">'
            '<div class="ndt-fig-n"><span class="ndt-bone"></span></div>'
            f'<div class="ndt-fig-l">{report._esc(label)}</div>'
            '<div class="ndt-fig-note"><span class="ndt-bone" '
            'style="width:56px"></span></div></div>')


def _headline(state: dict, found: gather.Gathering):
    """
    What is owed, and the proof the counts are worth reading.

    Owed rather than had. "Six main tubes owed" sends somebody to do six
    scans; "sixty main tubes" is a number nobody acts on, and on a finished
    campaign both say the same thing anyway. Colour only where there is work,
    because six amber numbers say no more than one does.
    """
    shown = _shown(state)
    tally = report.counts(shown, found)
    ok, out = found.accounted

    with ui.element('div').classes('panel w-full').style('overflow: hidden'):
        with ui.element('div').classes('ndt-figures'):
            _figure(f'{tally["complete"]} of {tally["joints"]}',
                    'joints complete',
                    f'{tally["unfinished"]} unfinished'
                    if tally['unfinished'] else 'all of them',
                    'owed' if tally['unfinished'] else '')
            for what in gather.OWED:
                owed = tally[f'{what}_owed']
                _figure(str(owed) if owed else str(tally[what]),
                        f'{grid.HEADS[what]} owed' if owed
                        else grid.HEADS[what],
                        'scan or export' if owed else 'all in',
                        'owed' if owed else '')
            _figure(str(tally['welds']), 'girth welds',
                    f'on {tally["welded"]} joint'
                    f'{"" if tally["welded"] == 1 else "s"}')

        # What the folder rules left out, and nothing else. `seen` is the
        # pile after both the ignored folders and the files dropped by hand
        # have gone, so subtracting it alone counted the hand-dropped ones
        # here and again in the clause below: three files with one dropped
        # read "2 of 2 accounted for, 1 in folders you left out, 1 left out
        # by hand", which is one file twice and a folder rule nobody made.
        skipped = len(state['filenames']) - found.seen - found.dropped
        note = (f'{out} of {found.seen} files accounted for'
                + (f', {skipped} in folders you left out' if skipped else '')
                + (f', {found.dropped} left out by hand'
                   if found.dropped else '') + '.')
        if ok:
            ui.html(f'<div class="ndt-acct">{report._esc(note)} Every one is '
                    f'against a joint, in the calibration list, or set '
                    f'aside.</div>')
        else:
            ui.html(f'<div class="ndt-acct bad">{report._esc(note)} '
                    f'{found.seen - out} went missing, which is a bug in this '
                    f'tool. Do not trust the counts above.</div>')


def _corrections_note(state: dict):
    """
    How many corrections stand, and the way to take them all back off.

    It sat under the figures, where it read as a fact about the campaign
    rather than as something somebody had done, and its label and its button
    were a paragraph and a Quasar link that never lined up. It belongs with
    the corrections themselves.
    """
    made = state['edits'].count
    if not made:
        return
    ui.html('<div class="ndt-doing">'
            f'<span class="ndt-doing-said">{made} correction'
            f'{"" if made == 1 else "s"} applied by hand. They are kept apart '
            'from the files, so undoing one changes the counts back.</span>'
            '<span class="ndt-doing-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-undoall>'
            'Undo all</button></span></div>')


def _figure(number: str, label: str, note: str = '', tone: str = ''):
    """One number, what it counts, and what is left of it."""
    ui.html(f'<div class="ndt-fig {tone}">'
            f'<div class="ndt-fig-n">{report._esc(number)}</div>'
            f'<div class="ndt-fig-l">{report._esc(label)}</div>'
            + (f'<div class="ndt-fig-note">{report._esc(note)}</div>'
               if note else '')
            + '</div>')


#: The three reasons a file did not count, in the order somebody works
#: through them: the ones that are probably a joint, the ones that are
#: probably not, and the ones nothing could read.
TABS = (('lost', 'Not on this rig'),
        ('cal', 'Calibration runs'),
        ('aside', 'Set aside'))

WHY = {
    'lost': 'Either a joint the roster does not have, which wants a joint '
            'chosen for it, or not a joint at all. A name read wrongly can '
            'invent one.',
    'cal': 'Kept because they were in the folder. A calibration proves the '
           'kit was working, not that a joint was scanned, so none of these '
           'count towards a joint.',
    'aside': 'Nothing here was thrown away. Each says why it could not be '
             'read. Put one right and the counts above change.',
}


def _did_not_count(state: dict, found: gather.Gathering):
    """
    Everything that counted towards nothing, in one section with a tab each.

    Three sections competing with each other and with the answer was three
    scrolls past reference material. One section says how much of it there is
    on its own shut summary, and the tabs say what kind without opening
    anything.

    The lists are all put in `asides` whatever tab is showing, so the index a
    "put it right" button carries means the same thing from one draw to the
    next. Only the chosen one is drawn.
    """
    lost = sorted((m for m in _shown(state)
                   if not getattr(m, 'placed', False)),
                  key=lambda m: report._natural(m.joint.id)) \
        if state['matches'] else []
    # A file left out by hand is gone from the piles, because leaving it out
    # is exactly what the correction did. It is put back here so it can be
    # seen and taken back: a decision you cannot find is a decision you
    # cannot undo, and the only way back was an "undo all" that took every
    # other decision with it.
    known = ({a.filename for a in found.calibrations}
             | {a.filename for a in found.review}
             | {a.filename for a in found.weld_reports})
    by_hand = [gather.Aside(filename=f, why='left out by hand')
               for f in sorted(state['edits'].dropped) if f not in known]
    piles = {'lost': lost, 'cal': found.calibrations,
             'aside': list(found.review) + by_hand}
    total = sum(len(v) for v in piles.values())
    # A file put right leaves this section: it is read as a scan now, or it
    # was left out on purpose. So how far through the work somebody is cannot
    # be counted from what is still here, which is what made the progress bar
    # sit at nothing however many corrections were made. The ones that have
    # gone are counted from the corrections themselves, and the section stays
    # up while any stand, so the record of what was done does not vanish with
    # the last file it applied to.
    done = state['edits'].count
    if not total and not done:
        return

    # Fixed order, always, so an index is stable. Only the files have one; an
    # unplaced joint is corrected by its own row.
    held = state['asides'] = []
    offsets = {}
    for key, _ in TABS:
        offsets[key] = len(held)
        if key != 'lost':
            held.extend(piles[key])

    tab = state.get('tab') or next((k for k, _ in TABS if piles[k]),
                                   TABS[0][0])
    if not piles.get(tab):
        tab = next((k for k, _ in TABS if piles[k]), tab)

    # Everything that ever needed a decision: what is still waiting, plus
    # what has been dealt with and left.
    waiting = sum(1 for a in held
                  if not state['edits'].touched(a.filename, a.joint))
    waiting += sum(1 for m in lost
                   if m.joint.id not in state['edits'].riser)
    asked = done + waiting

    with _fold(state, 'aside', 'Did not count', _aside_note(total, done),
               shut_by_default=False, flush=True):
        if done:
            # How far through the correcting somebody is. Forty files to put
            # right with nothing saying how many are left is forty files with
            # no end in sight.
            ui.html('<div class="ndt-progress">'
                    f'<span class="ndt-progress-said">{done} of {asked} put '
                    f'right</span><span class="ndt-progress-bar">'
                    f'<i style="width:{round(done / asked * 100)}%"></i>'
                    '</span></div>')

        with ui.element('div').classes('ndt-tabs'):
            for key, label in TABS:
                if not piles[key]:
                    continue
                ui.html(f'<button class="ndt-tab{" on" if key == tab else ""}" '
                        f'type="button" data-ndt-tab="{key}">'
                        f'{report._esc(label)}'
                        f'<span>{len(piles[key])}</span></button>')

        with ui.element('div').classes('ndt-aside-body'):
            ui.html(f'<p class="ndt-aside-said">{report._esc(WHY[tab])}</p>')
            if not piles[tab]:
                ui.html('<div class="ndt-aside-list"><div class="ndt-aside-'
                        'none">Nothing left here. Every one has been put '
                        'right.</div></div>')
            elif tab == 'lost':
                _unplaced_list(state, lost)
            else:
                report.aside_table(list(piles[tab]), state['edits'],
                                   offsets[tab], state['sizes'])
            _corrections_note(state)


def _aside_note(total: int, done: int) -> str:
    """What the section says while it is shut."""
    said = f'{total} file{"" if total == 1 else "s"} did not count'
    return f'{said} · {done} put right' if done else said


def _tab_chosen(state: dict, key):
    state['tab'] = str(key or '') or None
    _draw(state)


def _unplaced_list(state: dict, lost) -> None:
    """
    The joints no chosen rig has, in the same list as the files beside them.

    Markup, like the other two tabs and for the same reason: this was a row of
    Quasar widgets per joint, and a select of every joint on the rig is four
    hundred options drawn once per unplaced joint. That is the shape that
    stalled the renderer and lost a campaign.
    """
    rows = []
    for placed in lost:
        joint = placed.joint
        chosen = state['edits'].riser.get(joint.id)
        said = (_riser_choices(state).get(chosen, chosen) if chosen
                else placed.how)
        rows.append(
            f'<div class="ndt-aside-row{" done" if chosen else ""}">'
            f'<div class="ndt-aside-line">'
            f'<span class="ndt-aside-what">'
            f'<span class="ndt-aside-name">{report._esc(joint.id)}</span>'
            f'<span class="ndt-aside-where">{joint.files} file'
            f'{"" if joint.files == 1 else "s"}</span></span>'
            f'<span class="ndt-aside-size"></span>'
            f'<span class="ndt-aside-why" title="{report._esc(said)}">'
            f'{report._esc(said)}</span>'
            f'<button type="button" class="ndt-act quiet" '
            f'data-ndt-disown="{report._esc(joint.id)}" '
            f'title="Its files go to the set-aside list, where this can be '
            f'undone">Not a joint</button>'
            f'<button type="button" class="ndt-act'
            f'{" undo" if chosen else ""}" '
            f'data-ndt-riser="{report._esc(joint.id)}">'
            f'{"Change it" if chosen else "Which joint is it?"}</button>'
            f'</div>' + _files_of(joint) + '</div>')
    ui.html('<div class="ndt-aside-list">' + ''.join(rows) + '</div>')


def _files_of(joint, at_most: int = 6) -> str:
    """
    What a joint that could not be placed actually holds, under its row.

    Before assigning, not after: whether NOB-VAK-DDS2-083 is Merit's 083 or
    a typo for 038 is answered by what its files are called, and that was
    a count. The first few are shown and the rest are in the tooltip.
    """
    names = [n for _p, n in filing.to_file(joint, '').files]
    if not names:
        return ''
    shown = ', '.join(report._esc(n) for n in names[:at_most])
    more = len(names) - at_most
    return (f'<div class="ndt-aside-files" title="{report._esc(", ".join(names))}">'
            + shown + (f' and {more} more' if more > 0 else '') + '</div>')


def _picks(choices: Dict[str, str], chosen: str, field: str,
           word: bool = False, rows: bool = False) -> str:
    """
    Every choice as a chip, with what is chosen lit.

    Chips rather than a select, and markup rather than widgets. Four hundred
    joints behind a drop-down is four hundred options to scroll past; the same
    four hundred as chips under a filter is three characters and one click.
    As widgets they could not be drawn at all: a select per correction is the
    shape that stalled this page once already.
    """
    return (f'<div class="ndt-picks{" rows" if rows else ""}" '
            f'data-ndt-field="{field}">') + ''.join(
        f'<button type="button" class="ndt-pick{" word" if word else ""}'
        f'{" on" if key == chosen else ""}" data-ndt-chip="{report._esc(key)}" '
        f'data-name="{report._esc(str(label).lower())}" '
        f'title="{report._esc(label)}">{report._esc(label)}</button>'
        for key, label in choices.items()) + \
        '<div class="ndt-picks-none" hidden>Nothing matches that.</div></div>'


def _choose_riser(state: dict, joint_id: str):
    """The rig's joints, as chips under a filter, for one joint."""
    if not joint_id:
        return
    fixes = state['edits']
    choices = _riser_choices(state)
    # Lit where it is now, chosen by hand or matched by name. This used to
    # open only for joints the roster could not place, so nothing was ever
    # lit; opened for a placed joint it showed no choice made, and somebody
    # could not tell whether the match had happened at all.
    state['picking'] = {'riser': fixes.riser.get(joint_id)
                        or _placed_on(state, joint_id)}
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-title">Which joint is '
            f'{report._esc(joint_id)}?</div>'
            '<p class="ndt-dlg-said">Every joint on the chosen rigs. '
            'Choosing one files this pile against it, whatever the '
            'filenames suggested. The lit one is where it is now.</p>'
            + _holds_line(state, joint_id)
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a joint" aria-label="Find a joint">'
               if len(choices) > 8 else '')
            + _picks(choices, state['picking']['riser'], 'riser',
                      rows=True)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-riserdo='
            '"clear">Clear</button>'
            '<button type="button" class="ndt-top-btn go" '
            'data-ndt-riserdo="keep">Use this joint</button></div>')
    state['riser_for'] = joint_id
    state['riser_dialog'] = dialog
    dialog.open()


def _holds_line(state: dict, joint_id: str) -> str:
    """The files behind the name, in the chooser, so the choice is informed."""
    for placed in state.get('shown') or []:
        if placed.joint.id == joint_id:
            names = [n for _p, n in filing.to_file(placed.joint, '').files]
            if names:
                return ('<p class="ndt-dlg-said ndt-dlg-files">It holds '
                        + report._esc(', '.join(names)) + '</p>')
    return ''


def _placed_on(state: dict, joint_id: str) -> str:
    """The Merit riser a joint was matched to, if it was."""
    for placed in state.get('shown') or []:
        if placed.joint.id == joint_id and getattr(placed, 'placed', False) \
                and placed.riser is not None:
            return str(placed.riser.id or '')
    return ''


def _riser_done(state: dict, what):
    """Keep or clear the joint somebody picked, and shut the dialog."""
    joint_id = state.get('riser_for')
    dialog = state.get('riser_dialog')
    if dialog is not None:
        dialog.close()
    if not joint_id:
        return
    fixes = state['edits']
    picked = (state.get('picking') or {}).get('riser') or ''
    if str(what) == 'keep' and picked:
        fixes.riser[joint_id] = picked
    else:
        fixes.riser.pop(joint_id, None)
    _rematch(state)


def _riser_choices(state: dict) -> Dict[str, str]:
    """
    Every joint on the chosen rigs, by the number a person would look for.

    The rig is written in when more than one was read, because a joint number
    is only unique within a rig: a list offering "026" twice is a list nobody
    can choose from.
    """
    rows = state['risers']
    rigs = {_rig_of(r) for r in rows}
    rigs.discard('')
    several = len(rigs) > 1

    out = {}
    for row in rows:
        rid = str(row.get('id') or '')
        if not rid:
            continue
        number = str(row.get('jointNumber') or '').strip()
        serial = str(row.get('serialNumber') or '').strip()
        label = f'{number} - {serial}' if number else serial or rid
        if several:
            label = f'{label}   ({_rig_of(row)})'
        out[rid] = label
    # By the number, as a person counts. Merit's roster comes in whatever
    # order it comes, and under the find box it read 1, 10, 100, 101, 102.
    return dict(sorted(out.items(), key=lambda kv: report._natural(kv[1])))


def _rig_of(row: dict) -> str:
    where = row.get('rig') or row.get('site') or {}
    return str(where.get('name') or '').strip() if isinstance(where, dict)         else str(where).strip()


def _disown(state: dict, joint_id: str):
    """
    Somebody said this is not a joint.

    Its files are not thrown away: they go to the set-aside list saying
    "X is not a joint", where an undo owns the joint again. A name read
    wrongly can invent a joint -- B0X read as a joint number until a zero
    typed for an O was understood -- and somebody who can see that should
    be able to say so without hunting down each of its files.
    """
    if not joint_id:
        return
    state['edits'].not_a_joint.add(joint_id)
    _rematch(state)


def _tables(state: dict, found: gather.Gathering):
    """
    The answer: every joint, tube by tube, or weld by weld.

    The one section that does not fold. Everything else on the page is either
    what was put in or reference material; this is what somebody came for.
    """
    every = _shown(state)
    shown = _looked_for(state, every)
    look = str(state.get('look') or '')
    with ui.element('div').classes('panel w-full').style('min-width: 0'):
        # Plain markup, not Quasar controls. Both of these live inside the
        # panel the page redraws, and a control that is destroyed and rebuilt
        # loses the caret in it: typing in the search box moved the focus
        # somewhere else on every character. They filter in the browser now
        # and tell the server after, so a redraw is not on the path at all.
        ui.html(
            '<div class="ndt-panel-head">'
            '<span class="ndt-panel-name">The joints</span>'
            f'<span class="ndt-panel-note" data-ndt-jcount>'
            f'{_joints_note(len(shown), len(every))}</span>'
            '<span class="ndt-panel-acts">'
            f'<input class="ndt-look" type="text" data-ndt-look '
            f'placeholder="Find a joint or a file" '
            f'aria-label="Find a joint or a file" '
            f'value="{report._esc(look)}">'
            f'<button type="button" class="ndt-only'
            f'{" on" if state["hide_done"] else ""}" data-ndt-only>'
            'Only unfinished</button>'
            '<button type="button" class="ndt-only" data-ndt-toxl>'
            'To Excel</button>'
            '</span></div>')

        with ui.element('div').style('min-width: 0'):
            if not state['matches']:
                with ui.element('div').style('padding: 12px 16px 0'):
                    hint('Choose a rig above to place these on the joints '
                         'Merit holds. Until then a joint typed two ways is '
                         'listed twice, because only the roster can say they '
                         'are one.')
            _grid(state, shown)


def _weld_slot(state: dict, found: gather.Gathering):
    """
    The campaign's girth weld report: which file it is, and a way to say so.

    Under the table because that is what it is about. It is the one file in
    the drop that is filed more than once -- it goes onto every joint that
    has a weld, so a campaign with fourteen welded joints sends it fourteen
    times -- and it belongs to all of them rather than to any one, which is
    why it cannot be a row in the table itself.

    Always drawn, even with nothing in it. A slot standing empty says the
    tool looked and found nothing, and offers the fix; no slot at all says
    the tool never thought about it, and leaves somebody wondering whether
    the report went up.
    """
    shown = _shown(state)
    welded = sum(1 for m in shown if m.joint.welds)
    reports = found.weld_reports

    with ui.element('div').classes('panel w-full').style('min-width: 0'):
        ui.html('<div class="ndt-panel-head">'
                '<span class="ndt-panel-name">Girth weld report</span>'
                f'<span class="ndt-panel-note">'
                f'{report._esc(_weld_note(reports, welded, len(shown)))}'
                '</span>'
                '<span class="ndt-panel-acts">'
                '<button type="button" class="ndt-only" data-ndt-weldpick>'
                + ('Change' if reports else 'Choose a file')
                + '</button></span></div>')

        with ui.element('div').style('padding: 12px 16px 16px'):
            if not reports:
                hint('Nothing in the drop is named like a girth weld report. '
                     'If the campaign has one, choose it and it goes on every '
                     'joint that has a weld. Files nothing else could read '
                     'are what you can choose from.')
                return
            ui.html(''.join(
                f'<div class="ndt-weld-row">'
                f'<span class="ndt-weld-name">{report._esc(a.shown)}</span>'
                f'<span class="ndt-weld-where">{report._esc(_weld_where(a))}'
                f'</span>'
                f'<button type="button" class="ndt-weld-off" '
                f'data-ndt-weldoff="{report._esc(a.filename)}">Not it</button>'
                f'</div>' for a in reports))
            if not welded:
                hint('No joint here has a girth weld, so this goes nowhere '
                     'as things stand.')


def _weld_note(reports, welded: int, joints: int) -> str:
    """What the slot says on its own head, shut or open."""
    if not reports:
        return 'none found'
    if not welded:
        return 'no joint has a weld'
    many = f'{len(reports)} files, each ' if len(reports) > 1 else ''
    return f'{many}on {welded} of {joints} joints'


def _weld_where(one) -> str:
    """The folder it came out of, which is how two of them are told apart."""
    path = one.filename.replace(chr(92), '/')
    head = path.rpartition('/')[0]
    return head or 'the top of the drop'


def _weld_choices(state: dict) -> Dict[str, str]:
    """
    What may be named as the report: the files nothing else could read.

    Not every file in the drop. A scan named as the report would be taken off
    its joint and the joint reported unfinished, which is a worse mistake
    than the one this is here to fix -- and a report that was named like a
    scan would have been read as one, so it would not be missing in the
    first place.
    """
    found = state.get('gathering')
    if not found:
        return {}
    offer = sorted(found.review + found.weld_reports,
                   key=lambda x: x.shown.lower())
    # Two yards send two reports and they are usually the same filename. The
    # leaf alone would draw the choice twice with nothing to tell the two
    # apart, so where a name is not its own the path stands in for it.
    seen = Counter(a.shown for a in offer)
    return {a.filename: (a.shown if seen[a.shown] == 1
                         else a.filename.replace(chr(92), '/'))
            for a in offer}


def _ask_weld(state: dict):
    """Which of the set-aside files is the report."""
    choices = _weld_choices(state)
    found = state.get('gathering')
    now = ([a.filename for a in found.weld_reports] if found else [])
    state['picking'] = {'weld': now[0] if len(now) == 1 else ''}

    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Which file is the girth weld '
            'report</div>'
            '<p class="ndt-dlg-said">It goes on every joint that has a girth '
            'weld. Only files nothing else could read are offered: a scan '
            'named as the report would be taken off its joint.</p>'
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a file" aria-label="Find a file">'
               if len(choices) > 8 else '')
            + (_picks(choices, state['picking']['weld'], 'weld', rows=True)
               if choices else
               '<p class="ndt-dlg-said">There is nothing to choose from: '
               'every file in the drop was read as a scan or an export.</p>')
            + '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
               'data-ndt-welddo="none">Take the current one off</button>'
               if now else '')
            + '<button type="button" class="ndt-top-btn" '
            'data-ndt-welddo="cancel">Cancel</button>'
            + ('<button type="button" class="ndt-top-btn go" '
               'data-ndt-welddo="use">Use this file</button>'
               if choices else '')
            + '</div>')
    state['weld_dialog'] = dialog
    dialog.open()


def _weld_done(state: dict, what):
    """Apply what the dialog was told, and shut it."""
    dialog = state.get('weld_dialog')
    if dialog is not None:
        dialog.close()
        state['weld_dialog'] = None
    said = str(what or '')
    if said == 'cancel':
        return
    fixes = state['edits']
    if said == 'none':
        for one in list((state.get('gathering') or gather.Gathering())
                        .weld_reports):
            fixes.weld_report[one.filename] = False
        _rematch(state)
        return
    picked = str((state.get('picking') or {}).get('weld') or '')
    if not picked:
        return
    # One report unless somebody says otherwise: choosing a second while a
    # first stands is how a campaign ends up filing two reports it does not
    # have. The one being replaced is given back to the set-aside pile.
    for one in list((state.get('gathering') or gather.Gathering())
                    .weld_reports):
        if one.filename != picked:
            fixes.weld_report[one.filename] = False
    fixes.weld_report[picked] = True
    _rematch(state)


def _weld_off(state: dict, filename):
    """Take one file back off the slot."""
    name = str(filename or '')
    if not name:
        return
    state['edits'].weld_report[name] = False
    _rematch(state)


def _grid(state: dict, shown):
    """
    Every joint as one row, and the opened ones with their detail under them.

    One block of markup with one delegated handler. Two hundred and twenty-five
    joints is two hundred and twenty-five rows and about fourteen hundred
    badges, which is nothing as markup and would be a page that never draws as
    widgets. This page has been broken that way once already.
    """
    wanted = [m for m in shown
              if not state['hide_done'] or not m.joint.complete]
    ordered = report.in_order(wanted, state['order'], state['down'])
    # The empty state is drawn inside the table rather than in place of it, so
    # the search box and the filter that emptied it are still on screen to be
    # undone. Hidden rather than left out when there is something to show:
    # the browser decides which of the two is up, without asking.
    ui.html('<div class="ndt-scroll"><div class="ndt-grid">'
            + grid.heading(state['order'], state['down'])
            + grid.rows(ordered, state['opened'])
            + '<div class="ndt-nohit"' + ('' if not ordered else ' hidden')
            + '><b>No joint matches</b><span>Clear the search, or turn off '
            '"only unfinished".</span></div>'
            + '</div></div>'
            + '<div class="ndt-foot"><span class="ndt-foot-said">A cell is '
            'one tube. S is the scan and D the data export, each with how '
            'many arrived; a dashed badge is the one that never did. Open a '
            'joint for the filenames.</span>' + grid.LEGEND + '</div>')


def _joints_note(shown: int, every: int) -> str:
    """How many joints, and how many of them a filter is letting through."""
    if shown == every:
        return f'{every} joint{"" if every == 1 else "s"}'
    return f'{shown} of {every} joints'


def _looked_for(state: dict, matches):
    """
    The joints a search matches, by anything a person might type.

    The joint as the files wrote it, the number Merit holds, the rig, and the
    filenames themselves -- because "which joint was that scan on" is asked at
    least as often as "show me joint 26".
    """
    look = str(state.get('look') or '').strip().upper()
    if not look:
        return matches

    def hit(m):
        bits = [m.joint.id, *m.joint.spellings]
        if getattr(m, 'placed', False):
            bits += [m.riser.number, m.riser.serial, m.riser.rig]
        for piece in m.joint.pieces.values():
            bits += [piece.scan or '', piece.data or '', *piece.spares]
        for weld in m.joint.welds:
            bits += [weld.scan or '', weld.data or '']
        return any(look in str(b).upper() for b in bits if b)

    return [m for m in matches if hit(m)]


def _set(state: dict, key: str, value):
    state[key] = value
    _draw(state)


def _noted(state: dict, key: str, value):
    """
    Remember what the browser is already showing, without drawing it again.

    The search and the unfinished filter hide rows in the page. The server is
    told so that the next redraw, for some other reason, comes back filtered
    the same way; redrawing here would undo the very thing that was just
    done, and take the caret with it.
    """
    state[key] = value


def _undo_one(state: dict, at):
    """
    Take one correction back off, by the index the button carried.

    Guarded rather than trusted, like the fix button beside it: the row was
    drawn against a list a redraw may since have replaced, so a stale click
    has to do nothing rather than undo whichever file now holds that place.
    """
    held = state.get('asides') or []
    try:
        which = held[int(at)]
    except (TypeError, ValueError, IndexError):
        return
    state['edits'].clear(which.filename)
    # A file set aside because its joint was disowned is put back by owning
    # the joint again: the decision was about the joint, and undoing it for
    # one file while the joint stays disowned would be no undo at all.
    if getattr(which, 'joint', ''):
        state['edits'].own(which.joint)
    _rematch(state)


def _undo_all(state: dict):
    state['edits'] = corrections.Edits()
    _rematch(state)


# ------------------------------------------------------------ step four

def _to_merit(state: dict):
    """
    The one section that writes. Everything above it reads.

    Its own panel rather than a fold, because a fold says "reference" and
    this is the last thing somebody does. Nothing in it happens without being
    asked for: no joint is filed because it looked ready.
    """
    busy = state.get('busy') or ''
    with ui.element('div').classes('panel w-full').style('min-width: 0'):
        ui.html('<div class="ndt-panel-head">'
                '<span class="ndt-panel-name">File to Merit</span>'
                f'<span class="ndt-panel-note">{report._esc(tofile.note(state))}'
                '</span>'
                '<span class="ndt-panel-acts">'
                '<button type="button" class="ndt-only" data-ndt-look-insp'
                + (' disabled' if busy else '') + '>'
                + ('Looking...' if busy == 'inspections'
                   else 'Find inspections') + '</button>'
                '<button type="button" class="ndt-only" data-ndt-takeoff'
                + (' disabled' if busy else '') + '>Remove NDT files</button>'
                '<button type="button" class="ndt-top-btn go" data-ndt-send'
                + (' disabled' if busy else '') + '>'
                + ('Sending...' if busy == 'send' else 'Send ticked joints')
                + '</button>'
                '</span></div>')

        with ui.element('div').style('padding: 12px 16px 0'):
            _when_fields(state)
            if busy == 'inspections':
                ui.html('<div class="ndt-busy"><span class="ndt-spinner">'
                        '</span><span>Asking Merit which inspections these '
                        'can go on...</span></div>')
            elif busy == 'removing':
                # No bytes move, but three calls an inspection over seventy of
                # them is a long quiet minute, and a removal is not something
                # to leave somebody wondering about.
                ui.html('<div class="ndt-busy"><span class="ndt-spinner">'
                        '</span><span>Taking files off the inspections and '
                        'submitting them again...</span></div>')
            else:
                said = state.get('file_note') or (
                    'Only ad hoc and major inspections take NDT files. Tick '
                    'the joints to file, and send them.')
                hint(said)

        running = state.get('running') or {}
        ui.html(
            f'<div class="ndt-run"{"" if running else " hidden"}>'
            '<span>' + report._esc(running.get('said', ''))
            + '</span><span class="ndt-run-bar"><i style="width:'
            + str(running.get('at', 0)) + '%"></i></span>'
            '<button type="button" class="ndt-run-stop" data-ndt-stop>'
            'Stop</button></div>')

        # Its own element, because a run redraws this and nothing else. It
        # used to redraw the page between joints: the whole answer column,
        # figures, two hundred grid rows and every aside list, once per joint
        # while an upload was in flight. That is what put the page into
        # "waiting for reconnection" for the length of a campaign.
        state['file_body'] = ui.element('div').style('padding: 12px 16px 16px')
        with state['file_body']:
            _unread_note(state)
            _occupied_note(state)
            _filing_body(state)


def _unread_note(state: dict):
    """
    How far the background reading has got, while it is still going.

    The search does not say what an inspection holds; only reading the record
    does, one at a time. So it is read without being asked for, in the
    background, and this says so rather than leaving the rows saying "not
    checked" with nothing explaining why or for how long.
    """
    left = len(tofile.still_to_read(state))
    if not left:
        return
    if state.get('reading'):
        whole = len(tofile.headed_for(state))
        ui.html('<div class="ndt-busy" style="margin-bottom:12px">'
                '<span class="ndt-spinner"></span><span>Reading what is '
                f'already on these inspections... {whole - left} of {whole}'
                '</span></div>')
        return
    # "Could not be read" was wrong: this counts the ones nobody has read,
    # and a read that fails is remembered as read so the loop does not come
    # back to it for ever. The two are different, and the wrong one sent
    # somebody looking for a fault in Merit.
    ui.html('<div class="ndt-warn quiet">'
            f'{left} of the inspections these are headed for '
            f'{"has" if left == 1 else "have"} not been read yet, so what is '
            'in their NDT sections is not known. Open one to look.</div>')


def _occupied_note(state: dict):
    """
    Which of the ticked joints are headed somewhere that already holds scans.

    Before the run rather than after it. Adding to an inspection that already
    has NDT files is sometimes exactly right, a second campaign or an export
    arriving a week after its scan, and sometimes the same campaign going up
    twice. It is not blocked, because only the person filing knows which; it
    is said, because afterwards nothing says it at all.
    """
    over = tofile.already_filed(state)
    if not over or state.get('busy'):
        return
    ui.html('<div class="ndt-warn">'
            f'<b>{len(over)} of the ticked joints</b> are going onto an '
            'inspection whose NDT section already holds files: '
            f'{report._esc(", ".join(over[:4]))}'
            + (' and others' if len(over) > 4 else '')
            + '. Only what is not there yet goes up: a file with the same '
            'name as one already on the inspection is left alone. That is '
            'also how a forgotten girth weld report is added on its own.'
            '</div>')


def _filing_body(state: dict):
    ui.html('<div class="ndt-aside-list">' + tofile.rows_html(state)
            + '</div>')
    _confirm_row(state)


def _draw_filing(state: dict):
    """
    Redraw the filing list alone.

    Everything else on the page is unchanged by a joint going up, and
    rebuilding it all between joints is what made the socket time out.
    """
    body = state.get('file_body')
    if not _alive(body):
        # Nothing to refresh yet, or nothing to refresh into: a body that
        # was never made, or one whose page has gone. Not a reason to draw
        # the whole page either way.
        return
    tofile.forget_suggestions(state)
    body.clear()
    with body:
        _filing_body(state)


def _when_fields(state: dict):
    """
    Which inspections to look at: the recent ones, or a window somebody types.

    Two dates for a campaign filed the week it was run is work nobody should
    have to do, and a year of inspections is a list nobody can read. So the
    common answer is a button and the uncommon one is still there.
    """
    which = state.get('window') or 'latest'
    ui.html(
        '<div class="ndt-when">'
        f'<button type="button" class="ndt-shape'
        f'{" on" if which != "range" else ""}" '
        f'data-ndt-when="latest">Latest major or ad hoc</button>'
        f'<button type="button" class="ndt-shape{" on" if which == "range" else ""}" '
        f'data-ndt-when="range">Between dates</button>'
        + ('<input type="date" data-ndt-from '
           f'value="{report._esc(state.get("from") or "")}" '
           'aria-label="From">'
           '<input type="date" data-ndt-to '
           f'value="{report._esc(state.get("to") or "")}" aria-label="To">'
           if which == 'range' else '')
        + '</div>')


def _confirm_row(state: dict):
    """
    What is written and waiting to be confirmed, and the two ways to do it.

    Two, because the second-person rule is a rule about the record and not
    about who is sitting at the machine. Usually the approver signs in here;
    sometimes the approver is the person already signed in, and a tool that
    cannot say so sends them to Merit to do by hand what this could do.

    The buttons are markup in one row with the words, rather than a paragraph
    and a button that happen to be near each other. Emitted separately they
    were each wrapped in a div of their own, so the margin meant to push them
    right had nothing to push and they sat wherever they fell.
    """
    waiting = tofile.awaiting(state)
    if not waiting:
        # Nothing left to confirm is worth saying out loud when something was
        # confirmed a moment ago. Silence there reads as the buttons having
        # vanished rather than as the work being over.
        over = tofile.confirmed(state)
        if over:
            ui.html('<div class="ndt-doing flat"><span class="ndt-doing-said">'
                    f'{len(over)} inspection{"" if len(over) == 1 else "s"} '
                    'confirmed. Nothing is left waiting.</span></div>')
        _result_line(state)
        return
    busy = state.get('busy') == 'confirm'
    ui.html(
        '<div class="ndt-doing">'
        f'<span class="ndt-doing-said">{len(waiting)} inspection'
        f'{"" if len(waiting) == 1 else "s"} submitted, waiting to be '
        'confirmed.</span>'
        '<span class="ndt-doing-acts">'
        f'<button type="button" class="ndt-top-btn" data-ndt-confirmme'
        f'{" disabled" if busy else ""}>Confirm as me</button>'
        f'<button type="button" class="ndt-top-btn go" data-ndt-approve'
        f'{" disabled" if busy else ""}>Confirm as someone else</button>'
        '</span></div>')
    _result_line(state)


def _result_line(state: dict):
    """
    What just happened, said where the thing that did it is.

    A result that appears only in a heading somewhere above is a result
    nobody sees, and "it worked" is exactly the thing somebody is standing
    there waiting to be told.
    """
    said = state.get('result') or ''
    if state.get('busy') == 'confirm':
        ui.html('<div class="ndt-result busy">Confirming with Merit...</div>')
        return
    if not said:
        return
    ui.html(f'<div class="ndt-result{" bad" if state.get("result_bad") else ""}">'
            f'{report._esc(said)}</div>')


def _confirm_as_me(state: dict):
    """
    Confirm under the sign-in already in use.

    The second-person rule is about the record. When the approver is the
    person already here, saying so plainly is better than sending them to
    Merit to do the same thing by hand.
    """
    ids = tofile.awaiting(state)
    if not ids or state.get('busy'):
        return
    state['busy'] = 'confirm'
    state['result'] = ''
    _draw_filing(state)

    async def go():
        try:
            got = await tofile.confirm_here(state, ids)
            _confirmed(state, got, '')
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Confirming failed: {exc}')
            _confirmed(state, [], f'Could not confirm: {exc}')

    asyncio.create_task(go())


def _confirmed(state: dict, got, wrong: str):
    """Say what came of it, in words, where the button was."""
    state['busy'] = ''
    if wrong:
        state['result'], state['result_bad'] = wrong, True
        _draw_filing(state)
        return
    bad = [f'{s}' for _i, ok, s in got if not ok]
    good = len(got) - len(bad)
    state['result_bad'] = bool(bad)
    state['result'] = (
        f'{good} inspection{"" if good == 1 else "s"} confirmed.'
        + (f' {len(bad)} refused: ' + '; '.join(bad[:2]) if bad else ''))
    if good:
        # Confirmed inspections are no longer waiting, so the buttons go.
        for done in (state.get('filed') or {}).values():
            if done.ok and not any(s.what == 'confirmed' for s in done.steps):
                done.steps.append(filing.Step('confirmed', True))
    _draw_filing(state)


def _look_for_inspections(state: dict, again: bool = True,
                          quiet: bool = False):
    """
    Ask Merit what this campaign could be filed against.

    Asked without being told to, once there is a rig and a drop. The button
    was the only way to run it, so a page that had everything it needed sat
    saying no inspections until somebody found the button and pressed it,
    which reads as an answer rather than as a question nobody asked.
    """
    if state.get('busy') == 'inspections':
        return
    if not again and (state.get('inspections') or state.get('asked_merit')):
        return
    state['asked_merit'] = True
    state['busy'] = 'inspections'
    # `quiet` when the caller is a draw already in progress. Drawing again
    # from inside a draw re-enters it, and on the first one the panel this
    # would refresh does not exist yet, so it fell back to redrawing the
    # whole page from halfway through drawing the whole page. The draw that
    # is running renders the busy state anyway, having just been told.
    if not quiet:
        _draw_filing(state)

    async def go():
        try:
            await tofile.look_for_inspections(state)
        finally:
            state['busy'] = ''
        _draw(state)
        # Now that there are candidates, find out what is on them. Nobody
        # asked, and nobody should have to: it is part of deciding what to
        # tick, and a check that waits to be asked for is a check somebody
        # does after they have decided.
        _read_them(state)

    asyncio.create_task(go())


def _dates(state: dict, said):
    """The typed window, remembered without drawing anything."""
    if not isinstance(said, dict):
        return
    state['from'] = str(said.get('from') or '')
    state['to'] = str(said.get('to') or '')


#: How many inspections to read at once. Merit takes one per request and a
#: rig can be two hundred joints; a handful at a time keeps the page moving
#: without turning somebody else's API into the thing that falls over.
AT_A_TIME = 8


async def _to_excel(state: dict):
    """
    Every identified joint, its files and their paths, as a workbook.

    One row per file. Two hundred and twenty-five joints is not a thing to
    work through in a browser, and "which file went where" is the question
    somebody takes away from this page and answers to somebody else.

    The rows are taken on the event loop, where the table lives, and the
    workbook is built in a worker: openpyxl over a few thousand files is
    seconds, and on the loop those seconds are every browser on the server
    standing still. A coroutine, so NiceGUI keeps it in the page's slot and
    the download reaches this browser after the wait.
    """
    # An empty table exports too, and that is the point of it: the workbook
    # with nothing in it is the template for filling one in by hand. A button
    # that only works once you already have the answer is no use to somebody
    # who is trying to describe a campaign they cannot drop.
    shown = _shown(state)
    rows = grid.file_rows(shown)
    joints = grid.joint_rows(shown)
    rigs = sorted({r['rig'] for r in joints if r['rig']})
    when = datetime.now().strftime('%Y-%m-%d_%H%M')
    try:
        blob = await asyncio.to_thread(
            sheet.write, rows, campaign=', '.join(rigs), joints=joints)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not write the workbook: {exc}')
        _say(state, f'Could not write the workbook: {exc}', bad=True)
        return
    if rows:
        ui.download(blob, f'ndt-joints-{when}.xlsx')
        _say(state, f'{len(rows)} file{"" if len(rows) == 1 else "s"} '
                    f'exported across {len(joints)} joint'
                    f'{"" if len(joints) == 1 else "s"}.')
        return
    ui.download(blob, 'ndt-template.xlsx')
    _say(state, 'Template exported. Put one path per row in the Path column '
                'of the Files sheet, leave the rest blank, and bring it back '
                'through "From a spreadsheet".')


async def _from_excel(state: dict, said):
    """
    A campaign described by a workbook rather than by a folder.

    The alternative to dropping the folder: the module only ever reads names,
    so a list of names is a complete description of a campaign as far as the
    reading, sorting and counting go. The paths go through exactly the path a
    drop takes, so nothing downstream knows or cares which it was.

    It arrives base64 over the socket rather than through the upload route. A
    list of names is a few hundred kilobytes, and that route is for scans on
    their way to Merit and should go on taking only those.

    Opened in a worker, as the export is written in one: openpyxl loading a
    workbook is the same seconds either way round.
    """
    if not isinstance(said, dict):
        return
    import base64
    raw = str(said.get('data') or '')
    if not raw:
        return
    try:
        blob = base64.b64decode(raw.split(',', 1)[-1])
    except Exception as exc:                                  # noqa: BLE001
        _say(state, f'That file could not be read: {exc}', bad=True)
        return
    got = await asyncio.to_thread(sheet.read, blob)
    if not got.ok:
        _say(state, got.trouble, bad=True)
        return
    state['from_sheet'] = True
    _take(state, got.files)
    fixed = _sheet_corrections(state, got)
    told = (f'{got.count} path{"" if got.count == 1 else "s"} read from '
            f'{report._esc(str(said.get("name") or "the workbook"))}.')
    if fixed:
        told += (f' {fixed} disagreed with the filename and were taken as '
                 f'corrections.')
    if got.blank:
        told += (f' {got.blank} row{"" if got.blank == 1 else "s"} had no '
                 'path and were skipped.')
    if got.odd_lines:
        told += (' Not understood as lines: '
                 + ', '.join(got.odd_lines[:3]) + '.')
    _say(state, told + ' These can be sorted and corrected, but filing to '
                       'Merit needs the folder dropped: a workbook holds the '
                       'names and not the files.')


def _sheet_corrections(state: dict, got) -> int:
    """
    Take the joint and line columns as corrections, where they disagree.

    Only where they disagree. A workbook exported and brought straight back
    carries the parser's own answer in those columns, and recording that as a
    correction would fill the corrections list with two hundred decisions
    nobody made. So each is read against what the path itself says, and only
    the differences are kept.

    This is the bulk version of the put-it-right dialog, which is the whole
    reason those two columns are read at all while the rest are not: which
    joint and which line a file belongs to is a person's judgement, and doing
    two hundred of them in a spreadsheet beats two hundred dialogs. What
    stays unread is Merit's answers and this page's arithmetic, because a
    number typed over those would be a fact invented in Excel.
    """
    fixes = state['edits']
    plan = state['plan']
    made = 0
    for path, told in (got.said or {}).items():
        was = naming.read(path, joint_depth=plan.joint_depth,
                          shape=plan.joint_shape or None)
        want_joint = str(told.get('joint') or '')
        if want_joint and want_joint != (was.joint or ''):
            fixes.joint[path] = want_joint
            made += 1
        line = sheet.as_line(told.get('line'))
        if line is None:
            continue
        what, where = line
        if what and what != (was.what or ''):
            fixes.what[path] = what
            made += 1
        if where and where != (was.where or ''):
            fixes.where[path] = where
            made += 1
    if made:
        _rematch(state)
    return made


def _say(state: dict, words: str, bad: bool = False):
    """Put a word about what just happened where it can be seen."""
    state['result'], state['result_bad'] = words, bad
    _draw(state)


def _read_them(state: dict, only: str = '', quiet: bool = False):
    """
    Read what is on these inspections, without being asked to.

    In the background and a handful at a time, updating the rows as each
    handful lands, so the answer arrives while somebody is still deciding
    what to tick rather than after they have decided.

    Guarded against starting twice: a draw happens for all sorts of reasons
    and every one of them would otherwise start another loop.

    Started from every draw, not only after a search. It used to run once,
    when the inspections came back, and never again -- so a joint placed on
    a rig afterwards, or an inspection picked by hand afterwards, sat at
    "not checked" until somebody clicked it. The guard makes this cheap:
    with nothing new to read it returns at once.

    Not while a run is writing. The reader would fetch an inspection the run
    is about to change and store the old shape after the run has dropped it,
    and the row would be wrong in the way it was wrong before.

    `quiet` when the caller is a draw already in progress: drawing the
    filing panel from inside the draw that is building it re-enters it. The
    draw under way renders the reading state anyway, having just been told.
    """
    if state.get('reading') or state.get('busy'):
        return
    ids = [only] if only else tofile.still_to_read(state)
    if not ids:
        return
    state['reading'] = True
    if not quiet:
        _draw_filing(state)

    async def go():
        try:
            while True:
                batch = ([only] if only
                         else tofile.still_to_read(state)[:AT_A_TIME])
                if not batch:
                    break
                wrong = await tofile.read_some(state, batch)
                if wrong:
                    state['result'], state['result_bad'] = wrong, True
                # After each handful, so the rows fill in as they come rather
                # than all at the end.
                _draw_filing(state)
                if only:
                    break
        finally:
            state['reading'] = False
        _draw_filing(state)

    asyncio.create_task(go())


def _look_inside(state: dict, joint_id):
    """
    Open one joint's inspections and what each already holds.

    The record is read first if nobody has read it. Clicking the cell that
    says "not checked" and being shown "not checked" again would be a poor
    joke.
    """
    joint_id = str(joint_id or '')
    if not joint_id or state.get('busy'):
        return
    picked = tofile.chosen_for(state, joint_id)
    if picked and not tofile.read_yet(state, picked):
        # Ahead of the queue: this is the one somebody is looking at.
        async def go():
            await tofile.read_some(state, [picked])
            _draw_filing(state)
            _show_where(state, joint_id)

        asyncio.create_task(go())
        return
    _show_where(state, joint_id)


def _show_where(state: dict, joint_id: str):
    """
    Which inspection this joint's scans go on, and what is on each already.

    The files in an inspection's NDT section are named rather than counted.
    "Three files already" is a warning; "AMS-001-MW.scn already" says at a
    glance whether this is the same campaign going up twice or a different
    one being joined.
    """
    offered = tofile.suggest(state).get(joint_id) or []
    picked = tofile.chosen_for(state, joint_id)
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-title">Where do {report._esc(joint_id)}\'s '
            'scans go?</div>'
            '<p class="ndt-dlg-said">Every major and ad hoc inspection on '
            'this joint. What is listed under one is already in its main tube '
            'NDT section; sending adds to it rather than replacing it.</p>'
            + _where_rows(state, offered, picked)
            + '<div class="ndt-dlg-acts">'
            '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
            'Close</button></div>')
    state['approve_dialog'] = dialog
    state['where_for'] = joint_id
    dialog.open()


def _where_rows(state: dict, offered, picked) -> str:
    if not offered:
        return ('<p class="ndt-dlg-said">No major or ad hoc inspection on '
                'this joint. Only those two kinds take NDT files.</p>')
    out = []
    for one in offered:
        when = one.when.strftime('%d %b %Y') if one.when else 'undated'
        body = tofile.detail_of(state, one.id)
        if body is None:
            held = ('<span class="ndt-where-note">not read yet</span>')
        else:
            names = filing.names_here(body)
            held = ('<ul class="ndt-where-files">'
                    + ''.join(f'<li>{report._esc(n)}</li>' for n in names)
                    + '</ul>') if names else (
                '<span class="ndt-where-note empty">NDT section is '
                'empty</span>')
        out.append(
            f'<button type="button" class="ndt-where-row'
            f'{" on" if one.id == picked else ""}" '
            f'data-ndt-pickinsp="{report._esc(one.id)}">'
            f'<span class="ndt-where-head">'
            f'<b>{report._esc(one.kind_name)}</b> · {when}'
            f' · {report._esc(one.status.title() or "unknown")}</span>'
            + held + '</button>')
    return '<div class="ndt-where-list">' + ''.join(out) + '</div>'


def _pick_inspection(state: dict, inspection_id):
    """Send this joint's scans to the inspection somebody just chose."""
    joint_id = state.get('where_for')
    ident = str(inspection_id or '')
    if not joint_id or not ident:
        return
    state.setdefault('pick', {})[joint_id] = ident
    _shut_approver(state)
    if not tofile.read_yet(state, ident):
        _read_them(state, only=ident)
        return
    _draw_filing(state)


def _when_chosen(state: dict, which):
    """
    The window changed, so what was found against the old one is stale.

    Cleared rather than left: a list found over four months, still on screen
    under a heading that now says every inspection, is a screen that lies.
    """
    state['window'] = str(which or 'latest')
    state['inspections'] = []
    state['asked_merit'] = False
    _draw(state)
    if state['window'] != 'range':
        _look_for_inspections(state)


def _ticked(state: dict, said):
    """A joint ticked or unticked. Remembered without drawing anything."""
    if not isinstance(said, dict):
        return
    joint_id = str(said.get('id') or '')
    if not joint_id:
        return
    ticked = state.setdefault('ticked', set())
    if said.get('on'):
        ticked.add(joint_id)
    else:
        ticked.discard(joint_id)


def _tick_all(state: dict, on: bool):
    """
    Every joint that could go, or none of them, from the box in the heading.

    Two hundred and twenty-five tick boxes is not a thing to ask somebody to
    click. Only the ones with somewhere to go are ticked: ticking a joint
    that cannot be sent would be a count that means nothing.
    """
    state['ticked'] = set(tofile.tickable(state)) if on else set()
    _draw_filing(state)


def _send_ticked(state: dict):
    """
    Open a door for every ticked joint, and hand the browser the lot.

    All of them up front rather than one at a time. A run used to cost a
    round trip through this server between every joint before the next byte
    moved, and worse, it depended on this server reaching the browser to
    start each one: if that call did not land the queue stopped, with the bar
    showing a joint that would never begin and nothing saying so.

    A run holds paths and no bytes, so a hundred of them open at once is a
    few hundred bytes. The browser works through the plan; each joint's
    record is written here as its "done" arrives, while the next joint's
    files are already going up.
    """
    waiting = tofile.to_send(state)
    if not waiting:
        _say(state, 'Nothing is ticked that has somewhere to go.', bad=True)
        return

    plan = []
    for placed in waiting:
        run = tofile.open_run(state, placed)
        if run is None:
            continue
        # Named as the row names it: the Merit number where the joint is on
        # a rig, the gathered id where it is not. The run line said
        # NOB-VAK-DDS2-083 while the row above it said 109, and somebody
        # reading both had to work out they were the same joint.
        plan.append({'token': run.token, 'joint': tofile.shown_as(placed),
                     'paths': run.wanted})
    if not plan:
        _say(state, 'Nothing is ticked that has any files to send.', bad=True)
        return

    state['busy'] = 'send'
    state['result'] = ''
    state['stopping'] = False
    files = sum(len(one['paths']) for one in plan)
    state['running'] = {
        'at': 0,
        'said': f'Starting: {len(plan)} joint'
                f'{"" if len(plan) == 1 else "s"}, {files} files'}
    _draw(state)
    ui.run_javascript(f'window.ndtFileAll({json.dumps(plan)})')


def _ask_remove(state: dict, wide: bool = False):
    """
    What a removal would take off, named, before anything is taken.

    Two scopes and the screen makes somebody choose: what this session filed,
    which is the undo, or everything in the NDT section whoever put it there,
    which is a clear-out. They are offered separately because they are
    different things, and the narrow one is offered first.

    A removal cannot be undone by pressing something else, so nothing here
    happens on opening: it lists, and waits.
    """
    if state.get('busy'):
        return
    jobs = tofile.to_remove(state, mine_only=not wide)
    state['removing'] = jobs
    state['remove_wide'] = wide
    files = sum(len(one['names']) for one in jobs)
    ticked = len(state.get('ticked') or set())

    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Remove NDT files from Merit</div>'
            + f'<p class="ndt-dlg-said">{_remove_words(jobs, files, wide)}</p>'
            + f'<p class="ndt-dlg-said">{_remove_aim(ticked)}</p>'
            + _remove_list(jobs)
            + '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
               'data-ndt-widen>Show everything in NDT</button>'
               if not wide else
               '<button type="button" class="ndt-top-btn apart" '
               'data-ndt-narrow>Only what this session filed</button>')
            + '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
            'Cancel</button>'
            + (f'<button type="button" class="ndt-top-btn go" '
               f'data-ndt-doremove>Remove {files} file'
               f'{"" if files == 1 else "s"}</button>' if jobs else '')
            + '</div>')
    state['approve_dialog'] = dialog
    dialog.open()


def _remove_words(jobs, files: int, wide: bool) -> str:
    """
    What this is about to do, in a sentence, before it does it.

    Two ways of having nothing to remove, and they mean opposite things: an
    empty narrow scope says this session has not filed anything here yet, and
    an empty wide one says the inspections are bare. Saying "nothing to
    remove" for both would leave somebody thinking the wide scope had already
    been checked.
    """
    if not jobs and not wide:
        return ('Nothing to remove: no inspection these joints are on has '
                'NDT files this session put there. Files somebody else put '
                'there are left alone unless you ask for them below.')
    if not jobs:
        return ('Nothing to remove: no inspection these joints are on has '
                'anything in its NDT section.')
    many = '' if files == 1 else 's'
    those = '' if len(jobs) == 1 else 's'
    # The scope belongs in the same sentence as the number. It used to sit in
    # a line of its own underneath, where it read as a heading for the list
    # rather than as a warning about the 264, and somebody had to ask whether
    # the wide scope really meant everybody's files.
    scope = ('<b class="ndt-said-bad">everything in their NDT section, '
             'including files this session did not put there and files '
             'somebody uploaded years ago</b>' if wide else
             'the files this session filed, and nothing else')
    return (f'This takes <b>{"all " if wide else ""}{files} file{many}</b> '
            f'off <b>{len(jobs)} inspection{those}</b> &mdash; {scope}. '
            'Each inspection is then saved and submitted again, so a second '
            'person has to confirm it: they come back to the confirming '
            'buttons on this panel when the removal is done. It cannot be '
            'undone from here.')


def _remove_aim(ticked: int) -> str:
    """
    Which joints this is pointed at, said before the list rather than left to
    be worked out from it.

    Somebody opening this with nothing ticked is looking at the whole
    campaign, and eighteen joints and one joint look much the same at a
    glance when the list scrolls.
    """
    if ticked:
        return (f'Pointed at the <b>{ticked} joint'
                f'{"" if ticked == 1 else "s"} you have ticked</b>. Untick '
                'to cover fewer, tick more to cover more.')
    return ('Nothing is ticked, so this covers <b>every joint here</b>. '
            'Tick the joints you mean and open this again to aim it.')


def _remove_list(jobs) -> str:
    """Every file that would go, under the joint it would go from."""
    if not jobs:
        return ''
    out = []
    for one in jobs:
        out.append(
            '<div class="ndt-where-row">'
            f'<span class="ndt-where-head"><b>{report._esc(one["joint"])}</b>'
            f' - {len(one["names"])} file'
            f'{"" if len(one["names"]) == 1 else "s"}</span>'
            '<ul class="ndt-where-files">'
            + ''.join(f'<li>{report._esc(n)}</li>' for n in one['names'])
            + '</ul></div>')
    return '<div class="ndt-where-list gone">' + ''.join(out) + '</div>'


def _do_remove(state: dict):
    """Take them off, having said exactly which."""
    jobs = state.get('removing') or []
    if not jobs or state.get('busy'):
        return
    _shut_approver(state)
    state['busy'] = 'removing'
    state['result'] = ''
    _draw(state)

    async def go():
        try:
            got = await tofile.remove_from(state, jobs)
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Removing failed: {exc}')
            state['busy'] = ''
            _say(state, f'Could not remove: {exc}', bad=True)
            return
        state['busy'] = ''
        state['removing'] = []
        bad = [d for d in got if not d.ok]
        gone = sum(len(job['names'])
                   for job, done in zip(jobs, got) if done.ok)
        said = (f'{gone} file(s) taken off {len(got) - len(bad)} '
                'inspection(s). They are submitted again and want '
                'confirming.')
        if bad:
            first = bad[0].failed_at
            said += (f' {len(bad)} did not go: '
                     + (first.said if first else 'no reason given'))
        _say(state, said, bad=bool(bad))
        # Same reason as a filing: what was on those inspections is not what
        # is on them now, so the rows are told to look again.
        _read_them(state)

    asyncio.create_task(go())


def _stop_run(state: dict):
    """
    Stop after the file in flight.

    The browser has already been told and breaks at the next one; this is so
    the page says what is happening rather than looking as though the button
    did nothing while the last file finishes.
    """
    if not state.get('busy'):
        return
    state['stopping'] = True
    running = state.get('running') or {}
    running['said'] = 'Stopping after the file that is going now...'
    state['running'] = running
    _run_bar(state)


def _run_stopped(state: dict, said):
    """The browser stopped where it was told to."""
    asyncio.create_task(_finish_run(state, said, stopped=True))


def _run_all(state: dict, said):
    """The browser worked through the whole plan."""
    asyncio.create_task(_finish_run(state, said, stopped=False))


async def _finish_run(state: dict, said, stopped: bool):
    """
    The end of a run: once the files are up and the records are written.

    Two ends, and the browser only knows the first. It says "all done" the
    instant its last byte lands, and the last joint's record is still being
    written here for some seconds after -- four calls to Merit. Drawn at
    the browser's word, the panel came from an empty filed pile: it said
    "Nothing was sent", left the joint ticked, and showed the inspection
    as it was before the run. The row patch that followed was the only
    thing saying otherwise, and a patch is not a page.

    So this waits for the writes, and says so while it does.
    """
    if not isinstance(said, dict):
        said = {}
    pending = [t for t in (state.get('writing') or set()) if not t.done()]
    if pending:
        running = state.get('running') or {}
        running['at'] = 100
        running['said'] = (
            f'Files are up. Writing the last inspection record'
            f'{"" if len(pending) == 1 else "s"}...')
        state['running'] = running
        _draw_filing(state)
        await asyncio.gather(*pending, return_exceptions=True)

    state['busy'] = ''
    state['running'] = None
    state['stopping'] = False
    if stopped:
        joints = int(said.get('joints') or 0)
        files = int(said.get('files') or 0)
        state['file_note'] = (
            f'Stopped after {joints} joint{"" if joints == 1 else "s"} and '
            f'{files} file{"" if files == 1 else "s"}. What went up is on '
            'Merit; the joints not reached are still ticked, so sending '
            'again carries on from here.')
    else:
        state['file_note'] = _run_over(state)
    _draw(state)
    # The inspections just written to were dropped from the read pile, being
    # no longer what we last read. Read again, so the rows say what is on
    # them now rather than what was on them before the run.
    _read_them(state)


def _run_over(state: dict) -> str:
    done = state.get('filed') or {}
    good = sum(1 for o in done.values() if o.ok)
    bad = len(done) - good
    if not done:
        return 'Nothing was sent.'
    said = (f'{good} joint{"" if good == 1 else "s"} filed and submitted')
    if bad:
        said += f', {bad} did not go. Each row says what stopped it.'
    else:
        said += '. They are waiting for a second person to confirm them.'
    return said


def _run_on(state: dict, said):
    """
    Where the run has got to. The bar moves; the page is not rebuilt.

    Counted over the whole run rather than the joint in hand, because "four
    of eight" says nothing about a campaign of nine hundred files, and the
    question somebody watching this asks is how long it has left.
    """
    if not isinstance(said, dict) or not state.get('busy'):
        return
    done, whole = int(said.get('done') or 0), int(said.get('whole') or 1)
    # Not on every file. Nine hundred files is nine hundred messages down a
    # connection already carrying the files themselves, to move a bar a
    # tenth of a percent. Four times a second is more than anybody reads,
    # and the last one always goes so the bar ends where it should.
    now = time.monotonic()
    if done < whole and now - float(state.get('bar_at') or 0) < 0.25:
        return
    state['bar_at'] = now
    running = state.get('running') or {}
    # By weight where the browser could weigh it. Files counted equally makes
    # a bar that sits still through a 250 MB scan and then jumps a third.
    running['at'] = int(said.get('at') if said.get('at') is not None
                        else done / max(whole, 1) * 100)
    if state.get('stopping'):
        running['said'] = 'Stopping after the file that is going now...'
    else:
        rate = str(said.get('rate') or '')
        mb = said.get('mb')
        running['said'] = (
            f'{said.get("joint", "")} '
            f'(joint {said.get("jointAt", "?")} of {said.get("joints", "?")})'
            f' - {done} of {whole} files'
            + (f', {mb} MB' if mb else '')
            + (f' at {rate} MB/s' if rate else ''))
    state['running'] = running
    _run_bar(state)


def _run_bar(state: dict):
    """
    Move the bar in place rather than redrawing the page.

    A campaign is seventy gigabytes and this fires once per file. Rebuilding
    the answer column that often would make the upload the fastest thing on
    screen.
    """
    running = state.get('running') or {}
    try:
        ui.run_javascript(
            'var r = document.querySelector(".ndt-run");'
            'if (r) {'
            f'  r.hidden = {"false" if running else "true"};'
            f'  r.firstElementChild.textContent = '
            f'{json.dumps(running.get("said", ""))};'
            f'  r.querySelector("i").style.width = "{running.get("at", 0)}%";'
            '}')
    except Exception:                                         # noqa: BLE001
        pass


def _run_done(state: dict, said):
    """
    One joint's files are all on Merit. Write its record.

    Nothing here starts the next joint: the browser is already sending it.
    This writes the record for the one that finished, alongside.
    """
    if not isinstance(said, dict):
        return
    token = str(said.get('token') or '')
    if not token:
        return

    async def go():
        done = await tofile.write_record(state, token)
        # This row, not the list. Redrawing the filing panel sends fifty
        # three kilobytes of markup, and doing that once a joint put a
        # megabyte down the same socket the uploads are saturating: the
        # heartbeat missed and the browser called the connection lost. A row
        # is a hundred bytes.
        _patch_row(state, getattr(done, 'joint_id', ''), done)

    # Kept, so the end of the run can wait for it. The browser says "all
    # done" the instant its last byte lands, which is seconds before this
    # has written the record: the panel drew itself from an empty filed
    # pile and said "Nothing was sent" over a joint that was, at that
    # moment, being filed.
    task = asyncio.create_task(go())
    writing = state.setdefault('writing', set())
    writing.add(task)
    task.add_done_callback(writing.discard)


def _patch_row(state: dict, joint_id: str, done):
    """
    Say what happened to one joint, without redrawing anything around it.

    The whole panel is rebuilt once, when the run is over. While it is going
    the only thing that has changed is one row, and the connection is busy
    carrying the files.
    """
    if not joint_id or done is None:
        return
    if done.ok:
        said, tone = 'filed, waiting to be confirmed', 'ok'
    else:
        bad = done.failed_at
        said = (bad.said if bad else '') or (bad.what if bad else 'failed')
        tone = 'bad'
    try:
        # The row is found by walking the attribute rather than by building a
        # selector around the id: a joint id comes off somebody else's disk
        # and can hold a quote, and a selector it breaks is a patch that
        # silently does nothing.
        ui.run_javascript(
            f'var id = {json.dumps(joint_id)};'
            f'var said = {json.dumps(said)};'
            'var row = null;'
            'document.querySelectorAll("[data-ndt-frow]").forEach('
            '  function (r) { if (r.dataset.ndtFrow === id) { row = r; } });'
            'if (row) {'
            '  row.classList.add("done");'
            '  var box = row.querySelector("input");'
            '  if (box) { box.checked = false; box.disabled = true; }'
            '  var cell = row.querySelector(".ndt-file-said");'
            '  if (cell) {'
            '    cell.textContent = said;'
            '    cell.title = said;'
            f'    cell.className = "ndt-file-said {tone}";'
            '  }'
            '}')
    except Exception as exc:                                  # noqa: BLE001
        # Not fatal -- the panel is redrawn whole when the run ends -- but
        # not silent either. Swallowed, a patch that never landed looked
        # exactly like a joint that was never filed.
        logger.warning(f'Could not patch the row for {joint_id}: {exc}')


def _run_failed(state: dict, said):
    """
    A file did not get there, so nothing is written for this joint.

    The browser has already moved on to the next one: a hundred joints should
    not go unfiled because one had a file somebody had moved. This records
    what stopped it, against the joint it stopped on.
    """
    if not isinstance(said, dict):
        return
    token = str(said.get('token') or '')
    run = carry.carrier.get(token)
    if run is None:
        return
    out = filing.Outcome(
        joint_id=run.joint_id, inspection_id=run.inspection_id,
        steps=[filing.Step('send the files', False,
                           str(said.get('said') or 'The upload stopped.'))])
    state.setdefault('filed', {})[run.joint_id] = out
    carry.carrier.close(token)
    _patch_row(state, run.joint_id, out)


def _ask_approver(state: dict):
    """
    The second person's sign-in, in the same hand as the rest of the page.

    Their own credentials, typed by them, used once to make one session and
    dropped. Nothing here keeps them: they are read off the fields at the
    moment of asking and handed straight to the call that signs in, and the
    password field is emptied whatever the answer was.
    """
    waiting = tofile.awaiting(state)
    if not waiting:
        return
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            '<div class="ndt-dlg-title">Confirm as someone else</div>'
            f'<p class="ndt-dlg-said">{len(waiting)} inspection'
            f'{"" if len(waiting) == 1 else "s"} are submitted and waiting. '
            'Confirming has to be done by somebody other than the person who '
            'filed the scans, which is what makes the record worth anything.'
            '</p>'
            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Who is confirming</div>'
            '<input class="ndt-dlg-find" type="email" data-ndt-who '
            'autocomplete="off" placeholder="Merit email" '
            'aria-label="Merit email">'
            '<input class="ndt-dlg-find" type="password" data-ndt-secret '
            'autocomplete="new-password" placeholder="Password" '
            'aria-label="Password">'
            '</div>'
            '<p class="ndt-dlg-said ndt-said-quiet">Used once to sign in. Not '
            'stored, not written down, and not kept after this.</p>')
        told = ui.html('')
        state['approve_told'] = told
        state['approve_dialog'] = dialog
        ui.html('<div class="ndt-dlg-acts">'
                '<button type="button" class="ndt-top-btn" data-ndt-noapprove>'
                'Cancel</button>'
                '<button type="button" class="ndt-top-btn go" '
                'data-ndt-doapprove>Confirm them</button></div>')
    dialog.open()


def _do_approve(state: dict, said):
    """
    Sign in as the approver and confirm, then forget the credentials.

    They arrive in this one message and are not put on the page state, not
    logged and not held after the call. The browser clears the field it read
    them from as it sends.
    """
    if not isinstance(said, dict):
        return
    told = state.get('approve_told')

    def say(words: str, bad: bool = True):
        if told is not None:
            told.content = (f'<p class="ndt-dlg-said'
                            f'{" ndt-said-bad" if bad else ""}">'
                            f'{report._esc(words)}</p>')

    say('Signing in and confirming...', bad=False)

    async def go():
        got, wrong = await tofile.confirm(state, str(said.get('who') or ''),
                                          str(said.get('secret') or ''))
        if wrong:
            say(wrong)
            return
        dialog = state.get('approve_dialog')
        if dialog is not None:
            dialog.close()
        _confirmed(state, got, '')

    asyncio.create_task(go())


def _reopen_remove(state: dict, wide: bool):
    """Show the other scope, in place of this one."""
    _shut_approver(state)
    _ask_remove(state, wide=wide)


def _shut_approver(state: dict):
    dialog = state.get('approve_dialog')
    if dialog is not None:
        dialog.close()



# ------------------------------------------------------- correcting a file

def _fix_wiring(state: dict):
    """One handler for every put-it-right button, and one dialog behind it."""
    ui.add_head_html(report.WIRING)
    ui.on('ndt_fix',
          lambda event: _open_fix(state, getattr(event, 'args', None)))
    ui.on('ndt_skip',
          lambda event: _skip(state, getattr(event, 'args', None)))
    ui.on('ndt_sort',
          lambda event: _sorted_by(state, getattr(event, 'args', None)))
    ui.on('ndt_fold',
          lambda event: _folded(state, getattr(event, 'args', None)))
    ui.on('ndt_open',
          lambda event: _opened(state, getattr(event, 'args', None)))
    ui.on('ndt_tab',
          lambda event: _tab_chosen(state, getattr(event, 'args', None)))
    ui.on('ndt_rig',
          lambda event: _rig_added(state, getattr(event, 'args', None)))
    ui.on('ndt_unrig',
          lambda event: _rig_removed(state, getattr(event, 'args', None)))
    ui.on('ndt_forget', lambda _event: _forget(state))
    ui.on('ndt_shape',
          lambda event: _use_shape(state, getattr(event, 'args', None)))
    ui.on('ndt_useall', lambda _event: _use_all(state))
    file_route.wire()
    ui.on('ndt_look_insp', lambda _event: _look_for_inspections(state))
    ui.on('ndt_when',
          lambda event: _when_chosen(state, getattr(event, 'args', None)))
    ui.on('ndt_tick',
          lambda event: _ticked(state, getattr(event, 'args', None)))
    ui.on('ndt_send', lambda _event: _send_ticked(state))
    ui.on('ndt_tickall',
          lambda event: _tick_all(state, bool(getattr(event, 'args', False))))
    ui.on('ndt_run_on',
          lambda event: _run_on(state, getattr(event, 'args', None)))
    ui.on('ndt_run_done',
          lambda event: _run_done(state, getattr(event, 'args', None)))
    ui.on('ndt_run_failed',
          lambda event: _run_failed(state, getattr(event, 'args', None)))
    ui.on('ndt_run_stopped',
          lambda event: _run_stopped(state, getattr(event, 'args', None)))
    ui.on('ndt_run_all',
          lambda event: _run_all(state, getattr(event, 'args', None)))
    ui.on('ndt_stop', lambda _event: _stop_run(state))
    ui.on('ndt_takeoff', lambda _event: _ask_remove(state))
    ui.on('ndt_widen', lambda _event: _reopen_remove(state, True))
    ui.on('ndt_narrow', lambda _event: _reopen_remove(state, False))
    ui.on('ndt_doremove', lambda _event: _do_remove(state))
    ui.on('ndt_approve', lambda _event: _ask_approver(state))
    ui.on('ndt_doapprove',
          lambda event: _do_approve(state, getattr(event, 'args', None)))
    ui.on('ndt_noapprove', lambda _event: _shut_approver(state))
    ui.on('ndt_confirmme', lambda _event: _confirm_as_me(state))
    ui.on('ndt_undoall', lambda _event: _undo_all(state))
    ui.on('ndt_toxl', lambda _event: _to_excel(state))
    ui.on('ndt_fromxl',
          lambda event: _from_excel(state, getattr(event, 'args', None)))
    ui.on('ndt_where',
          lambda event: _look_inside(state, getattr(event, 'args', None)))
    ui.on('ndt_pickinsp',
          lambda event: _pick_inspection(state, getattr(event, 'args', None)))
    ui.on('ndt_dates',
          lambda event: _dates(state, getattr(event, 'args', None)))
    ui.on('ndt_undo',
          lambda event: _undo_one(state, getattr(event, 'args', None)))
    ui.on('ndt_riser',
          lambda event: _choose_riser(state, str(getattr(event, 'args', '')
                                                 or '')))
    ui.on('ndt_pick',
          lambda event: _picked(state, getattr(event, 'args', None)))
    ui.on('ndt_fixdo',
          lambda event: _fix_done(state, getattr(event, 'args', None)))
    ui.on('ndt_weldpick', lambda _event: _ask_weld(state))
    ui.on('ndt_welddo',
          lambda event: _weld_done(state, getattr(event, 'args', None)))
    ui.on('ndt_weldoff',
          lambda event: _weld_off(state, getattr(event, 'args', None)))
    ui.on('ndt_riserdo',
          lambda event: _riser_done(state, getattr(event, 'args', None)))
    ui.on('ndt_disown',
          lambda event: _disown(state, str(getattr(event, 'args', '') or '')))
    ui.on('ndt_look',
          lambda event: _noted(state, 'look',
                               str(getattr(event, 'args', '') or '')))
    ui.on('ndt_only',
          lambda event: _noted(state, 'hide_done',
                               bool(getattr(event, 'args', False))))


def _open_fix(state: dict, at):
    """
    Open the dialog on the file that button belongs to.

    Guarded rather than trusted: the button was drawn against a list that a
    redraw may have replaced, so a stale click has to do nothing instead of
    correcting whichever file now holds that place.
    """
    held = state.get('asides') or []
    try:
        item = held[int(at)]
    except (TypeError, ValueError, IndexError):
        return
    state['fixing'] = item
    _show_fix(state)


def _show_fix(state: dict):
    """
    What this file is, asked as two questions with the answers on show.

    Two selects in a card, which is the one place on the page that still
    looked like a different tool. The questions are the same; they are chips
    now, under the small headings the rest of the page uses, so what has been
    chosen is readable without opening anything.
    """
    item = state.get('fixing')
    if item is None:
        return
    fixes = state['edits']
    joints = _joint_choices(state)
    state['picking'] = {'joint': fixes.joint.get(item.filename, ''),
                        'line': fixes.what.get(item.filename, '')}
    with ui.dialog() as dialog, ui.element('div').classes('ndt-dlg'):
        ui.html(
            f'<div class="ndt-dlg-file">{report._esc(item.shown)}</div>'
            + (f'<p class="ndt-dlg-said">{report._esc(item.folder)}</p>'
               if item.folder else '')
            + f'<p class="ndt-dlg-said">{report._esc(item.why)}</p>'

            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Which joint is it</div>'
            + ('<input class="ndt-dlg-find" type="text" data-ndt-pickfind '
               'placeholder="Find a joint" aria-label="Find a joint">'
               if len(joints) > 8 else '')
            + _picks(joints, state['picking']['joint'], 'joint',
                      rows=True)
            + '</div>'

            '<div class="ndt-dlg-block">'
            '<div class="ndt-sub">Which line is it</div>'
            + _picks(_type_choices(), state['picking']['line'], 'line',
                      word=True)
            + '</div>'

            '<div class="ndt-dlg-acts">'
            + ('<button type="button" class="ndt-top-btn apart" '
               'data-ndt-fixdo="undo">Undo</button>'
               if fixes.touched(item.filename) else '')
            + '<button type="button" class="ndt-top-btn" '
            'data-ndt-fixdo="out">Leave it out</button>'
            '<button type="button" class="ndt-top-btn go" '
            'data-ndt-fixdo="keep">Read it anyway</button></div>')
    state['fix_dialog'] = dialog
    dialog.open()


def _fix_done(state: dict, what):
    """Apply what the dialog was told, and shut it."""
    item = state.get('fixing')
    dialog = state.get('fix_dialog')
    if dialog is not None:
        dialog.close()
    if item is None:
        return
    fixes = state['edits']
    said = str(what or '')
    if said == 'undo':
        fixes.clear(item.filename)
    elif said == 'out':
        fixes.dropped.add(item.filename)
        fixes.kept.discard(item.filename)
    else:
        picked = state.get('picking') or {}
        joint, line = picked.get('joint') or '', picked.get('line') or ''
        if joint:
            fixes.joint[item.filename] = joint
        if line:
            fixes.what[item.filename] = line
        # Nothing said about either, but "read it anyway" said out loud: the
        # file is kept and read as its own name has it, which is the answer
        # when the parser set it aside over a practice word.
        if not joint and not line:
            fixes.kept.add(item.filename)
        fixes.dropped.discard(item.filename)
    _rematch(state)


def _picked(state: dict, said):
    """
    Remember a chip, without drawing anything again.

    The browser has already lit it. Redrawing would rebuild the dialog around
    the click that opened it and lose whatever else had been chosen.
    """
    if not isinstance(said, dict):
        return
    field = str(said.get('field') or '')
    if field:
        state.setdefault('picking', {})[field] = str(said.get('value') or '')


def _joint_choices(state: dict) -> Dict[str, str]:
    """Every joint already known, so a file is moved onto a real one."""
    found = state['gathering']
    return {j.id: j.id for j in (found.joints if found else [])
            if not j.absorbed}


def _type_choices() -> Dict[str, str]:
    out = {w: naming.LINES[w] for w in gather.OWED}
    out[naming.WELD] = 'Girth weld'
    return out

