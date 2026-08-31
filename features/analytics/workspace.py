"""
Variant F: the analytics workspace as an app rather than a page.

The difference from variant D is not decoration. D is a document you scroll:
five views stacked down a page, each as tall as its contents, and the fact
that they filter one another only becomes visible once something is clicked.
F is a fixed frame. The controls sit in a bar that never moves, the counts sit
in a strip along the top, and the two things that grow -- the fleet and the
joint being read -- scroll inside their own columns.

The joint icon is deliberately NOT the drawing's. The drawing shows a circle
with dots around it; this uses the flange already drawn in `joint_icon`,
which is the thing itself seen down the bore, at both sizes. Everything else
follows the drawing.
"""

import html
import pathlib
import re
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence

from nicegui import background_tasks, ui

from dataclasses import replace

from core.logger import logger

from features.analytics import (merit, palette, questions, reconcile,
                                stages, todo, workflow)
from features.analytics.joint_icon import (AUX_LINES, big_flange, flange,
                                          ring)
from features.analytics.record_view import show_record
from features.analytics.riser_facts import (buoyant, date, fetch_assessment,
                                            is_pup, learn_shape)

#: How far the as-at slider reaches either side of today, in days.
BACK, ON = 360, 720

#: Months of timeline. Eighteen is the drawing's, and it is what fits a year's
#: certificate cycle plus the half-year somebody is planning into.
MONTHS = 18

#: Pips drawn in one month of one rig before the rest become "+n". A lane is a
#: shape to read, not a list to count.
LANE_CAP = 6

#: What the as-at jumps offer.
JUMPS = (('−1 yr', -360), ('−1 qtr', -90), ('Today', 0),
         ('+1 qtr', 90), ('+6 mo', 180), ('+1 yr', 360))

#: The four ways of reading one joint's lines, shared with variant D.
SIDES = (('Worst', 'worst'), ('Box', 'box'), ('Pin', 'pin'), ('Life', 'life'))


# ============================================================ what is shown

def _asof(state: dict) -> datetime:
    return datetime.now() + timedelta(days=int(state.get('ws_days') or 0))


#: What the horizon field will accept. A day either side of these is a typo
#: rather than an intention, and a horizon of nought would empty every "soon"
#: segment on the page without saying why.
SOON_MIN, SOON_MAX = 1, 365


def _soon(state: dict) -> int:
    return int(state.get('ws_soon') or questions.SOON.days)


def _read(state: dict, asof: datetime) -> List:
    """
    Every joint on the rigs that were read, before the page's own filters.

    Kept apart from `_shown` so the counts can say what Merit returned as
    against what is left after filtering -- which is the difference between
    "there are none" and "you have hidden them".
    """
    rigs = _rigs_shown(state)
    placed = [one for one in stages.place(rigs, state.get('records') or [],
                                         asof, soon=_soon(state))
              if one.stage != stages.OUT]
    return placed


def _rigs_shown(state: dict):
    """
    The rigs that were read and are still ticked.

    One menu, two jobs: it says what the next Read will fetch, and it says
    what is on screen now. Unticking a rig that has already been read takes
    it off the page straight away rather than waiting for a fetch nobody
    asked for -- a menu that changes nothing until a button is pressed reads
    as a menu that is broken.
    """
    rigs = state.get('rigs') or []
    # No picker at all and no picker with nothing ticked are different
    # things. Read as the same, clearing the menu showed the whole fleet --
    # the opposite of what was asked for.
    if state.get('sites') is None:
        return list(rigs)
    chosen = _chosen(state)
    return [rig for rig in rigs
            if rig.site_id in chosen or rig.name in chosen]


def _type_of(joint) -> str:
    return (getattr(joint, 'inspection_type', '') or 'Annual').title()


def _shown(state: dict, placed: Sequence, asof: datetime) -> List:
    """What survives every filter the page offers."""
    owed = state.get('ws_jobs') or {}
    job = state.get('ws_job')
    wanted = (({rid for ids in owed.values() for rid in ids}
               if job == NOTHING else owed.get(job) or set())
              if job else None)
    only = state.get('ws_only')
    grade = state.get('ws_condition')
    month = state.get('ws_month')
    within = state.get('ws_within')
    out = []
    for one in placed:
        if wanted is not None:
            inside = one.joint.riser_id in wanted
            # "Settled" is the one segment defined by absence, so it keeps
            # what every other segment throws away.
            if inside if job == NOTHING else not inside:
                continue
        # The joints behind one of Merit's own figures, when one was clicked.
        if only is not None and one.joint.riser_id not in only:
            continue
        if state.get('ws_unfit') and getattr(one.joint, 'fit_to_return', True):
            continue
        if grade is not None and one.joint.condition != grade:
            continue
        due = one.joint.next_inspection
        if within is not None:
            if due is None:
                continue
            days = (due - asof).days
            if days < 0 or days > within:
                continue
        if month is not None:
            if due is None:
                continue
            late = due < asof
            if month == -1:
                if not late:
                    continue
            elif late or _month_index(due, asof) != month:
                continue
        out.append(one)
    return out


def _month_index(when: datetime, asof: datetime) -> int:
    return (when.year - asof.year) * 12 + (when.month - asof.month)


def _owed(placed: Sequence) -> int:
    return sum(1 for one in placed if one.stage in stages.OWED)


def _any_filter(state: dict) -> bool:
    return bool(state.get('ws_job') or state.get('ws_condition') is not None
                or state.get('ws_month') is not None
                or state.get('ws_within') is not None
                or state.get('ws_only') is not None
                or state.get('ws_unfit'))


# ================================================================== drawing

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


def _html(markup: str):
    """
    Raw markup that does not bring a wrapper with it.

    NiceGUI wraps whatever `ui.html` is given in a div of its own. Inside a
    flex row or a grid that div becomes the item: the button inside never
    fills it, never aligns to it and never picks up its gap -- which is why
    the inventory cells came out as narrow pills and the switches sat loose in
    their group. `display: contents` takes the wrapper out of the layout
    without taking the element out of the page.
    """
    return ui.html(markup).classes('ws-bare')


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


def _again(state: dict, **patch):
    """Change one thing and redraw. Every control on the page goes through it."""
    state.update(patch)
    redraw = state.get('redraw')
    if callable(redraw):
        redraw()


# -- the bar along the top -------------------------------------------------

def _head(state: dict, placed):
    with ui.element('div').classes('ws-head'):
        with ui.element('div'):
            ui.label('Analytics').classes('ws-eyebrow')
            _html('<h1 class="ws-title">Work owed across the fleet</h1>')
        with ui.element('div').classes('ws-head-right'):
            _rig_picker(state)
            _export_button(state)
            _html('<button class="ws-btn go" type="button">Read</button>').on(
                'click', lambda: _read_now(state))


def _read_now(state: dict):
    """
    Fetch the picked rigs from Merit.

    The page owns the read -- it holds the session, the progress note and the
    busy flag -- so this asks it rather than reimplementing it. Handed over as
    `state['do_read']` because workspace.py cannot import page.py: page.py
    imports this.
    """
    state['ws_rig_menu'] = False
    go = state.get('do_read')
    if callable(go):
        go()
    else:
        _again(state)


def _rig_picker(state: dict):
    """
    Which rigs to read from Merit, and the button that reads them.

    The page keeps the roster and the read routine; this is a second face on
    the same select, not a second copy of it. Anything picked here is picked
    there, so pressing Read fetches exactly what the menu says.
    """
    chosen = _chosen(state)
    roster = _roster(state)
    words = ('None' if not chosen else
             f'All {len(roster)}' if len(chosen) == len(roster) and roster else
             roster.get(next(iter(chosen)), '1 rig') if len(chosen) == 1 else
             f'{len(chosen)} of {len(roster)}')

    with ui.element('div').classes('ws-picker'):
        button = _html(
            f'<button class="ws-rigs" type="button">'
            f'<span class="ws-eyebrow">Rigs</span>'
            f'<span class="ws-rigs-words">{html.escape(words)}</span>'
            f'{_caret()}</button>')
        button.on('click', lambda: _again(
            state, ws_rig_menu=not state.get('ws_rig_menu')))
        if state.get('ws_rig_menu'):
            _rig_menu(state, roster, chosen)


def _caret(open_now: bool = False) -> str:
    """
    The disclosure arrow, drawn rather than typed.

    It was the character U+25BE, whose own name is SMALL DOWN-POINTING
    TRIANGLE: its ink is a fraction of its em by design, and which font ends
    up drawing it depends on what is installed, because Inter does not carry
    it. So the same span came out one size here and a speck there, and no
    amount of font-size fixed it in both places at once -- the CSS was
    already carrying a comment about setting it larger than the words beside
    it to compensate.

    Two lines of SVG have a size this page controls, a stroke weight that
    matches the text rather than a filled wedge that does not, and it is the
    same everywhere on every machine. Rotating it is also how a disclosure
    ought to move.
    """
    return (f'<svg class="ws-caret{" on" if open_now else ""}" '
            f'viewBox="0 0 10 6" aria-hidden="true" focusable="false">'
            f'<path d="M1 1.25 5 4.75 9 1.25"/></svg>')


def _roster(state: dict):
    """Every rig Merit offers, as id -> name."""
    picker = state.get('sites')
    options = getattr(picker, 'options', None) if picker is not None else None
    if isinstance(options, dict):
        return dict(options)
    if isinstance(options, (list, tuple)):
        return {one: str(one) for one in options}
    return {}


def _chosen(state: dict):
    """The ids currently picked, as a set."""
    picker = state.get('sites')
    value = getattr(picker, 'value', None) if picker is not None else None
    if isinstance(value, (list, tuple, set)):
        return set(value)
    return {value} if value else set()


def _pick_rigs(state: dict, ids):
    """
    Write the choice back to the page's own select.

    Through the select rather than around it: `_read` asks that element what
    is picked, so a choice stored anywhere else would be a menu that looked
    right and read the wrong rigs.
    """
    picker = state.get('sites')
    if picker is not None:
        picker.value = sorted(ids)
    _mark_dirty(state)
    _refresh_merit(state)
    _again(state, ws_picked=None)


def _rig_menu(state: dict, roster, chosen):
    """
    The roster, searchable, with what each rig holds where that is known.

    Fifty-two rigs is a scroll, not a menu, so it is filtered as you type.
    The count is the joints already read off that rig; a rig nobody has read
    has no count rather than a nought, which would read as an empty rig.
    """
    counts = {rig.site_id: len(rig.joints) for rig in (state.get('rigs') or [])}
    counts.update({rig.name: len(rig.joints)
                   for rig in (state.get('rigs') or [])})
    matching = list(roster.items())

    with ui.element('div').classes('ws-menu'):
        # Filtered in the browser. Sent to Python it redrew the menu on
        # every keystroke, which rebuilt the input and took the caret with
        # it -- one letter, then click back in, then one more.
        _html('<div class="ws-search-wrap">'
              '<input class="ws-search" type="text" placeholder="Search rigs" '
              'aria-label="Search rigs" autocomplete="off"></div>')
        with ui.element('div').classes('ws-menu-list'):
            for site_id, name in matching:
                _rig_row(state, site_id, name, chosen,
                         counts.get(site_id, counts.get(name)))
            if not roster:
                ui.label('Merit has not sent a rig list yet.').classes(
                    'ws-empty')
            _html('<div class="ws-no-match">No rig matches that.</div>')
        with ui.element('div').classes('ws-menu-foot'):
            ui.label(f'{len(chosen)} of {len(roster)} picked').classes(
                'ws-menu-count')
            with ui.element('span').classes('ws-menu-acts'):
                _html('<button class="ws-link" type="button">Select all'
                      '</button>').on(
                    'click', lambda: _pick_rigs(state, set(roster)))
                _html('<button class="ws-link quiet" type="button">Clear'
                      '</button>').on(
                    'click', lambda: _pick_rigs(state, set()))


def _rig_row(state: dict, site_id, name, chosen, count=None):
    on = site_id in chosen
    row = _html(
        f'<button class="ws-menu-row" type="button" '
        f'data-name="{html.escape(str(name).lower())}">'
        f'<span class="ws-check{" on" if on else ""}">{"✓" if on else ""}'
        f'</span>'
        f'<span class="ws-menu-name">{html.escape(str(name))}</span>'
        f'<span class="ws-menu-n">{"" if count is None else count}</span>'
        f'</button>')

    def toggle():
        now = set(chosen)
        now.discard(site_id) if on else now.add(site_id)
        _pick_rigs(state, now)

    row.on('click', toggle)


def _busy_bar(state: dict):
    """
    A thread of movement while Merit is being waited on.

    Two seconds of nothing happening is the difference between a page that is
    working and a page that is broken, and only one of those is worth waiting
    for. Drawn as a line across the top of the card rather than a spinner in
    the middle: it says the page is busy without taking the fleet away from
    whoever is reading it.
    """
    if not state.get('busy') and not state.get('merit_asking'):
        return
    said = ('Reading Merit' if state.get('busy')
            else 'Asking Merit for its figures')
    with ui.element('div').classes('ws-busy'):
        _html('<div class="ws-busy-line"><i></i></div>')
        ui.label(said).classes('ws-busy-word')


def _troubles(state: dict):
    """
    What went wrong, and a way to try again.

    Not a toast. A read that failed leaves the old numbers on screen, and a
    message that fades after four seconds leaves somebody reading stale
    figures with no sign anything is wrong -- so this stays until the next
    read clears it.
    """
    held = state.get('troubles') or []
    if not held:
        return
    with ui.element('div').classes('ws-trouble'):
        for one in held:
            with ui.element('div').classes('ws-trouble-one'):
                ui.label(one.get('said') or 'Something went wrong').classes(
                    'ws-trouble-said')
                if one.get('detail'):
                    ui.label(one['detail']).classes('ws-trouble-detail')
        with ui.element('div').classes('ws-trouble-acts'):
            if any(one.get('again') for one in held) and state.get('do_read'):
                _html('<button class="ws-btn go tight" type="button">'
                      'Try again</button>').on(
                    'click', lambda: _read_now(state))
            _html('<button class="ws-link quiet" type="button">dismiss'
                  '</button>').on(
                'click', lambda: _again(state, troubles=[]))


def _underserved(state: dict):
    """
    Where Merit counts more than it will hand over.

    Said quietly and once, because it is not a fault and reading again will
    not change it: asked page by page and again as one whole page, the same
    rows come back. The library does this -- 147 counted, 105 served.

    Kept out of the alarm bar on purpose. A warning that fires on every read
    is one nobody reads by the third day, and then the read that really is
    short goes past unnoticed too.
    """
    held = state.get('underserved') or []
    if not held:
        return
    with ui.element('div').classes('ws-underserved'):
        for one in held[:3]:
            ui.label(one)
        if len(held) > 3:
            ui.label(f'and {len(held) - 3} more')


def _shortfalls(state: dict):
    """
    Anything Merit counted and did not hand over.

    Loud on purpose. Every other failure on this page makes a number smaller,
    and a smaller number is good news: fewer certificates owed, less work
    outstanding. So a read that came back held is the one fault that cannot
    be left to a log line -- nobody goes looking for the reason a figure
    improved.
    """
    held = state.get('shortfalls') or []
    if not held:
        return
    with ui.element('div').classes('ws-held'):
        ui.label('Some of this read is missing').classes('ws-held-head')
        for one in held[:4]:
            ui.label(one).classes('ws-held-line')
        if len(held) > 4:
            ui.label(f'and {len(held) - 4} more').classes('ws-held-line')
        ui.label('Every count below is at least this much too low. '
                 'Read again before working from it.').classes('ws-held-note')


def _source(state: dict, placed):
    """Where the numbers came from, and what was asked of Merit."""
    live = len(_rigs_shown(state))
    open_now = bool(state.get('ws_merit'))
    said = merit.narrowed(_asked(state))

    with ui.element('div').classes('ws-source'):
        ui.label(f'{live} rig{"" if live == 1 else "s"} · {len(placed)} '
                 f'joints read from Merit').classes('ws-source-words')
        toggle = _html(
            f'<button class="ws-link ws-link-row" type="button">'
            f'Merit filters {_caret(open_now)}</button>')
        toggle.on('click', lambda: _again(state, ws_merit=not open_now))
        if said:
            ui.label(' · '.join(said)).classes('ws-source-note')
            _html('<button class="ws-link quiet" type="button">'
                  'reset</button>').on('click', lambda: _all_defaults(state))
        if state.get('ws_merit_dirty'):
            ui.label('read again to apply').classes('ws-source-dirty')
        if open_now:
            _merit_filters(state)


def _asked(state: dict):
    """
    The filters this page will send, Merit's own defaults until changed.

    Named apart from `_filters`, which draws the bar that narrows what is on
    screen. Two things called filters, doing opposite jobs -- one changes the
    question, the other changes the answer already in hand -- and giving them
    the same name meant the panel silently called the wrong one.
    """
    held = state.get('merit_filters')
    return held if held is not None else merit.default_filters()


def _set_filter(state: dict, **fields):
    """
    Change the question put to Merit, and say that it has not been put yet.

    These do not filter what is on screen. They change what the next read
    asks for, which is a different thing, and a control that silently did
    nothing until you pressed something else would be worse than no control
    -- so the panel says so and the Read button is marked.
    """
    state['merit_filters'] = replace(_asked(state), **fields)
    _mark_dirty(state)
    _refresh_merit(state)
    _again(state, ws_picked=None)


def _mark_dirty(state: dict):
    """
    Whether the page is showing figures it did not ask for.

    Measured against the filters the last read used, not against Merit's
    defaults. Narrowing and then putting it back said "read again to apply"
    for a change that had been undone -- a prompt to spend twenty seconds on
    fetching exactly what was already on screen.

    Nothing read yet is not dirty either: there are no figures to disagree
    with.
    """
    state['ws_merit_dirty'] = _out_of_date(state)


def _refresh_merit(state: dict):
    """
    Ask Merit again, if the page can and the question has moved.

    Only the six figures are re-fetched. The fleet itself is four requests
    and tens of thousands of rows; the figures are one, so they can follow
    the selection where the fleet cannot.
    """
    ask = state.get('do_refresh_merit')
    if ask is not None and _out_of_date(state):
        ask()


def _out_of_date(state: dict) -> bool:
    """
    Whether Merit's figures answer a different question from the one on
    screen.

    Two ways they can: the filters have moved, or the rigs have. Merit's six
    are asked for a set of sites, so unticking a rig leaves a number that
    counts joints the page is no longer showing -- and a count that is too
    high for the fleet beneath it reads as a fault in the page rather than
    as an answer to a question nobody is asking any more.
    """
    if not state.get('merit'):
        return False               # nothing read: nothing to be out of date
    used = state.get('read_filters')
    if used is not None and _asked(state) != used:
        return True
    sites = state.get('read_sites')
    return sites is not None and sites != _chosen(state)


def _all_defaults(state: dict):
    """
    Back to what Merit asks itself.

    Written out rather than spread from the dataclass: `_set_filter` takes
    the state first, and a lambda that forgot it raised inside the click
    handler, where nothing on the page showed it -- the button simply did
    nothing, which is the one failure mode a control must not have.
    """
    state['merit_filters'] = merit.default_filters()
    _mark_dirty(state)
    _refresh_merit(state)
    _again(state, ws_picked=None)


def _merit_filters(state: dict):
    """
    Every filter Merit's own dashboard sends, and nothing invented.

    Laid out as a form rather than as a list of rows, because that is what it
    is: six fields, each with a name, a control and a line saying what it
    does when it is left alone. Stacked flush left they read as a pile of
    unrelated switches and nothing said which of them were already narrowing
    the question.

    Merit's defaults are the defaults: untouched, this page asks Merit
    exactly what Merit asks itself. They apply to the six figures, which is
    where Merit does the counting -- the four reads that build the page fetch
    the fleet whole and are filtered in the browser, because the strip, the
    rack and the timeline all narrow each other and none of that should cost
    a round trip.
    """
    held = _asked(state)

    with ui.element('div').classes('ws-merit'):
        with ui.element('div').classes('ws-merit-grid'):
            _field(state, 'Condition',
                   'which damage grades to count · empty means every one',
                   lambda: _grade_chips(
                       state, held.conditions,
                       lambda picked: _set_filter(state, conditions=picked)))

            _field(state, 'Riser state',
                   "where in its life · Merit's own set is everything bar "
                   "Scrapped and Not in Program",
                   lambda: _chips(
                       held.states,
                       {code: merit.STATE_WORDS[code]
                        for code in sorted(merit.STATE_WORDS)},
                       lambda picked: _set_filter(state, states=picked)))

            _field(state, 'Inspection type',
                   'which inspections to count · empty means every type',
                   lambda: _chips(
                       held.inspection_types,
                       {1: 'Major', 2: 'Annual', 3: 'Ad Hoc'},
                       lambda picked: _set_filter(state,
                                                  inspection_types=picked)))

            _field(state, 'Records submitted after',
                   'leave empty for no limit',
                   lambda: _filter_date(state, 'Records submitted after',
                                        'submitted_after',
                                        held.submitted_after))

            _field(state, 'Certificates expiring before',
                   'leave empty for no limit',
                   lambda: _filter_date(state, 'Certificates expiring before',
                                        'cert_before', held.cert_before))

            _field(state, 'Current assessments',
                   'the one in force on each riser · Merit sends this off',
                   lambda: _filter_switch(
                       'Current only', held.current_assessments,
                       lambda on: _set_filter(state,
                                              current_assessments=on)))


def _field(state: dict, words: str, means: str, draw):
    """
    One filter: its name and its control.

    What each does when it is left alone -- empty means "every one" on three
    of these and "none counted" on another, which is Merit's behaviour and
    not obvious -- is on the field rather than under it. Six captions under
    six controls was three lines of grey prose apiece and turned a form into
    a page of reading.
    """
    with ui.element('div').classes('ws-field'):
        name = ui.label(words).classes('ws-field-k')
        # Hung on the name, not on the whole field. Quasar anchors a tooltip
        # to the middle of its target's bottom edge, and the field is 265px
        # wide and 93 tall -- so the tip appeared a long way from whatever
        # the reader was pointing at, and off to one side of it. The name is
        # a few characters wide and is what somebody points at when they
        # want to know what a control is.
        with name:
            ui.tooltip(means).props(
                'anchor="bottom left" self="top left" :offset="[0, 18]"')
        with ui.element('div').classes('ws-field-in'):
            draw()


#: The grades that get a solid marker, as the record windows have it.
#: `ui/theme.py` allows a status colour "only where a state genuinely needs
#: distinguishing", and that is significant and severe. Filling one and two
#: white-on-green says "look at me" about a joint with nothing wrong.
LOUD = (4, 5)


def _grade_face(grade: int, on: bool) -> str:
    """
    How a condition numeral is drawn, wherever this page draws one.

    Four and five carry their colour as a fill and the rest as a rule under
    the numeral -- the same rule the record windows follow, so a grade looks
    the same in the panel, in the rail and inside a record.

    Picked is different again: the accent, which no measurement uses. A
    selected 5 has to read as chosen rather than as more severe.
    """
    if on:
        return ''
    tint = palette.condition(grade)
    if grade in LOUD:
        return f'background:{tint};border-color:{tint};color:#fff'
    return f'border-bottom-color:{tint};color:{tint}'


def _grade_chips(state: dict, picked, change):
    """
    Condition as its numeral, in its own colour, as everywhere else.

    It was six chips reading "Access not permitted", "No damage", "Slight"
    -- a paragraph where the rest of the page draws a numeral. Naming one
    thing two ways is how a reader ends up checking whether they mean the
    same.
    """
    chosen = set(picked or ())
    with ui.element('div').classes('ws-chips'):
        for grade in sorted(merit.CONDITION_WORDS):
            on = grade in chosen
            chip = _html(
                f'<button class="ws-grade{" on" if on else ""}" '
                f'type="button" style="{_grade_face(grade, on)}">'
                f'{grade}</button>')
            chip.tooltip(merit.CONDITION_WORDS[grade])
            chip.on('click', lambda _e=None, g=grade: change(
                tuple(sorted(chosen ^ {g}))))


def _chips(picked, options: dict, change):
    """One filter as words, where the words are the whole meaning."""
    chosen = set(picked or ())
    with ui.element('div').classes('ws-chips'):
        for code, name in options.items():
            on = code in chosen
            chip = _html(f'<button class="ws-pill{" on" if on else ""}" '
                         f'type="button">{html.escape(str(name))}</button>')
            chip.on('click', lambda _e=None, c=code: change(
                tuple(sorted(chosen ^ {c}))))


def _filter_date(state: dict, words: str, field: str, held):
    _html(f'<input class="ws-date" type="date" data-field="{field}" '
          f'value="{held:%Y-%m-%d}" aria-label="{html.escape(words)}">'
          if held else
          f'<input class="ws-date" type="date" data-field="{field}" '
          f'aria-label="{html.escape(words)}">')


def _merit_date(state: dict, said):
    """A date box reporting in, empty meaning no limit."""
    if not isinstance(said, (list, tuple)) or len(said) != 2:
        return
    field, text = str(said[0]), str(said[1] or '')
    if field not in ('submitted_after', 'cert_before'):
        return
    try:
        when = datetime.strptime(text, '%Y-%m-%d') if text else None
    except ValueError:
        return
    _set_filter(state, **{field: when})


def _filter_switch(words: str, on: bool, change):
    button = _html(f'<button class="ws-toggle{" on" if on else ""}" '
                   f'type="button">{html.escape(words)}</button>')
    button.on('click', lambda: change(not on))


# -- the strip of counts ---------------------------------------------------

#: The strip counts jobs, not joints. A joint owing a certificate and an
#: assessment owes two things and appears under both -- so the counts along
#: the strip add up to more than the fleet, on purpose. The fleet line beside
#: them says how many joints that is.
LATE, SOON = 'late', 'soon'

#: Everything with a deadline is asked twice: once past it, once inside the
#: horizon. Past the date is what Merit counts and what anybody comparing this
#: page to Merit will check; inside the horizon is what a schedule is written
#: from. One number would be neither, and which of the two it was would have
#: to be explained every time.
#:
#: An expired certificate is not a worse version of an expiring one. The joint
#: cannot be run. Grouping the two under "issue a certificate" was true about
#: the work and wrong about the consequence, and the consequence is the thing
#: somebody reading a list of forty is sorting on.
JOB_WORDS = {
    LATE: {todo.MAJOR: 'Major inspection due',
           todo.ANNUAL: 'Annual inspection due',
           todo.INSPECT: 'Inspection due',
           todo.RENEW: 'Certificate expired'},
    SOON: {todo.MAJOR: 'Major inspection soon',
           todo.ANNUAL: 'Annual inspection soon',
           todo.INSPECT: 'Inspection soon',
           todo.RENEW: 'Certificate expiring'},
}

#: The kinds that carry a date to be either side of.
#:
#: The other two are not split because neither can have a "soon" half. An
#: assessment is only ever raised once the last one is already over a year
#: old, so every one of them is late by construction; an unfinished record is
#: somebody's open draft, which has no expiry to be inside of. Splitting
#: either would draw a segment that is always nought.
SPLIT = tuple(todo.INSPECTIONS) + (todo.RENEW,)

#: Where nothing at all is owed. Not a job, and not counted as one: it sits at
#: the end of the strip and quieter.
NOTHING = 'settled'


def _job_key(item) -> str:
    """
    Which segment one owed job belongs in.

    `todo` says which half, rather than this reading it off the day count.
    The two disagree on the joints that matter most: a joint that cannot go
    back to service is owed an inspection today whatever its nominal next
    date says, and three of those -- condition 5, next inspection months out
    -- were being counted as "soon".
    """
    if item.kind in SPLIT:
        return f'{item.kind}|{LATE if item.overdue else SOON}'
    return item.kind


def _job_words(key: str) -> str:
    if '|' in key:
        kind, when = key.split('|', 1)
        return JOB_WORDS.get(when, {}).get(kind, kind)
    return key


def _job_colour(key: str) -> str:
    return todo.KIND_COLOURS.get(key.split('|')[0], palette.FAINT)


def _job_order():
    """The order the jobs are worked, each dated kind past its date first."""
    out = []
    for kind in (todo.RENEW, todo.MAJOR, todo.ANNUAL, todo.INSPECT):
        out += [f'{kind}|{LATE}', f'{kind}|{SOON}']
    return out + [todo.ASSESS, todo.FINISH]


def _jobs_owed(state: dict, asof: datetime):
    """
    Every job owed, and which joints owe it.

    Read from `todo`, which is where this page decides what is owed, so the
    strip, the rail's list and the fleet cannot disagree about what a job is.
    """
    items = todo.gather(_rigs_shown(state), state.get('records') or [],
                        asof, soon=_soon(state))
    state['ws_items'] = items
    owed = {}
    for item in items:
        owed.setdefault(_job_key(item), set()).add(item.riser_id)
    return owed


def _strip(state: dict, placed, shown):
    """
    One segment per job owed, and how many joints owe that job.

    A segment with nothing in it is not an action, so it is not drawn.
    Clicking one keeps the joints owing it -- so the number on a segment and
    the number of rows it opens are the same number by construction. They
    were two different questions before, which is how a count of one opened
    a list of three.
    """
    owed = state.get('ws_jobs') or {}
    here = {one.joint.riser_id for one in shown}
    everyone = {one.joint.riser_id for one in placed}
    picked = state.get('ws_job')

    owing = {rid for ids in owed.values() for rid in ids}
    settled = len((everyone - owing) & here)

    drawn = [(key, len(owed[key] & here)) for key in _job_order()
             if owed.get(key)]
    if not drawn and not settled:
        return

    # Auto-fit rather than one column per segment. Splitting the dated kinds
    # in two took the strip from six segments to as many as ten, and a fixed
    # division of a fixed width turns "Annual inspection soon" into an
    # ellipsis. A second row is cheaper than a label nobody can read.
    with ui.element('div').classes('ws-strip'):
        for key, count in drawn:
            _segment(state, key, count, picked == key)
        _segment(state, NOTHING, settled, picked == NOTHING, quiet=True)


def _segment(state: dict, key: str, count: int, on: bool, quiet: bool = False):
    # Nought is not a way in. There is nothing behind it, and a segment that
    # looks live and opens an empty list is worse than one that does not look
    # live -- the same rule the Merit figures beside it already follow.
    live = count > 0
    tint = _job_colour(key)
    words = 'Settled, nothing owed' if quiet else _job_words(key)
    classes = ('ws-stage' + (' on' if on else '') + (' quiet' if quiet else '')
               + ('' if live else ' flat'))
    seg = ui.element('div').classes(classes).style(
        f'border-top-color: {tint if not quiet else "var(--line)"};')
    seg.tooltip(f'{words}' + (
        ' · nothing here' if not live else
        ' · showing only these' if on else
        ' · click to keep only these joints'))
    with seg:
        ui.label(str(count)).classes('ws-stage-count')
        with ui.element('span').classes('ws-stage-name'):
            if not quiet:
                _html(f'<span class="ws-dot" style="border-color:{tint}">'
                      f'</span>')
            ui.label(words).classes('ws-stage-label')

    if live:
        seg.on('click', lambda: _again(state, ws_job=None if on else key,
                                       ws_only=None, ws_only_words=None,
                                       ws_picked=None))


# -- the filter bar --------------------------------------------------------

def _filters(state: dict, shown):
    counts = {}
    for one in shown:
        grade = one.joint.condition
        if grade is not None:
            counts[grade] = counts.get(grade, 0) + 1

    with ui.element('div').classes('ws-filters'):
        with ui.element('div').classes('ws-filter-left'):
            ui.label('Condition').classes('ws-eyebrow')
            for grade in range(1, 6):
                _condition_chip(state, grade, counts.get(grade, 0))
            _horizon(state)
        with ui.element('div').classes('ws-filter-right'):
            _unfit_toggle(state)
            if _any_filter(state):
                _html('<button class="ws-reset" type="button">reset'
                        '</button>').on('click', lambda: _reset(state))
            _tabs(state, 'ws_sort', (('By joint no.', 'joint'),
                                     ('By urgency', 'urgency')))
            if state.get('ws_view') == 'table':
                _group_toggle(state)
            _tabs(state, 'ws_view', (('Rack', 'rack'), ('Table', 'table')))


def _horizon(state: dict):
    """
    How far ahead "soon" reaches, as a number somebody can type.

    Sixty days was a constant in `questions`, applied to certificates and
    inspections alike and never stated on screen. How far out is worth
    planning is a question about how this fleet is run -- how long a joint
    waits for a slot, how far ahead the schedule is written -- so it is asked
    rather than assumed, and asked as a field rather than as three buttons
    because the answer is a number and not a menu.

    It sits beside Condition because both say what the page is counting, as
    against the row below, which says which of it to show.

    Committed on blur or Enter, never on the keystroke. A redraw rebuilds
    this input, and redrawing on each digit would take the caret with it --
    the same fault the rig search and the as-at slider each had to solve.
    """
    with ui.element('div').classes('ws-soon'):
        ui.label('Soon is within').classes('ws-soon-k')
        _html(f'<input class="ws-soon-in" type="number" '
              f'min="{SOON_MIN}" max="{SOON_MAX}" step="1" '
              f'value="{_soon(state)}" aria-label="Soon is within, in days" '
              f'title="how many days ahead counts as due soon rather than '
              f'still valid · {questions.SOON.days} by default">')
        ui.label('days').classes('ws-soon-k')


def _set_soon(state: dict, raw):
    """Whatever the field last reported, clamped, and only if it moved."""
    try:
        days = int(float(raw))
    except (TypeError, ValueError):
        return
    days = max(SOON_MIN, min(SOON_MAX, days))
    if days == _soon(state):
        return
    _again(state, ws_soon=days, ws_job=None, ws_picked=None)


def _condition_chip(state: dict, grade: int, count: int):
    on = state.get('ws_condition') == grade
    chip = _html(
        f'<button class="ws-grade{" on" if on else ""}" type="button" '
        f'style="{_grade_face(grade, on)}">'
        f'{grade}<span class="ws-grade-n">{count}</span></button>')
    chip.tooltip(questions.condition_words(grade) or '')
    chip.on('click', lambda: _again(
        state, ws_condition=None if on else grade, ws_picked=None))


def _export_button(state: dict):
    """
    Everything on screen, filters and all, as a workbook.

    Beside Read rather than down in the filter bar: both are things done to
    the whole fleet at once, and the filter row is for narrowing what is
    already there.
    """
    send = state.get('do_export')
    if send is None or not state.get('rigs'):
        return
    button = _html('<button class="ws-btn quiet" type="button">Export'
                   '</button>')
    button.tooltip('Everything on screen, filters and all, as a workbook')
    button.on('click', send)


def _unfit_toggle(state: dict):
    on = bool(state.get('ws_unfit'))
    button = _html(f'<button class="ws-toggle{" on" if on else ""}" '
                     f'type="button">Not fit to return</button>')
    button.on('click', lambda: _again(state, ws_unfit=not on, ws_picked=None))


def _group_toggle(state: dict):
    on = bool(state.get('ws_group'))
    button = _html(f'<button class="ws-toggle{" on" if on else ""}" '
                     f'type="button">Split by rig</button>')
    button.on('click', lambda: _again(state, ws_group=not on))


def _tabs(state: dict, key: str, options):
    with ui.element('div').classes('ws-tabs'):
        for label, value in options:
            on = state.get(key) == value
            tab = _html(f'<button class="ws-tab{" on" if on else ""}" '
                          f'type="button">{html.escape(label)}</button>')
            tab.on('click', lambda _e=None, v=value: _again(state, **{key: v}))


def _reset(state: dict):
    # The Merit filters are not reset. They are the question put to Merit,
    # not a narrowing of what came back, and resetting them here would leave
    # the page showing figures it did not ask for.
    _again(state, ws_job=None, ws_condition=None, ws_month=None,
           ws_within=None, ws_unfit=False, ws_picked=None, ws_cell=None,
           ws_only=None, ws_only_words=None)


# -- what is folded away by default ---------------------------------------

def _disclosures(state: dict, placed):
    """
    Three panels nobody needs open to do the job, and a way back to each.

    The inventory matrix, Merit's own figures and the key to the drawing are
    all reference: read once, remembered, in the way afterwards. Closed by
    default, and each says what it is on its own button.
    """
    with ui.element('div').classes('ws-discs'):
        with ui.element('div').classes('ws-disc-row'):
            _disc(state, 'ws_inventory', 'Inventory by condition')
            _numbers_disc(state)
            if SHOW_PAPERWORK and state.get('draw_paperwork'):
                _disc(state, 'ws_papers', 'Paperwork')
            _disc(state, 'ws_key', 'What the joints show')
            if SHOW_TIMING and state.get('timing') is not None:
                _disc(state, 'ws_timing', 'Where the time went')
            _cell_chip(state)
        if state.get('ws_numbers'):
            _numbers(state)
        if state.get('ws_inventory'):
            _matrix(state, placed)
        if (SHOW_PAPERWORK and state.get('ws_papers')
                and state.get('draw_paperwork')):
            _paperwork_panel(state)
        if state.get('ws_key'):
            _key(state)
        if SHOW_TIMING and state.get('ws_timing'):
            _timing(state)


def _timing(state: dict):
    """
    Where the last read spent itself, measured rather than reasoned about.

    Two numbers are worth more than the rest of the table: how much of the
    read was spent waiting on Merit and how much was spent working here. The
    read has been made faster twice on argument alone -- batching, then
    paging -- and neither change knew which of those two it was shortening.
    """
    ledger = state.get('timing')
    if ledger is None:
        return
    with ui.element('div').classes('ws-timing'):
        verdict = ledger.verdict()
        if verdict:
            ui.label(verdict).classes('ws-timing-verdict')
        _html(f'<pre class="ws-timing-body">'
              f'{html.escape(ledger.report())}</pre>')
        with ui.element('div').classes('ws-timing-foot'):
            ui.label('Timed on the last read. Press Read again to remeasure.'
                     ).classes('ws-timing-note')
            save = _html('<button class="ws-link" type="button">'
                         'save to a file</button>')
            save.tooltip('writes the whole breakdown where it can be sent on')
            save.on('click', lambda: _save_timing(state))


def _save_timing(state: dict):
    """The breakdown on disk, because a screenshot of a table is not data."""
    ledger = state.get('timing')
    if ledger is None:
        return
    where = pathlib.Path('read-timing.txt')
    try:
        where.write_text(
            f'{datetime.now():%Y-%m-%d %H:%M:%S}\n\n'
            + ledger.verdict() + '\n\n' + ledger.report() + '\n',
            encoding='utf-8')
        ui.notify(f'Written to {where.resolve()}', type='positive')
    except OSError as exc:
        ui.notify(f'Could not write it: {exc}', type='negative')


def _paperwork_panel(state: dict):
    """
    Which joints are missing a certificate, a databook or a disposition.

    Drawn by the page rather than here: it is the one part of the old
    analytics page this one does not replace, and it reads the document
    library through `gaps.py`. Kept reachable rather than deleted with the
    rest of that page -- a working report is not something to lose because
    the frame around it changed.

    It carries its own furniture and will not match the card until somebody
    redraws it. That is a job, not a reason to drop it.
    """
    draw = state.get('draw_paperwork')
    if draw is None:
        return
    with ui.element('div').classes('ws-guest'):
        try:
            draw()
        except Exception as exc:                     # noqa: BLE001
            logger.error(f'Could not draw the paperwork report: {exc}')
            ui.label('The paperwork report could not be drawn. '
                     'The rest of the page is unaffected.').classes(
                'ws-trouble-said')


def _numbers_disc(state: dict):
    """
    Merit's numbers, and the rows behind them fetched while they are read.

    The figures come off the status dashboard, which sends counts and no
    rows -- that is what turned six requests into one. So the first click on
    a figure has to search for its joints, and one of those searches is the
    one Merit takes four seconds over. It only ever happened once per figure,
    which is exactly what "slow the first time and instant after" is.

    Opening this panel is the moment somebody has said they are interested,
    and it is several seconds before they can have read six numbers and
    picked one. The rows are fetched during those seconds instead of after
    them. Nothing is fetched on a read nobody opens this on.
    """
    on = bool(state.get('ws_numbers'))
    label = "Merit's numbers" + (' · asking…' if state.get('merit_asking')
                                 else '')
    button = _html(f'<button class="ws-disc{" on" if on else ""}" '
                   f'type="button">{html.escape(label)} '
                   f'{_caret(on)}</button>')

    def toggle():
        warm = state.get('do_warm_merit')
        if not on and warm is not None:
            warm()
        _again(state, ws_numbers=not on)

    button.on('click', toggle)


def _disc(state: dict, key: str, label: str):
    on = bool(state.get(key))
    button = _html(f'<button class="ws-disc{" on" if on else ""}" '
                     f'type="button">{html.escape(label)} '
                     f'{_caret(on)}'
                     f'</button>')
    button.on('click', lambda: _again(state, **{key: not on}))


def _cell_chip(state: dict):
    cell = state.get('ws_cell')
    if not cell:
        return
    kept, grade = cell
    with ui.element('span').classes('ws-cell-chip'):
        ui.label(f'{kept} · {questions.condition_words(grade) or grade}')
        _html('<button class="ws-x" type="button" '
                'aria-label="Clear">×</button>').on(
            'click', lambda: _again(state, ws_cell=None, ws_picked=None))


def _matrix(state: dict, placed):
    """
    Every joint by state and condition, as a block of counts.

    Colour says how bad and weight says how many, because one joint at
    condition 5 must not disappear beside ninety at condition 2.
    """
    counts, states_seen = {}, []
    for one in placed:
        kept = _state_word(one.joint)
        if kept not in states_seen:
            states_seen.append(kept)
        grade = one.joint.condition
        if grade is not None:
            counts[(kept, grade)] = counts.get((kept, grade), 0) + 1
    grades = [g for g in range(1, 6) if any(k[1] == g for k in counts)]
    if not grades or not states_seen:
        return
    most = max([1] + list(counts.values()))

    with ui.element('div').classes('ws-panel'):
        with ui.element('div').classes('ws-panel-head'):
            ui.label('Every joint read from Merit, by state and condition'
                     ).classes('ws-panel-words')
            ui.label('click the cell again to clear' if state.get('ws_cell')
                     else 'click a cell to keep only those joints').classes(
                'ws-panel-hint')
        with ui.element('div').classes('ws-matrix').style(
                f'grid-template-columns: 126px '
                f'repeat({len(grades)}, minmax(0, 1fr));'):
            ui.element('span')
            for grade in grades:
                ui.label(questions.condition_words(grade) or str(grade)
                         ).classes('ws-matrix-col')
            for kept in states_seen:
                ui.label(kept).classes('ws-matrix-row')
                for grade in grades:
                    _matrix_cell(state, kept, grade,
                                 counts.get((kept, grade), 0), most)


def _state_word(joint) -> str:
    """
    Active or preserved, which is what Merit's matrix splits on.

    Read off the joint's own lifecycle state rather than invented, and
    anything Merit has not said falls to Active -- a joint in the fleet is in
    service unless it has been taken out of it.
    """
    name = str(getattr(joint, 'state_name', '') or '').strip()
    return name.title() if name else 'Active'


def _matrix_cell(state: dict, kept: str, grade: int, count: int, most: int):
    on = state.get('ws_cell') == [kept, grade]
    share = 0.16 + 0.74 * (count / most) if count else 0.0
    tint = palette.condition(grade) + f'{round(share * 255):02x}'
    cell = _html(
        f'<button class="ws-cell{" on" if on else ""}'
        f'{" empty" if not count else ""}" type="button" '
        f'style="background:{tint};'
        f'color:{"var(--ink)" if share > 0.45 else "var(--muted)"}">'
        f'{count if count else "·"}</button>')
    if count:
        cell.tooltip(f'{count} joints · {kept} · '
                     f'{questions.condition_words(grade) or grade}')
        cell.on('click', lambda: _again(
            state, ws_cell=None if on else [kept, grade], ws_picked=None))


def _numbers(state: dict):
    """
    Merit's own six figures, each a way into the joints behind it.

    These are asked for, not worked out. The first version of this panel
    counted the joints on screen and called them Merit's numbers, which is
    the one thing this page must not do: the customer quotes Merit's tiles at
    you, and a figure derived here would disagree with them the moment Merit
    changed a rule.
    """
    tallies = state.get('merit') or {}
    if not tallies:
        # Still on its way, rather than never asked for. The figures are
        # fetched behind the fleet now -- they were 84 per cent of the read
        # and they fill this panel, which is shut until somebody opens it --
        # so "press Read" would be wrong advice for the few seconds it takes.
        with ui.element('div').classes('ws-numbers-none'):
            ui.label('Still asking Merit for its figures…'
                     if state.get('merit_asking')
                     else 'Merit has not been asked yet. Press Read.')
        return

    if _out_of_date(state):
        # Said above the figures rather than beside them, because it is true
        # of all six: they were asked for a different question and none of
        # them answers this one.
        rigs = len(_chosen(state))
        was = len(state.get('read_sites') or ())
        coming = state.get('do_refresh_merit') is not None
        with ui.element('div').classes('ws-numbers-stale'):
            ui.label('These are the figures for the last read'
                     + (f' · {was} rig{"" if was == 1 else "s"}, not the '
                        f'{rigs} shown now' if was != rigs else '')
                     + ('. Asking Merit again…' if coming
                        else '. Read again for the fleet on screen.'))

    with ui.element('div').classes('ws-numbers'):
        for group, keys in (
                ('Assessments', ('assessments_new_draft', 'assessments_pending',
                                 'assessments_due')),
                ('Inspections', ('inspections_draft', 'inspections_pending',
                                 'inspections_due'))):
            with ui.element('div'):
                with ui.element('div').classes('ws-numbers-head'):
                    ui.label(group).classes('ws-eyebrow')
                for key in keys:
                    _merit_row(state, key, tallies.get(key))


#: What each of Merit's figures counts. Four of the six count records -- a
#: joint with two draft assessments is two -- and two count joints. Said on
#: every row because the strip beside it counts jobs and the fleet counts
#: joints, and three units unlabelled on one screen is how a number gets
#: called wrong when it is merely different.
UNIT = {'assessments': 'records', 'inspections': 'records',
        'risers': 'joints'}


def _merit_row(state, key, tally):
    """
    One of Merit's figures, and a way into the joints behind it.

    There used to be a second number beside each, captioned "here": how many
    joints this page places at the matching stage. It is gone. Against the
    four figures Merit counts in records it was comparing records with joints
    and neither number answered the other; against the two it counts in
    joints it was a real disagreement, but a bare "31 · 145" is not one
    anybody can act on -- there was no way to see which joints differed, and
    clicking the row opens Merit's list either way, not this page's. This
    page's own reading of the same fleet is on the strip at the top, in
    words, at full size. Two readings of one fleet is worth having; two
    unlabelled numbers touching each other is not.

    What stays on a record row is how many joints its records sit on, which
    is not a second opinion -- it is Merit's own figure in the unit the rest
    of the page counts in, and it is what clicking the row opens.

    A figure of nought is not a way in: there is nothing behind it, and a
    button that looks live and does nothing is worse than one that does not
    look live.
    """
    ask = merit.BY_KEY.get(key)
    words = ask.words if ask else key
    known = tally is not None and tally.known
    said = str(tally.total) if known else '-'
    unit = UNIT.get(ask.source if ask else '', 'joints')
    ids = _merit_joints(tally)
    # A figure off Merit's status dashboard arrives as a count with no rows
    # behind it -- that is what makes it one request instead of six. It is
    # still a way in: opening it searches for that one figure's rows.
    fetch = state.get('do_merit_rows')
    waiting = state.get('merit_opening') == key
    live = bool(ids) or bool(getattr(tally, 'openable', False) and fetch)

    if waiting:
        beside = 'opening…'
    elif ids and unit != 'joints':
        beside = f'on {len(ids)} joint{"s" if len(ids) != 1 else ""}'
    else:
        beside = ''

    row = _html(
        f'<button class="ws-number{"" if live else " flat"}" type="button">'
        f'<span class="ws-number-k">{html.escape(words)}'
        f'<span class="ws-number-u">{html.escape(unit)}</span></span>'
        f'<span class="ws-number-v">{html.escape(said)}'
        f'<span class="ws-number-mine">{html.escape(beside)}</span>'
        f'<span class="ws-number-go">{"›" if live else ""}</span>'
        f'</span></button>')
    row.tooltip(
        (ask.means if ask else '')
        + f' · Merit counts {said} {unit}'
        + (f', on {len(ids)} joints' if ids and unit != 'joints' else '')
        + ('' if live else ' · nothing to open'
           if known else ' · Merit did not answer')
        + (' · click to fetch the joints behind it'
           if live and not ids else ''))

    on = bool(ids) and state.get('ws_only') == ids
    if not live or waiting:
        return

    def open_it():
        if not ids:
            if fetch is not None:
                fetch(key)
            return
        _again(state, ws_job=None, ws_condition=None, ws_month=None,
               ws_within=None, ws_cell=None, ws_unfit=False,
               ws_only=None if on else ids,
               ws_only_words=None if on else words,
               ws_view='table', ws_picked=None)

    row.on('click', open_it)


def _merit_joints(tally):
    """
    The risers behind one of Merit's figures.

    Merit returns the rows as well as the total, so a figure can be opened
    into the joints it counted rather than into this page's guess at which
    they were.
    """
    rows = getattr(tally, 'rows', None) or []
    return {reconcile.riser_id(row) for row in rows
            if reconcile.riser_id(row)}


#: A joint that does not exist, so the key can draw the same flange the
#: rack draws. `flange` reads a placed joint, and passing None raised on the
#: first attribute -- so the panel that explains the drawing was the one panel
#: that would not open.
_SAMPLE = SimpleNamespace(
    stage=stages.INSPECTION_DUE,
    label='000',
    joint=SimpleNamespace(condition=3, fit_to_return=True, riser_id='',
                          joint_number='000'))


def _key(state: dict):
    """
    The drawing explained once, using the drawing itself.

    Drawn grey rather than in a stage colour: this is the shape being
    explained, not a joint, and painting it as though it were one invites the
    reader to look up what stage the example is at.
    """
    with ui.element('div').classes('ws-key'):
        with ui.element('div').classes('ws-key-col ws-key-shape'):
            ui.label('The joint').classes('ws-eyebrow')
            _key_glyph()
        with ui.element('div').classes('ws-key-col'):
            ui.label('What it shows').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-lines'):
                # Two columns, so the terms line up and no punctuation has to
                # stand in for the gap between a thing and what it means.
                for term, means in (
                        ('Ring colour', 'what stage the joint is on'),
                        ('Middle number',
                         "the joint's overall condition"),
                        ('Blue collar',
                         'has buoyancy; bare means a pup joint'),
                        ('Dashed red ring',
                         'not fit to return to service')):
                    with ui.element('div').classes('ws-key-pair'):
                        ui.label(term).classes('ws-key-term')
                        ui.label(means).classes('ws-key-means-of')
        with ui.element('div').classes('ws-key-col'):
            ui.label('Condition').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-list'):
                for grade in range(1, 6):
                    with ui.element('span').classes('ws-key-item'):
                        _grade_badge(grade)
                        ui.label(questions.condition_words(grade) or '')
        with ui.element('div').classes('ws-key-col'):
            ui.label('Stage').classes('ws-eyebrow')
            with ui.element('div').classes('ws-key-list'):
                for stage in stages.ORDER:
                    if stage == stages.OUT:
                        continue
                    with ui.element('span').classes('ws-key-stage'):
                        _html(f'<span class="ws-dot" style="border-color:'
                              f'{stages.COLOURS[stage]}"></span>')
                        with ui.element('span').classes('ws-key-stage-words'):
                            ui.label(stages.WORDS[stage])
                            ui.label(stages.MEANS.get(stage, '')).classes(
                                'ws-key-means')


#: The key's drawing. Wider than the flange because the names sit outside
#: it, which is where there is room: drawn at the flange's own width they ran
#: off both edges and the first and last letters were cut off.
KEY_WIDE, KEY_TALL = 250.0, 170.0
KEY_CX, KEY_CY, KEY_SIZE, KEY_TUBE = 125.0, 80.0, 132.0, 33.0

#: How far a name sits from the middle, as a multiple of the tube. The
#: flange's own edge is at twice it, so this is a name just clear of the
#: drawing rather than floating away from it.
KEY_AWAY = 2.2

#: Roughly how wide a character of the label type is, and how far its
#: capitals rise above the baseline. Used to check a name fits rather than
#: to draw it -- the browser does the drawing, but nothing there can fail a
#: test, and every label on this drawing has been off the edge at least once.
KEY_CHAR, KEY_CAP = 6.6, 11.5


def key_marks():
    """
    Where each line's name goes: its text, its point, and which way it grows.

    Separated from the drawing so the geometry can be checked without a
    browser. Every label here has been clipped at some point -- the letters
    at the sides, then "Mud Boost" off the top when a baseline was nudged
    the wrong way -- and each time it took a screenshot to notice.
    """
    import math

    found = []
    for _label, part, _bore, angle in AUX_LINES:
        at = math.radians(angle)
        away = KEY_TUBE * KEY_AWAY
        x = KEY_CX + away * math.cos(at)
        y = KEY_CY - away * math.sin(at)
        across, up = math.cos(at), math.sin(at)

        # Anchored away from the flange, so a name grows outwards into the
        # space rather than back across the drawing it is labelling.
        if across > 0.3:
            anchor, x = 'start', x + 3
        elif across < -0.3:
            anchor, x = 'end', x - 3
        else:
            anchor = 'middle'

        # A baseline is the bottom of the letters, so a name above the flange
        # has to come down by its own cap height or it is drawn off the top.
        y += KEY_CAP if up > 0.8 else (11 if up < -0.5 else 4)
        found.append((_line_name(part), x, y, anchor))
    return found


def _line_name(part: str) -> str:
    """
    What an auxiliary line is called, without saying "Line" five times.

    On a drawing where every label points at a line, the word is the one part
    of each name carrying no information.
    """
    return part.replace(' Line', '')


def _key_glyph():
    """
    The joint at a size where its lines can be named on the drawing itself.

    The names were single letters -- K, C, B, H1, H2 -- with a list beside
    the picture saying what each stood for. That is a legend for a legend:
    the whole point of this panel is to explain the drawing once, and it
    explained it in a code that then had to be explained.

    The box is wider than the flange because the names sit outside it, which
    is where there is room for them. Drawn at the flange's own width they ran
    off both edges and the first and last letters were cut off.

    The same geometry the rack draws, from `ring`, so the key cannot drift
    from the thing it explains.
    """
    grey = palette.FAINT
    body = ring(KEY_SIZE, KEY_CX, KEY_CY, KEY_TUBE,
                 lambda part: grey, True, grey)
    marks = ''.join(
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-size="11.5" font-weight="600" fill="{palette.MUTED}">'
        f'{html.escape(name)}</text>'
        for name, x, y, anchor in key_marks())

    _html(f'<svg class="ws-key-glyph" viewBox="0 0 {KEY_WIDE:.0f} '
          f'{KEY_TALL:.0f}" width="{KEY_WIDE:.0f}" height="{KEY_TALL:.0f}" '
          f'role="img" aria-label="A riser joint and its lines">{body}'
          f'<text x="{KEY_CX}" y="{KEY_CY + 7:.0f}" text-anchor="middle" '
          f'font-size="21" font-weight="700" fill="{palette.MUTED}">3</text>'
          f'{marks}</svg>')


def _grade_badge(grade, small: bool = True):
    """A condition, drawn the way the record windows draw it."""
    if grade is None:
        _html('<span class="ws-badge ws-blank">·</span>')
        return
    tint = palette.condition(grade)
    loud = grade >= 4
    style = (f'background:{tint};border-color:{tint};color:#fff'
             if loud else f'border-bottom-color:{tint};color:{tint}')
    _html(f'<span class="ws-badge{" ws-sm" if small else ""}" '
            f'style="{style}">{grade}</span>')


# -- when each joint next needs something ---------------------------------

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


def _long(when: datetime) -> str:
    return when.strftime('%d %b %Y')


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


def _month_start(asof: datetime, index: int) -> datetime:
    month = asof.month - 1 + index
    return datetime(asof.year + month // 12, month % 12 + 1, 1)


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


# -- the fleet, as a rack or as a table -----------------------------------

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


#: Every column, and what sorting by it means.
#:
#: A column sorts by what it is, not by the characters it prints. "Due in"
#: reads 5 d, 48 d over, 111 d and sorts by the number of days; a condition
#: sorts by its grade; a date sorts as a date. Sorting a table by its own
#: strings is how "111 d" ends up before "48 d over".
#:
#: Nothing sorts to nowhere: a joint with no date is not first and not last
#: by accident, it is last on purpose, because a blank is not an early date.
FAR = datetime.max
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


def _naturally(label: str):
    """
    Sort a joint number the way somebody reads it.

    As plain text, 1, 10, 100, 109, 11, 110 is the correct answer and a
    useless one. Split into runs of digits and runs of letters, each run of
    digits compared as a number, so PAR-9 comes before PAR-10 and both come
    before PAR-100.
    """
    return tuple((0, int(bit), '') if bit.isdigit() else (1, 0, bit.lower())
                 for bit in re.findall(r'\d+|\D+', str(label)))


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


#: Which way the arrow points. Up is the order a reader expects first --
#: A before Z, 1 before 9, soonest before latest -- whatever the column holds.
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


def _badge_html(grade) -> str:
    if grade is None:
        return '<span class="ws-badge ws-blank">·</span>'
    tint = palette.condition(grade)
    style = (f'background:{tint};border-color:{tint};color:#fff'
             if grade >= 4 else f'border-bottom-color:{tint};color:{tint}')
    return f'<span class="ws-badge ws-sm" style="{style}">{grade}</span>'


def _days_html(days) -> str:
    if days is None:
        return '<span class="ws-days ws-blank">not set</span>'
    if days < 0:
        return f'<span class="ws-days over">{abs(days)} d over</span>'
    near = ' near' if days < 60 else ''
    return f'<span class="ws-days{near}">{days} d</span>'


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


#: Records that have actually happened. A draft says nothing about a
#: component yet, and opening one because it is the newest would answer
#: "what was found on the choke line" with an empty form.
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
    life = (state.get('proto_side') or 'worst') == 'life'
    kind = workflow.ASSESSMENTS if life else workflow.INSPECTIONS
    record = _newest(state, riser_id, kind)
    if record is None:
        ui.notify(
            f'No {"assessment" if life else "inspection"} on file for this '
            f'joint', type='warning')
        return
    await show_record(state, record, part=str(part))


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


# -- the rail: the fleet, or the one joint being read ---------------------

def _rail(state: dict, shown, asof: datetime):
    """
    Either what the filters add up to, or the joint somebody has picked.

    Never both, and never empty: with nothing picked this is the summary that
    the filters are changing, so the column earns its width either way.
    """
    found = _picked(state, shown)
    if found is None:
        _fleet_summary(state, shown, asof)
    else:
        _learn_about(state, found.joint.riser_id)
        _picked_joint(state, found, asof)


def _learn_about(state: dict, riser_id: str):
    """
    Fetch what the drawing needs about this joint, if it is not already held.

    The flange reads a length, a buoyancy and an assessment, and none of
    those are on the riser row -- they are a request each. That fetch used to
    hang off the rack's own click, so a joint reached any other way arrived
    with no line conditions and no remaining life: the table, the timeline
    and the rail's own work list all set the joint and none of them asked
    Merit anything.

    Asked here, where the joint is drawn, so every way of picking one gets
    the same answer. Both fetches keep their own caches and return whether
    anything changed, so a joint looked at twice costs one request.
    """
    if not riser_id or state.get('ws_learning') == riser_id:
        return
    known = state.get('proto_shapes') or {}
    if riser_id in known and riser_id in (state.get('proto_assess') or {}):
        return
    state['ws_learning'] = riser_id

    async def learn():
        try:
            changed = await learn_shape(state, riser_id)
            if await fetch_assessment(state, riser_id):
                changed = True
        except Exception as exc:
            logger.error(f"Could not read {riser_id}: {exc}")
            changed = False
        finally:
            state['ws_learning'] = None
        if changed and state.get('ws_picked') == riser_id:
            _again(state)

    background_tasks.create(learn())


def _picked(state: dict, shown):
    wanted = state.get('ws_picked')
    if not wanted:
        return None
    for one in shown:
        if one.joint.riser_id == wanted:
            return one
    return None


def _fleet_summary(state: dict, shown, asof: datetime):
    # The same horizon the strip splits its jobs on. It said "within 30 days"
    # while the strip counted sixty, so two numbers on one screen disagreed
    # about what soon meant and neither said which it was using.
    horizon = _soon(state)
    worst = _worst_shown(state)

    late = sum(1 for one in shown if one.joint.next_inspection is not None
               and one.joint.next_inspection < asof)
    soon = sum(1 for one in shown if one.joint.next_inspection is not None
               and 0 <= (one.joint.next_inspection - asof).days <= horizon)
    bad = sum(1 for one in shown
              if (one.joint.condition or 0) >= worst)
    unfit = sum(1 for one in shown
                if not getattr(one.joint, 'fit_to_return', True))

    with ui.element('div').classes('ws-summary'):
        ui.label('The fleet, as filtered').classes('ws-eyebrow')
        with ui.element('div').classes('ws-summary-count'):
            ui.label(str(_owed(shown))).classes('ws-summary-n')
            ui.label(f'of {len(shown)} owe work').classes('ws-summary-of')
    with ui.element('div').classes('ws-summary-rows'):
        _summary_row('Overdue', late)
        _summary_row(f'Due within {horizon} days', soon)
        _condition_row(state, worst, bad)
        _summary_row('Not fit to return', unfit)
    _what_is_owed(state, shown)
    with ui.element('div').classes('ws-summary-note'):
        ui.label('Pick a joint in the rack or the table to see its record '
                 'here. Every view on this page filters the others.')


def _summary_row(label: str, value: int):
    with ui.element('div').classes('ws-summary-row'):
        ui.label(label).classes('ws-summary-k')
        ui.label(str(value)).classes('ws-summary-v')


def _worst_shown(state: dict) -> int:
    """Which condition this row counts from. Four unless somebody moved it."""
    grade = state.get('ws_worst')
    return grade if isinstance(grade, int) and 1 <= grade <= 5 else 4


def _condition_row(state: dict, worst: int, count: int):
    """
    How many joints are at a condition or worse, with the condition itself
    the control.

    "Condition 4 or worse" answered one question out of five and left the
    other four to be worked out from the inventory. The numeral is the same
    chip the filter bar uses, so a grade means one thing wherever it is
    drawn, and clicking it walks up the scale and back round to 1.
    """
    with ui.element('div').classes('ws-summary-row'):
        with ui.element('span').classes('ws-summary-k ws-summary-cond'):
            ui.label('Condition')
            chip = _html(
                f'<button class="ws-grade ws-grade-step" type="button" '
                f'style="{_grade_face(worst, False)}">{worst}</button>')
            chip.tooltip(f'{questions.condition_words(worst) or worst}'
                         f' · click for condition '
                         f'{worst + 1 if worst < 5 else 1}')
            chip.on('click', lambda: _again(
                state, ws_worst=worst + 1 if worst < 5 else 1))
            ui.label('or worse')
        ui.label(str(count)).classes('ws-summary-v')


#: Whether the paperwork panel is offered on the page.
#:
#: Off while it is redrawn. It carries the old page's furniture and does not
#: match the card around it, and the gaps report that gave it its point --
#: which joints nothing on file names -- has to be rebuilt. Set this true to
#: have it back; nothing else has to change.
SHOW_PAPERWORK = False


#: Whether the timings are offered on the page.
#:
#: Off. The measuring itself stays on -- it costs a clock read per request
#: and every read still writes its breakdown to the log, which is where it
#: was wanted from -- but the panel is not something a working page needs a
#: button for. Set this true to have it back; nothing else has to change.
SHOW_TIMING = False


#: How many jobs the rail lists before handing over to the table. Eight is
#: about what fits beside the fleet summary without the column outrunning the
#: page; past that the table is the better place to read a list, and it can
#: sort and group.
RAIL_CAP = 8


def _what_is_owed(state: dict, shown):
    """
    The next few jobs owed, by name, most overdue first.

    This was a second copy of the strip -- the same jobs, the same counts, in
    a narrower column -- which taught nobody anything the strip had not
    already said, and clicking it did the same filtering by a different and
    less obvious route.

    A count is not a job. "Certificate expired 27" is a fact about the fleet;
    "PAR-104 · Certificate expired · 42d overdue" is something somebody can
    go and do, and it reads as work rather than as a chart. So the strip
    keeps the counting and this keeps the naming, and clicking a row here
    opens that joint rather than filtering the page behind it.
    """
    here = {one.joint.riser_id for one in shown}
    at = {one.joint.riser_id: one for one in shown}
    items = [item for item in (state.get('ws_items') or [])
             if item.riser_id in here]
    if not items:
        return

    # `todo.gather` already sorts most overdue first and puts anything
    # without a date last, so nothing without a deadline can push a joint
    # that is forty days late off the bottom of the list.
    with ui.element('div').classes('ws-owed'):
        with ui.element('div').classes('ws-owed-head'):
            ui.label('What needs doing').classes('ws-eyebrow')
            ui.label('most overdue first').classes('ws-owed-note')
        for item in items[:RAIL_CAP]:
            _owed_row(state, item, at.get(item.riser_id))
        if len(items) > RAIL_CAP:
            rest = len(items) - RAIL_CAP
            more = _html(
                f'<button class="ws-owed-more" type="button">'
                f'and {rest} more · open the full list</button>')
            more.tooltip('every job owed on the joints shown, in the table, '
                         'most urgent first')
            more.on('click', lambda: _again(
                state, ws_view='table', ws_sort='urgency', ws_picked=None))


def _owed_row(state: dict, item, one):
    """One job, on one named joint, and a way straight to it."""
    tint = todo.KIND_COLOURS.get(item.kind, palette.FAINT)
    late = item.overdue
    name = _name_of(one) if one is not None else item.label
    row = ui.element('div').classes('ws-owed-row')
    row.tooltip(f'{item.rig} · {item.detail or item.kind}'
                ' · click to open this joint')
    with row:
        _html(f'<span class="ws-dot" style="border-color:{tint}">></span>'
              .replace('>>', '>'))
        with ui.element('div').classes('ws-owed-body'):
            with ui.element('div').classes('ws-owed-line'):
                ui.label(name).classes('ws-owed-joint')
                ui.label(item.says).classes(
                    'ws-owed-when' + (' late' if late else ''))
            # The strip's wording, not the raw kind: a certificate five
            # days from lapsing said "Certificate due" here and "Certificate
            # expiring" above, which is one job under two names.
            ui.label(_job_words(_job_key(item))).classes('ws-owed-k')
    row.on('click', lambda _e=None, rid=item.riser_id: _again(
        state, ws_picked=rid))


def _stage_words(one) -> str:
    """
    Where this joint stands, saying which inspection where it is one.

    "Inspection due" is two different jobs on two different clocks -- a joint
    can owe a major while its annual is years off -- and the strip has said
    which since it started counting jobs. The rail said the bare stage, so
    the one place showing a single joint in full was the one place not
    saying what was actually owed on it.
    """
    words = stages.WORDS.get(one.stage, '')
    if one.stage not in (stages.INSPECTION_DUE, stages.INSPECTING):
        return words
    kind = todo.inspect_kind(one.joint)
    if kind == todo.INSPECT:
        return words            # the row does not say which; nor will this
    if one.stage == stages.INSPECTION_DUE:
        return kind                      # "Major inspection due", as the
                                         # strip and the work list say it
    return f"{kind.replace(' due', '')} under way"


def _name_of(one) -> str:
    """
    What a joint is called, in full.

    `Placed.label` is Merit's own, so a joint numbered PAR-100 reads as
    PAR-100 rather than as 100 -- three rigs in this fleet number their
    joints from one, and the prefix is the only thing telling them apart.
    """
    return str(getattr(one, 'label', '')
               or getattr(one.joint, 'joint_number', '') or '?')


def _picked_joint(state: dict, found, asof: datetime):
    joint = found.joint
    tint = stages.COLOURS.get(found.stage, palette.FAINT)

    with ui.element('div').classes('ws-picked'):
        with ui.element('div').classes('ws-picked-top'):
            with ui.element('div').classes('ws-picked-who'):
                with ui.element('div').classes('ws-picked-name'):
                    ui.label(f'Joint {_name_of(found)}').classes(
                        'ws-picked-joint')
                    _grade_badge(joint.condition, small=False)
                ui.label(found.rig).classes('ws-picked-rig')
            _html('<button class="ws-x big" type="button" '
                    'aria-label="Clear selection">×</button>').on(
                'click', lambda: _again(state, ws_picked=None))
        waiting = state.get('ws_learning') == joint.riser_id
        with ui.element('div').classes('ws-picked-facts'):
            for label, value in _facts(state, joint):
                with ui.element('div'):
                    ui.label(label).classes('ws-eyebrow')
                    # A dash while the answer is still on its way says the
                    # joint has no length. A bar says the page is fetching
                    # one, which is a different thing and the true one.
                    if waiting and value == '—':
                        _html('<span class="ws-skel-bit"></span>')
                    else:
                        ui.label(value).classes('ws-picked-fact')

    with ui.element('div').classes('ws-band').style(
            f'border-left-color: {tint}; background: {tint}12;'):
        with ui.element('div').classes('ws-band-top'):
            _html(f'<span class="ws-dot big" style="border-color:{tint}">'
                    f'</span>')
            ui.label(_stage_words(found)).classes(
                'ws-band-word').style(f'color: {tint};')
        ui.label(stages.MEANS.get(found.stage, '')).classes('ws-band-means')
        if not getattr(joint, 'fit_to_return', True):
            ui.label(getattr(joint, 'why_unfit', '')
                     or 'Not fit to return to service').classes('ws-band-unfit')

    # The detailed icon, as variant D draws it -- one picture, four reads.
    # `big_flange` draws the Worst/Box/Pin/Life switch itself, so adding one
    # here put two of them on the rail, one above the other.
    with ui.element('div').classes('ws-shape'):
        big_flange(state, found)

    _sheet(state, joint)
    _records(state, joint)


def _facts(state: dict, joint):
    length = (state.get('proto_shapes') or {}).get(
        joint.riser_id, {}).get('length')
    return (
        ('Length', f'{length:g} ft' if length else '—'),
        ('Buoyancy', 'Pup, slick' if is_pup(state, joint) else 'Buoyant'),
        ('State', _state_word(joint)),
    )


def _sheet(state: dict, joint):
    """
    The joint's own facts, the five variant D shows and no more. Remaining
    life was a sixth here and is not one there -- it belongs to a line rather
    than to the joint, and the drawing above already says it per line.
    """
    rows = (
        ('Serial', joint.serial or '-', '', True),
        ('Certificate', date(joint.expires), '', True),
        ('Next due', date(joint.next_inspection),
         getattr(joint, 'due_words', '') or '', True),
        ('Last major', date(getattr(joint, 'last_major', None)), '', True),
        ('Last annual', date(getattr(joint, 'last_annual', None)), '', True),
    )
    with ui.element('div').classes('ws-sheet'):
        for label, value, note, mono in rows:
            with ui.element('div').classes('ws-sheet-row'):
                ui.label(label).classes('ws-sheet-k')
                with ui.element('span').classes('ws-sheet-vs'):
                    if note:
                        ui.label(note).classes('ws-sheet-note')
                    ui.label(str(value)).classes(
                        'ws-sheet-v' + ('' if mono else ' quiet'))


def _records(state: dict, joint):
    """
    Every inspection and assessment on this joint, newest first.

    Clicking one opens the record window that is already finished, so the two
    halves of the tool are the same tool.
    """
    held = [record for record in (state.get('records') or [])
            if record.riser_id == joint.riser_id]
    groups = (('Inspections', workflow.INSPECTIONS),
              ('Assessments', workflow.ASSESSMENTS))
    for title, kind in groups:
        mine = sorted([r for r in held if r.kind == kind],
                      key=lambda r: r.started or datetime.min, reverse=True)
        if not mine:
            continue
        with ui.element('div').classes('ws-records'):
            with ui.element('div').classes('ws-records-head'):
                ui.label(title).classes('ws-eyebrow')
                ui.label(str(len(mine))).classes('ws-records-n')
            for record in mine:
                _record(state, record)


def _record(state: dict, record):
    said = str(record.state or '').upper()
    tint = (palette.CONDITION[5] if said == 'REJECTED'
            else palette.condition(3) if said in ('PENDING', 'DRAFT', 'NEW')
            else palette.condition(1))
    row = ui.element('div').classes('ws-rec').style(
        f'border-left-color: {tint};')
    with row:
        with ui.element('span').classes('ws-rec-what'):
            ui.label(record.type_name or 'Record').classes('ws-rec-kind')
            ui.label(record.raised_by or '—').classes('ws-rec-who')
        with ui.element('span').classes('ws-rec-when'):
            ui.label(said.title()).classes('ws-rec-state').style(
                f'color: {tint};')
            ui.label(date(record.started)).classes('ws-rec-date')

    async def open_it(_event=None):
        await show_record(state, record)

    row.on('click', open_it)


#: The two things on this page that are raw markup rather than NiceGUI
#: elements, and so need their own way back to Python.
#:
#: The table because six hundred rows each carrying a handler is how a page
#: gets slow, and the range input because a native `change` from inside a
#: `ui.html` never reaches a NiceGUI handler -- the slider moved, the date did
#: not, and nothing was logged.
#:
#: `change` and not `input`: `input` fires on every pixel of a drag, and each
#: one would redraw the whole fleet.
_WIRING = """
<script>
/* The table, because six hundred rows each carrying a handler is how a page
   gets slow. The range input, because a native change from inside a ui.html
   never reaches a NiceGUI handler. The rig menu, because filtering it in
   Python redrew the menu on every keystroke and took the caret with it. */
(function () {
  document.addEventListener('click', function (e) {
    /* Before the row check: a heading is not inside a row, but reading it
       first keeps the two paths from ever being confused if one day it is. */
    var sorter = e.target.closest && e.target.closest('.ws-sort[data-sort]');
    if (sorter) { emitEvent('ws_sort_col', sorter.dataset.sort); return; }

    var row = e.target.closest && e.target.closest('.ws-row[data-riser]');
    if (row) { emitEvent('ws_row', row.dataset.riser); return; }

    /* Anywhere outside the open menu shuts it -- except the button that
       opened it, which would otherwise open it again on the way back up. */
    var menu = document.querySelector('.ws-menu');
    if (menu && !menu.contains(e.target)
        && !(e.target.closest && e.target.closest('.ws-rigs'))) {
      emitEvent('ws_shut_menu', true);
    }
  });

  /* The rig menu's own state, held here rather than in the DOM.

     Ticking a rig changes what the page shows, so it redraws, and the redraw
     rebuilds this menu from scratch. Everything the reader had set up went
     with it: the word they had typed, the thirteen rows it had left, where
     they had scrolled to and the caret. Picking a second rig off a filtered
     list meant typing the word again, every time.

     None of that is worth a round trip to Python -- it is how one reader is
     looking at the list, not what the page is showing -- so it is kept in
     these three variables and put back the moment a new menu appears. */
  var rigWord = '';
  var rigScroll = 0;

  function filterRigs() {
    var want = rigWord.trim().toLowerCase();
    var shown = 0;
    document.querySelectorAll('.ws-menu-row').forEach(function (row) {
      var hit = !want || (row.dataset.name || '').indexOf(want) >= 0;
      row.style.display = hit ? '' : 'none';
      if (hit) { shown += 1; }
    });
    var none = document.querySelector('.ws-no-match');
    if (none) { none.style.display = shown ? 'none' : 'block'; }
  }

  function restoreRigs() {
    var menu = document.querySelector('.ws-menu');
    if (!menu) {
      /* Shut. Next time it opens it opens whole, which is what somebody
         reaching for it a second time expects. */
      rigWord = ''; rigScroll = 0;
      return;
    }
    var input = menu.querySelector('.ws-search');
    if (input && input.value !== rigWord) { input.value = rigWord; }
    filterRigs();
    var list = menu.querySelector('.ws-menu-list');
    if (list && list.scrollTop !== rigScroll) { list.scrollTop = rigScroll; }
    /* The caret goes back to the search whenever something is typed in
       it, which is how any multi-select behaves: you are filtering, so you
       are working from the keyboard, and picking three rigs off one word
       should not mean clicking back into the box twice. Not tracked through
       focus events -- preventScroll because focusing the top of a popover
       otherwise scrolls the page under it. */
    if (rigWord && input && document.activeElement !== input) {
      try { input.focus({preventScroll: true}); } catch (err) { input.focus(); }
      try { input.setSelectionRange(rigWord.length, rigWord.length); }
      catch (err) { /* a type with no selection. The caret is the point. */ }
    }
  }

  /* documentElement, not body: this whole script is in the head, where
     document.body is still null. Observing it threw, and the throw took
     every listener registered below it with it -- the search stopped
     filtering at all, which looked like a worse version of the fault being
     fixed rather than a typo one line up.

     Only childList: the restore above writes .value, .style and .scrollTop,
     none of which are child changes, so putting the menu back cannot set
     this off again. */
  new MutationObserver(restoreRigs).observe(
    document.documentElement, {childList: true, subtree: true});

  /* Capturing, because a scroll inside the list does not bubble. */
  document.addEventListener('scroll', function (e) {
    if (e.target && e.target.classList
        && e.target.classList.contains('ws-menu-list')) {
      rigScroll = e.target.scrollTop;
    }
  }, true);

  /* Filtered here, so the input is never rebuilt and never loses the caret. */
  document.addEventListener('input', function (e) {
    if (!e.target || !e.target.classList) return;

    if (e.target.classList.contains('ws-search')) {
      rigWord = e.target.value;
      /* A new word is a new list, so it is read from the top. */
      rigScroll = 0;
      filterRigs();
      var list = document.querySelector('.ws-menu-list');
      if (list) { list.scrollTop = 0; }
      return;
    }

    if (e.target.classList.contains('ws-range')) { asAt(e.target); }
  });

  document.addEventListener('change', function (e) {
    if (!e.target || !e.target.classList) return;
    if (e.target.classList.contains('ws-range')) { asAt(e.target, true); }
    /* On blur and on the spinner, not on the keystroke: a redraw rebuilds
       this field and would take the caret out of it mid-number. */
    if (e.target.classList.contains('ws-soon-in')) {
      emitEvent('ws_soon', e.target.value);
    }
    if (e.target.classList.contains('ws-date')) {
      emitEvent('ws_merit_date',
                [e.target.dataset.field || '', e.target.value || '']);
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && e.target && e.target.classList
        && e.target.classList.contains('ws-soon-in')) {
      e.preventDefault();
      emitEvent('ws_soon', e.target.value);
    }
  });

  /* The date under the thumb is written here, at once, and the page is asked
     to redraw behind it. Waiting for the server to answer before moving the
     label is what made the slider feel like it was lagging: the work is not
     slow, the acknowledgement was. */
  var waiting = null;
  var MONTHS = ['Jan','Feb','Mar','Apr','May','Jun',
                'Jul','Aug','Sep','Oct','Nov','Dec'];
  function asAt(input, settled) {
    var days = Number(input.value);
    var when = new Date(Date.now() + days * 86400000);
    var label = document.querySelector('.ws-asof-date');
    var off = document.querySelector('.ws-asof-off');
    if (label) {
      label.textContent = String(when.getDate()).padStart(2, '0') + ' '
        + MONTHS[when.getMonth()] + ' ' + when.getFullYear();
    }
    if (off) {
      off.textContent = days === 0 ? 'today'
        : (days > 0 ? '+' : '\u2212') + Math.abs(days) + ' days';
    }
    var fill = ((days + 360) / 1080 * 100).toFixed(2);
    input.style.background = 'linear-gradient(to right, #1f3a5f 0 ' + fill
      + '%, #e2e5e8 ' + fill + '% 100%) center/100% 4px no-repeat';

    /* The page is redrawn when the thumb is let go, not while it moves.
       Every report re-places two hundred joints, and asking for that on each
       pixel of a drag is what made the slider feel like it was dragging the
       page behind it. The label above has already moved. */
    clearTimeout(waiting);
    if (settled) { emitEvent('ws_asof', input.value); }
    else { waiting = setTimeout(function () {
      emitEvent('ws_asof', input.value); }, 400); }
  }
})();
</script>
"""


# ================================================================= styling

#: Written as classes, not as inline style strings. The same border was typed
#: nine times in variant D and drifted in six of them.
#:
#: Every colour comes from `ui/theme.py` or from `palette.py` through a
#: variable, so nothing here can disagree with the record windows opened from
#: this page.
CSS = '''
<style>
.ws-card {
  --line:  #e2e5e8;
  --ink:   #16181d;
  --muted: #6b7280;
  --faint: #9aa0a6;
  --edge:  #cfd4da;
  --hair:  #f1f3f5;
  --rule:  #eef0f3;
  --inset: #fafbfc;
  --wash:  #f2f5f9;
  --accent: #1f3a5f;
  --deep:  #16283f;

/* The card is as tall as it needs to be and the page scrolls it. Fixed to
   the viewport with its two columns scrolling inside, a window ended up with
   three scrollbars -- one for the page, one for the fleet and one for the
   rail -- and no way to see the bottom of one without losing the top of
   another. */
  display: flex; flex-direction: column; width: 100%; max-width: 1320px;
  margin: 0 auto; box-sizing: border-box;
  background: #fff; border: 1px solid var(--edge); border-radius: 10px;
  box-shadow: 0 14px 38px rgba(22,24,29,.13), 0 2px 6px rgba(22,24,29,.05);
  overflow: hidden;
}

.ws-bare { display: contents; }
.ws-eyebrow {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--faint);
}
/* Drawn, not typed. The character it used to be is a "small" triangle by
   definition and Inter does not carry it, so its size came from whichever
   font the machine fell back to. Ten pixels wide, a stroke that matches the
   weight of the words beside it, and the same on every machine. */
.ws-caret {
  flex: none; width: 10px; height: 6px; fill: none; stroke: currentColor;
  stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round;
  color: var(--muted); transition: transform .12s ease;
}
.ws-caret.on { transform: rotate(180deg); }
/* An inline caret needs lifting onto the words' optical centre; a caret that
   is a flex item is already centred by the row it sits in. */
.ws-link-row { display: inline-flex; align-items: center; gap: 6px; }
.ws-dot {
  display: inline-block; flex: none; width: 11px; height: 11px;
  border-radius: 50%; box-sizing: border-box; border: 3px solid currentColor;
}
.ws-dot.big { width: 13px; height: 13px; border-width: 4px; }

/* -- the bar along the top --------------------------------------------- */
.ws-head {
  flex: none; display: flex; align-items: center; justify-content: space-between;
  gap: 24px; flex-wrap: wrap; padding: 15px 30px 14px;
  border-bottom: 1px solid var(--line);
}
.ws-title {
  font-size: 1.35rem; font-weight: 650; letter-spacing: -.02em;
  line-height: 1.2; margin: 6px 0 0;
}
.ws-head-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
/* Placeholders, breathing slowly. Slow on purpose: a fast pulse reads as
   something going wrong, and nothing is. */
.ws-skel {
  border-radius: 5px; background: var(--rule); flex: none;
  animation: ws-breathe 1.8s ease-in-out infinite;
}
@keyframes ws-breathe { 0%, 100% { opacity: 1 } 50% { opacity: .5 } }
.ws-skel-track { width: 100%; border-radius: 2px; margin: 16px 0 20px; }
.ws-strip-skel { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.ws-skel-stage {
  gap: 7px; border-top-color: var(--line); cursor: default;
}
.ws-skel-rack { gap: 6px; padding-top: 22px; justify-content: center; }
.ws-skel-jt {
  width: 34px; height: 34px; border-radius: 50%; box-sizing: border-box;
  border: 4px solid var(--rule);
  animation: ws-breathe 1.8s ease-in-out infinite;
}

.ws-unread { padding: 34px 30px 10px; text-align: center; }
.ws-unread-head { font-size: 1rem; font-weight: 620; display: block; }
.ws-unread-words {
  font-size: .82rem; color: var(--muted); line-height: 1.6; display: block;
  max-width: 52ch; margin: 8px auto 0;
}
.ws-unread-note { font-size: .78rem; color: var(--accent); display: block;
  margin-top: 12px; }

.ws-picker { position: relative; }
.ws-rigs {
  display: inline-flex; align-items: center; gap: 10px; height: 36px;
  padding: 0 13px; border: 1px solid var(--edge); border-radius: 8px;
  background: #fff; cursor: pointer; font-family: inherit;
}
.ws-rigs:hover { background: var(--inset); }
.ws-rigs-words {
  font-size: .84rem; font-weight: 560; color: var(--ink); white-space: nowrap;
  max-width: 220px; overflow: hidden; text-overflow: ellipsis;
}
.ws-btn {
  display: inline-flex; align-items: center; height: 36px; padding: 0 17px;
  border: 1px solid var(--edge); border-radius: 8px; background: #fff;
  color: var(--muted); font-family: inherit; font-size: .82rem; cursor: pointer;
}
.ws-btn.go {
  border-color: var(--accent); background: var(--accent); color: #fff;
  font-weight: 560;
}
.ws-btn.go:hover { background: var(--deep); }

.ws-menu {
  position: absolute; z-index: 9; top: calc(100% + 6px); right: 0; width: 340px;
  border: 1px solid var(--edge); border-radius: 8px; background: #fff;
  box-shadow: 0 12px 28px rgba(22,24,29,.16);
}
.ws-search-wrap { padding: 9px 10px; border-bottom: 1px solid var(--rule); }
.ws-search {
  width: 100%; box-sizing: border-box; height: 32px; padding: 0 10px;
  border: 1px solid var(--line); border-radius: 6px; font-family: inherit;
  font-size: .79rem; color: var(--ink); outline: none;
}
.ws-search:focus { border-color: var(--accent); }
.ws-menu-list { max-height: 264px; overflow-y: auto; padding: 5px; }
.ws-menu-row {
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 7px 9px;
  border: 0; border-radius: 6px; background: none; cursor: pointer;
  font-family: inherit; font-size: .79rem; text-align: left; color: var(--ink);
}
.ws-menu-row:hover { background: var(--inset); }
/* Named apart from the timeline's month tick, which is also a `.ws-tick`
   and sets `width: 100%`. Sharing the name, the later rule won: the tick box
   in the rig menu came out three hundred pixels wide and squeezed every rig
   name beside it to nothing. */
.ws-check {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; flex: none; border-radius: 3px; font-size: .6rem;
  color: #fff; border: 1px solid var(--edge); background: #fff;
}
.ws-check.on { border-color: var(--accent); background: var(--accent); }
/* `flex: 1; min-width: 0` or the name is a flex item that shrinks to
   nothing: it measured nought by nineteen while its text needed a hundred
   and twenty-one, so every rig in the menu was an empty row that could still
   be clicked. */
.ws-menu-name {
  flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ws-menu-n {
  margin-left: auto; flex: none; font-family: "IBM Plex Mono", ui-monospace,
  monospace; font-size: .72rem; color: var(--faint);
}
.ws-menu-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 8px 12px; border-top: 1px solid var(--rule); background: var(--inset);
}
.ws-menu-count { font-size: .72rem; color: var(--muted); }
.ws-menu-acts { display: flex; gap: 12px; }
.ws-link {
  border: 0; background: none; padding: 0; font-family: inherit;
  font-size: .76rem; color: var(--accent); cursor: pointer;
}
.ws-link.quiet { color: var(--muted); }
.ws-empty { padding: 14px 9px; font-size: .78rem; color: var(--faint); }
.ws-no-match {
  display: none; padding: 14px 9px; font-size: .78rem; color: var(--faint);
}

/* -- where the numbers came from --------------------------------------- */
.ws-source {
  flex: none; display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
  padding: 9px 30px; border-bottom: 1px solid var(--line);
}
.ws-source-words { font-size: .74rem; color: var(--faint); }
.ws-source-note { font-size: .72rem; color: var(--muted); }
.ws-merit {
  flex-basis: 100%; border-top: 1px solid var(--rule); margin-top: 4px;
  padding: 12px 0 6px;
}
.ws-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; }
.ws-pill {
  padding: 4px 11px; border-radius: 999px; cursor: pointer; font-family: inherit;
  font-size: .76rem; border: 1px solid var(--line); background: #fff;
  color: var(--faint);
}
.ws-pill.on { border-color: var(--accent); background: var(--accent); color: #fff; }
/* Six fields on one grid rather than six rows down the left edge. Auto-fit
   so the panel is three across at full width and folds to two and then one
   without a breakpoint being named -- Quasar owns the breakpoint class
   names, and three controls on this page have vanished into one. */
.ws-merit-grid {
  display: grid; gap: 18px 26px;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}
/* Three across at full width, which puts the three sets of chips on one row
   and the three narrow controls on the next -- and folds to two and then
   one without a breakpoint being named, because Quasar owns those names and
   three controls on this page have vanished into one. */
.ws-field {
  display: flex; flex-direction: column; gap: 6px; min-width: 0;
  align-content: start;
}
.ws-field-k {
  font-size: .72rem; font-weight: 600; color: var(--ink); cursor: help;
  align-self: flex-start;
}
.ws-field-in { display: flex; align-items: center; min-height: 26px; }

.ws-date {
  padding: 3px 7px; border: 1px solid var(--line); border-radius: 3px;
  background: #fff; color: var(--ink); font-family: inherit; font-size: .75rem;
}
.ws-date:focus {
  outline: none; border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.ws-source-dirty {
  font-size: .71rem; font-weight: 600; color: #8a6100;
}

/* -- the strip of counts ------------------------------------------------ */
.ws-strip {
  flex: none; display: grid; gap: 1px; background: var(--line);
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  border-bottom: 1px solid var(--line);
}
.ws-soon {
  display: flex; align-items: center; gap: 6px; margin-left: 18px;
  padding-left: 18px; border-left: 1px solid var(--line);
}
.ws-soon-k { font-size: .72rem; color: var(--muted); white-space: nowrap; }
.ws-soon-in {
  width: 52px; padding: 3px 6px; border: 1px solid var(--line);
  border-radius: 3px; background: #fff; color: var(--ink);
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .78rem;
  font-variant-numeric: tabular-nums; text-align: right;
}
.ws-soon-in:focus {
  outline: none; border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}
.ws-stage {
  display: flex; flex-direction: column; align-items: flex-start; gap: 3px;
  width: 100%; box-sizing: border-box; padding: 11px 16px 12px;
  border: 0; border-top: 3px solid transparent; cursor: pointer;
  background: #fff; text-align: left;
}
.ws-stage.quiet { background: var(--inset); }
.ws-stage.off { background: var(--inset); }
.ws-stage.on { background: var(--wash); box-shadow: inset 0 -2px 0 var(--accent); }
.ws-stage.flat { cursor: default; }
.ws-stage.flat .ws-stage-count, .ws-stage.flat .ws-stage-label {
  color: var(--faint);
}
.ws-owed-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 10px;
}
.ws-owed-note { font-size: .66rem; color: var(--faint); }
.ws-owed-row { align-items: flex-start; }
.ws-owed-row:hover { background: var(--inset); }
.ws-owed-row .ws-dot { margin-top: 6px; flex: none; }
.ws-owed-body { min-width: 0; flex: 1; }
.ws-owed-line {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 8px;
}
.ws-owed-joint {
  font-size: .78rem; font-weight: 600; color: var(--ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ws-owed-when {
  flex: none; font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-size: .68rem; color: var(--muted); font-variant-numeric: tabular-nums;
}
.ws-owed-when.late { color: #a32b23; font-weight: 600; }
.ws-owed-more {
  width: 100%; margin-top: 8px; padding: 7px 8px; border: 1px dashed var(--line);
  border-radius: 4px; background: none; color: var(--muted);
  font-family: inherit; font-size: .7rem; cursor: pointer;
}
.ws-owed-more:hover { border-color: var(--accent); color: var(--accent); }
.ws-stage-count {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 1.35rem;
  font-weight: 600; letter-spacing: -.02em; line-height: 1.1;
  font-variant-numeric: tabular-nums; color: var(--ink);
}
.ws-stage.off .ws-stage-count { color: #c3c9d1; }
.ws-stage.quiet .ws-stage-count { color: var(--muted); }
.ws-stage-name { display: flex; align-items: center; gap: 8px; min-width: 0; }
.ws-stage-label {
  font-size: .75rem; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap;
}
.ws-stage.off .ws-stage-label { color: #b9bfc6; }
.ws-stage.quiet .ws-stage-label { color: var(--faint); }

/* -- the filter bar ----------------------------------------------------- */
.ws-filters {
  flex: none; display: flex; align-items: center; gap: 8px 20px;
  flex-wrap: wrap; padding: 7px 30px 8px; border-bottom: 1px solid var(--line);
  background: var(--inset);
}
.ws-filter-left, .ws-filter-right {
  display: flex; align-items: center; gap: 9px; flex-wrap: wrap;
}
.ws-filter-right { margin-left: auto; gap: 10px; }
.ws-grade {
  display: inline-flex; align-items: center; padding: 1px 9px 2px;
  border-radius: 6px; cursor: pointer; font-family: inherit; font-size: .78rem;
  font-weight: 650; font-variant-numeric: tabular-nums; background: #fff;
  border: 1px solid var(--line); border-bottom-width: 2px;
}
.ws-grade.on {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
/* The grade is the thing; how many there are of it is a footnote, so it is
   set light against the grade's own weight. */
.ws-grade-n {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  font-weight: 400; font-variant-numeric: tabular-nums; margin-left: 6px;
  color: var(--faint);
}
.ws-grade.on .ws-grade-n { color: #fff; }
/* Four and five are filled, so their count has to be legible on the fill
   rather than against the page. */
.ws-grade[style*="#fff"] .ws-grade-n { color: rgba(255, 255, 255, .78); }
.ws-summary-cond { display: inline-flex; align-items: center; gap: 6px; }
/* The same chip as the filter bar, a shade smaller: it is a control inside a
   sentence here rather than one of a row of five. */
.ws-grade-step { padding: 0 7px 1px; font-size: .74rem; }
.ws-toggle {
  padding: 2px 12px 3px; border-radius: 8px; cursor: pointer;
  font-family: inherit; font-size: .76rem; border: 1px solid var(--line);
  background: #fff; color: var(--muted);
}
.ws-toggle.on { border-color: var(--accent); background: var(--accent); color: #fff; }
.ws-reset {
  border: 0; background: none; font-family: inherit; font-size: .76rem;
  color: var(--muted); cursor: pointer; text-decoration: underline dotted;
  padding: 0;
}
.ws-tabs {
  display: flex; border: 1px solid var(--line); border-radius: 8px;
  overflow: hidden; background: #fff;
}
.ws-tabs { align-items: stretch; height: 23px; }
.ws-tab {
  display: flex; align-items: center; padding: 0 12px; border: 0;
  cursor: pointer; font-family: inherit; font-size: .73rem; white-space: nowrap;
  background: transparent; color: var(--muted);
  border-right: 1px solid var(--line);
}
.ws-tab:last-child { border-right: 0; }
.ws-tab.on { background: var(--accent); color: #fff; font-weight: 620; }

/* -- the two columns ---------------------------------------------------- */
.ws-main { display: flex; align-items: stretch; }
.ws-left { flex: 1; min-width: 0; }
/* The rail follows the page down rather than scrolling on its own, so a
   joint stays readable while the fleet beside it is scrolled. */
.ws-rail { width: 330px; flex: none; border-left: 1px solid var(--line); }
.ws-rail-inner { position: sticky; top: 12px; }

/* -- movement ----------------------------------------------------------- */
/* Only what changes on a click, and only colour and shadow -- nothing that
   moves an element, because half this page is numbers lining up in columns
   and a transition on width or padding makes them wander while they settle.
   150ms is about the shortest that still reads as a change rather than a
   redraw. */
.ws-stage, .ws-grade, .ws-pill, .ws-toggle, .ws-disc, .ws-number,
.ws-owed-row, .ws-menu-row, .ws-tab, .ws-link, .ws-reset, .ws-btn,
.ws-cell, .ws-summary-row {
  transition: background-color .15s ease, color .15s ease,
              border-color .15s ease, box-shadow .15s ease, opacity .15s ease;
}
.ws-numbers { transition: opacity .2s ease; }
/* Nothing fades in on a redraw. There was a rule here that faded the card's
   contents up from half opacity, meant for a read landing -- but every click
   on this page redraws the whole card, so it ran on all of them and the page
   flickered on each one. An animation tied to "the DOM was rebuilt" is
   really tied to "somebody clicked", which is the one moment they need
   feedback that is instant.

   What is left animates only while something is genuinely happening: the
   line while Merit is waited on, the bar where a value has not arrived, and
   the mark on a component somebody has just opened a record at. */

/* Somebody who has asked not to be moved is not moved. */
@media (prefers-reduced-motion: reduce) {
  .ws-skel-bit, .ws-busy-line i { animation: none; }
  .ws-stage, .ws-grade, .ws-pill, .ws-toggle, .ws-disc, .ws-number,
  .ws-owed-row, .ws-menu-row, .ws-tab, .ws-link, .ws-reset, .ws-btn,
  .ws-cell, .ws-summary-row, .ws-numbers { transition: none; }
}

/* -- narrower than the page was drawn for ------------------------------- */
/* Widths, not device names: the page has to hold together on a laptop, in a
   half-screen window and beside a browser's own dev tools, and none of those
   is a breakpoint anybody named. Every rule here only ever relaxes a fixed
   width -- nothing is hidden, because a control that vanishes at 1100px is
   a control somebody cannot find. */
@media (max-width: 1180px) {
  /* The rail goes under the fleet rather than squeezing it. Its own width
     was the last fixed one on the page. */
  .ws-main { flex-direction: column; }
  .ws-rail {
    width: auto; border-left: 0; border-top: 1px solid var(--line);
  }
  .ws-rail-inner { position: static; }
  .ws-key { grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); }
}
@media (max-width: 900px) {
  .ws-head { flex-wrap: wrap; gap: 12px; }
  .ws-filters, .ws-source, .ws-busy, .ws-trouble, .ws-short,
  .ws-discs, .ws-fleet, .ws-when { padding-left: 18px; padding-right: 18px; }
  .ws-strip { grid-template-columns: repeat(auto-fit, minmax(132px, 1fr)); }
  .ws-owed, .ws-summary, .ws-summary-rows, .ws-picked, .ws-sheet {
    padding-left: 18px; padding-right: 18px;
  }
  .ws-trouble { flex-wrap: wrap; }
  .ws-trouble-acts { margin-left: 0; }
}
@media (max-width: 640px) {
  .ws-title { font-size: 1.25rem; }
  .ws-filter-right { margin-left: 0; }
  .ws-merit-grid { grid-template-columns: minmax(0, 1fr); }
}

/* -- what is folded away ------------------------------------------------ */
.ws-discs { padding: 13px 30px; border-bottom: 1px solid var(--line); }
.ws-disc-row { display: flex; gap: 9px; flex-wrap: wrap; align-items: center; }
.ws-disc {
  display: inline-flex; align-items: center; gap: 8px; padding: 2px 12px 3px;
  border-radius: 8px; cursor: pointer; font-family: inherit; font-size: .76rem;
  border: 1px solid var(--line); background: #fff; color: var(--ink);
}
.ws-disc.on { border-color: var(--edge); background: var(--wash); }
.ws-cell-chip {
  display: inline-flex; align-items: center; gap: 8px; padding: 5px 11px;
  border-radius: 8px; background: #eef1f5; font-size: .75rem; color: var(--accent);
}
.ws-x {
  border: 0; background: none; padding: 0; color: inherit; font-size: .85rem;
  line-height: 1; cursor: pointer; font-family: inherit;
}
.ws-x.big {
  width: 26px; height: 26px; flex: none; display: flex; align-items: center;
  justify-content: center; border-radius: 6px; color: var(--muted);
  font-size: 1rem;
}
.ws-x.big:hover { background: var(--rule); color: var(--ink); }

.ws-panel { padding-top: 14px; }
.ws-panel-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 16px; flex-wrap: wrap; margin-bottom: 9px;
}
.ws-panel-words { font-size: .74rem; color: var(--muted); }
.ws-panel-hint { font-size: .72rem; color: var(--faint); }
.ws-matrix { display: grid; gap: 3px; align-items: stretch; }
.ws-matrix-col {
  font-size: .66rem; color: var(--muted); text-align: center; line-height: 1.25;
}
.ws-matrix-row { display: flex; align-items: center; font-size: .74rem; color: var(--muted); }
.ws-cell {
  min-height: 38px; border: 0; border-radius: 6px; font-family: inherit;
  font-weight: 700; font-size: .92rem; font-variant-numeric: tabular-nums;
  cursor: pointer; outline: none;
}
.ws-cell.empty { font-weight: 400; font-size: .7rem; cursor: default; }
.ws-cell.on { outline: 2px solid var(--ink); outline-offset: -1px; }

.ws-numbers {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(272px, 1fr));
  gap: 14px 40px; padding-top: 16px;
}
.ws-numbers-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 12px; padding-bottom: 7px; border-bottom: 1px solid var(--edge);
}
.ws-numbers-note { font-size: .68rem; color: var(--faint); }
.ws-number {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; width: 100%; box-sizing: border-box; padding: 9px 2px; border: 0;
  border-bottom: 1px solid var(--hair); background: none; font-family: inherit;
  text-align: left; cursor: pointer;
}
/* No rule under the last of each group. It closed nothing off -- there is
   only white space beneath it -- and read as a row that had lost its
   contents.

   Matched on the wrapper, not the button: every row is emitted through
   `_html`, which puts each one in a display:contents div of its own, so
   `.ws-number:last-child` was true of all six and took every rule out. */
.ws-numbers > div > :last-child .ws-number { border-bottom: 0; }
.ws-number.flat { cursor: default; }
.ws-number-k {
  font-size: .78rem; min-width: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; color: var(--ink);
}
.ws-number.flat .ws-number-k { color: var(--muted); }
.ws-number-u {
  margin-left: 7px; font-size: .64rem; letter-spacing: .04em;
  text-transform: uppercase; color: var(--faint);
}
.ws-number-v {
  display: flex; align-items: baseline; gap: 8px; flex: none;
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 1.05rem;
  font-weight: 600; letter-spacing: -.02em; font-variant-numeric: tabular-nums;
}
.ws-number-go { font-size: .8rem; color: var(--faint); }
/* Merit's own figure in the unit the rest of the page counts in. */
.ws-number-mine {
  font-family: "Inter", system-ui, sans-serif; font-size: .7rem;
  font-weight: 500; color: var(--faint); white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.ws-timing { padding: 4px 0 8px; }
.ws-timing-verdict {
  font-size: .8rem; font-weight: 600; color: var(--ink); margin-bottom: 8px;
}
.ws-timing-body {
  margin: 0; padding: 12px 14px; overflow-x: auto; background: var(--inset);
  border: 1px solid var(--line); border-radius: 4px;
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  line-height: 1.55; color: var(--ink); white-space: pre;
}
.ws-timing-foot {
  display: flex; align-items: baseline; gap: 12px; padding-top: 7px;
}
.ws-timing-note { font-size: .71rem; color: var(--faint); }
/* The figures answer a question nobody is asking any more. Marked rather
   than hidden: a number that came from Merit is still worth seeing, and
   blanking the panel would look like Merit had answered nought. */
.ws-numbers-stale {
  margin: 14px 0 2px; padding: 8px 11px; border-radius: 4px;
  background: #fdf6e8; border-left: 3px solid #8a6100;
  font-size: .73rem; color: var(--ink);
}
.ws-numbers-stale + .ws-numbers { opacity: .62; }
/* A panel the page draws rather than this file. It brings its own
   furniture, so it is given a plain box and left alone. */
.ws-guest { padding: 6px 0 2px; }
.ws-numbers-none { padding-top: 16px; font-size: .78rem; color: var(--faint); }

/* A value on its way, drawn as the space it will take. Sized to the text
   it stands in for, so nothing moves when the answer lands. */
.ws-skel-bit {
  display: inline-block; width: 46px; height: 13px; border-radius: 3px;
  background: linear-gradient(90deg, var(--inset) 25%, #e9edf1 45%,
                              var(--inset) 65%);
  background-size: 240% 100%; animation: ws-shimmer 1.3s ease-in-out infinite;
}
@keyframes ws-shimmer {
  0% { background-position: 130% 0; }
  100% { background-position: -30% 0; }
}

/* Something is happening. A line rather than a spinner: it says the page is
   busy without taking the fleet away from whoever is reading it. */
.ws-busy {
  display: flex; align-items: center; gap: 12px; padding: 7px 30px 8px;
  border-bottom: 1px solid var(--line); background: var(--wash);
}
.ws-busy-line {
  flex: 1; height: 2px; border-radius: 2px; background: var(--line);
  overflow: hidden;
}
.ws-busy-line i {
  display: block; height: 100%; width: 34%; border-radius: 2px;
  background: var(--accent); animation: ws-sweep 1.15s ease-in-out infinite;
}
@keyframes ws-sweep {
  0% { transform: translateX(-105%); }
  100% { transform: translateX(400%); }
}
.ws-busy-word { flex: none; font-size: .72rem; color: var(--muted); }

/* Merit counting more than it serves. A statement, not an alarm: reading
   again cannot change it, so it is set at the weight of a footnote. */
.ws-underserved {
  padding: 7px 30px 8px; border-bottom: 1px solid var(--line);
  background: var(--inset); font-size: .71rem; color: var(--muted);
  line-height: 1.45;
}

/* What went wrong. Not a toast: a read that failed leaves the old numbers on
   screen, and a message that fades leaves somebody reading them. */
.ws-trouble {
  display: flex; align-items: flex-start; gap: 16px;
  padding: 11px 30px 12px; border-bottom: 1px solid var(--line);
  background: #fdf2f0; border-left: 3px solid #a32b23;
}
.ws-trouble-one { min-width: 0; }
.ws-trouble-said { font-size: .76rem; font-weight: 620; color: #a32b23; }
.ws-trouble-detail {
  font-size: .7rem; color: var(--muted); line-height: 1.4;
  overflow-wrap: anywhere;
}
.ws-trouble-acts {
  margin-left: auto; display: flex; align-items: center; gap: 12px;
  flex: none;
}
.ws-btn.tight { padding: 4px 12px; font-size: .74rem; }
.ws-btn.quiet {
  background: #fff; color: var(--muted); border: 1px solid var(--line);
}
.ws-btn.quiet:hover { border-color: var(--edge); color: var(--ink); }

/* A short read. The only fault on this page that makes the numbers look
   better than they are, so it is the only one drawn in the alarm colour. */
.ws-short {
  padding: 12px 30px 13px; border-bottom: 1px solid var(--line);
  background: #fdf2f0; border-left: 3px solid #a32b23;
}
.ws-short-head {
  font-size: .78rem; font-weight: 650; color: #a32b23; margin-bottom: 3px;
}
.ws-short-line { font-size: .72rem; color: var(--ink); }
.ws-short-note { margin-top: 4px; font-size: .72rem; color: var(--muted); }

/* Three columns that each hold one whole idea: the drawing and what its
   parts mean, the condition scale, the stages. It was a nested grid with
   the flange spanning six rows and a list of letters threaded through it,
   which is why it read as a pile rather than as three things. */
/* Four columns on one row: the drawing, what its parts mean, the condition
   scale, the stages. The meanings were stacked under the drawing, which made
   that column twice the height of the other two and the panel twice as tall
   as it needed to be. */
.ws-key {
  display: grid; gap: 26px 40px; padding-top: 18px; align-items: start;
  grid-template-columns:
    auto minmax(150px, 0.9fr) minmax(0, 0.8fr) minmax(0, 1.15fr);
}
.ws-key-shape { flex: none; }
.ws-key-col { min-width: 0; display: flex; flex-direction: column; gap: 8px; }
/* Pulled in a little: the box is wider than the flange to leave room for the
   names, and that margin would otherwise read as a gap in the row. */
.ws-key-glyph { display: block; margin: -6px 0; }
/* Term and meaning in two columns rather than one line with punctuation
   holding them apart. */
/* One term to a line with its meaning under it, because beside the drawing
   there is a column's width rather than a page's. */
.ws-key-lines { display: flex; flex-direction: column; gap: 9px; }
.ws-key-term {
  font-size: .73rem; font-weight: 600; color: var(--ink); white-space: nowrap;
}
.ws-key-means-of {
  font-size: .7rem; color: var(--muted); line-height: 1.35;
  margin-top: 1px;
}
.ws-key-list { display: flex; flex-direction: column; gap: 4px; }
.ws-key-pair { display: flex; flex-direction: column; min-width: 0; }
.ws-key-item {
  display: flex; align-items: center; gap: 8px; font-size: .73rem;
  font-weight: 400; color: var(--muted);
}
.ws-key-stage { display: flex; align-items: flex-start; gap: 9px; }
.ws-key-stage-words {
  display: flex; flex-direction: column; font-size: .73rem; font-weight: 400;
}
.ws-key-means { font-size: .67rem; color: var(--faint); line-height: 1.3; }

.ws-badge {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 25px; height: 25px; padding: 0 5px; font-weight: 650;
  font-variant-numeric: tabular-nums; border-radius: 4px; font-size: .79rem;
  background: var(--inset); border: 1px solid var(--line); border-bottom-width: 2px;
}
/* Namespaced. Written `.sm` it collided with Quasar's own breakpoint class,
   which is declared inside a media query as `display: none` -- so every
   condition badge in the table was in the markup and invisible. This is the
   third time a bare utility name has done this here. */
.ws-badge.ws-sm { min-width: 22px; height: 22px; font-size: .74rem; }
/* Namespaced. A bare `none` in a class list is a name a framework can
   claim, and three controls on this page have gone missing that way. */
.ws-badge.ws-blank { border: 0; background: none; color: var(--edge); }

/* -- when each joint next needs something ------------------------------- */
.ws-when { padding: 16px 30px 18px; border-bottom: 1px solid var(--line); }
.ws-when-head {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 24px; flex-wrap: wrap;
}
.ws-h2 { font-size: .85rem; font-weight: 620; line-height: 1.3; margin: 0; }
.ws-when-note { font-size: .74rem; color: var(--faint); margin-top: 3px; }
.ws-asof { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.ws-asof-when { display: flex; align-items: baseline; gap: 9px; }
.ws-asof-date {
  font-size: 1.05rem; font-weight: 650; letter-spacing: -.015em;
  font-variant-numeric: tabular-nums;
}
.ws-asof-off { font-size: .72rem; color: var(--faint); font-variant-numeric: tabular-nums; }

.ws-slide { margin-top: 14px; }
.ws-range {
  -webkit-appearance: none; appearance: none; display: block; width: 100%;
  margin: 0; height: 18px; background-color: transparent; border-radius: 2px;
}
.ws-range::-webkit-slider-runnable-track { height: 4px; background: transparent; }
.ws-range::-webkit-slider-thumb {
  -webkit-appearance: none; width: 18px; height: 18px; margin-top: -7px;
  border-radius: 50%; background: #fff; border: 5px solid var(--accent);
  box-shadow: 0 1px 4px rgba(22,24,29,.4); cursor: grab;
}
.ws-range:active::-webkit-slider-thumb { cursor: grabbing; }
.ws-range::-moz-range-track { height: 4px; background: transparent; }
.ws-range::-moz-range-thumb {
  width: 18px; height: 18px; border-radius: 50%; background: #fff;
  border: 5px solid var(--accent); box-shadow: 0 1px 4px rgba(22,24,29,.4);
  cursor: grab;
}
.ws-scale { position: relative; height: 18px; margin-top: 2px; }
.ws-scale-tick {
  position: absolute; top: 0; width: 1px; height: 5px; background: #d6dae0;
}
.ws-scale-tick.on { background: var(--accent); }
.ws-scale-word {
  position: absolute; top: 7px; transform: translateX(-50%); white-space: nowrap;
  font-size: .65rem; font-variant-numeric: tabular-nums; color: var(--faint);
}
.ws-scale-word.on { font-weight: 600; color: var(--accent); }

.ws-grid {
  display: grid; grid-template-columns: minmax(0, 96px) 58px
  repeat(18, minmax(0, 1fr)); min-width: 0;
}
.ws-months { align-items: end; margin-top: 14px; }
/* Centred in its own column and ruled off from the next, so a month label
   sits over the joints that fall in it rather than between two of them. */
.ws-tick {
  display: block; width: 100%; text-align: center; border: 0;
  border-left: 1px solid var(--line);
  border-bottom: 2px solid transparent; background: transparent;
  cursor: pointer; font-family: inherit; font-size: .62rem;
  padding: 4px 0 7px; color: var(--faint); font-weight: 500;
}
.ws-tick.year { border-left-color: var(--edge); }
.ws-tick.over {
  border-left: 0; color: #a8544c; font-weight: 650; letter-spacing: -.03em;
  font-size: .58rem;
}
.ws-tick.on {
  border-bottom-color: var(--accent); background: #eef1f5; color: var(--accent);
  font-weight: 650;
}
.ws-lane { align-items: stretch; border-top: 1px solid var(--rule); min-height: 52px; }
/* Wraps rather than trails off: a rig is identified by the whole of its name,
   and "Deepwater Corcovado - Onshore Ex Paros" cut at the width of a column
   is three rigs that all read the same. */
.ws-lane-rig {
  display: flex; align-items: center; min-width: 0; font-size: .72rem;
  line-height: 1.25; color: var(--muted); padding: 4px 8px 4px 0;
  overflow-wrap: anywhere;
}
.ws-cell-lane {
  display: flex; flex-wrap: wrap; align-content: flex-start; gap: 2px;
  padding: 5px 2px; min-width: 0; border-left: 1px solid var(--rule);
}
.ws-cell-lane.first { border-left: 0; }
.ws-cell-lane.on { background: var(--wash); }
.ws-cell-lane.open {
  background: var(--wash); outline: 1px solid var(--edge); border-radius: 4px;
}
.ws-pip {
  width: 15px; height: 15px; flex: none; border: 0; border-radius: 3px;
  cursor: pointer; font-family: inherit; font-size: .6rem; font-weight: 650;
  line-height: 1; padding: 0; color: #fff;
}
.ws-pip.on { outline: 2px solid var(--accent); outline-offset: 1px; }
/* A block, not a footnote: it is the same kind of thing as the pips beside
   it -- some joints -- and it is what somebody clicks to see them. */
.ws-more {
  display: flex; align-items: center; justify-content: center;
  min-width: 15px; height: 15px; padding: 0 3px; border: 0; border-radius: 3px;
  background: var(--accent); color: #fff; font-family: inherit;
  font-size: .58rem; font-weight: 650; line-height: 1; cursor: pointer;
}
.ws-more.open { background: var(--muted); }
.ws-more:hover { filter: brightness(1.12); }

/* -- the fleet ---------------------------------------------------------- */
.ws-fleet { padding: 18px 30px 0; }
.ws-fleet-head {
  position: sticky; top: 0; z-index: 2; display: flex; align-items: baseline;
  justify-content: space-between; gap: 20px; flex-wrap: wrap;
  padding-bottom: 12px; background: #fff;
}
.ws-fleet-count { font-size: .74rem; color: var(--faint); }
.ws-fleet-body { padding-bottom: 26px; }

.ws-nothing {
  border: 1px dashed var(--edge); border-radius: 8px; padding: 34px 20px;
  text-align: center;
}
.ws-nothing-head { font-size: .88rem; font-weight: 600; display: block; }
.ws-nothing-words {
  font-size: .78rem; color: var(--muted); margin-top: 6px; line-height: 1.5;
  display: block; margin-bottom: 14px;
}

.ws-table { border-collapse: collapse; width: 100%; table-layout: fixed; }
/* The same left padding the cells have (10px), because the heading has to
   start where its column's text starts. The sort button's own padding is
   pulled back by an equal margin below, so the button can have a hit area
   without moving the word inside it. */
.ws-table th {
  border-bottom: 1px solid var(--edge); padding: 0 10px 6px; text-align: left;
  white-space: nowrap;
}
/* The heading is the control. A cell that sorts has to be reachable by a
   keyboard and has to say so to a screen reader, which a styled <th> is not
   and a button inside one is. */
.ws-sort {
  display: inline-flex; align-items: baseline; gap: 4px; padding: 2px 6px 3px;
  margin-left: -6px;
  border: 0; border-radius: 4px; background: none; cursor: pointer;
  font-family: inherit; font-size: .62rem; font-weight: 650;
  letter-spacing: .05em; text-transform: uppercase; color: var(--faint);
  transition: background-color .15s ease, color .15s ease;
}
.ws-sort:hover { background: var(--inset); color: var(--muted); }
.ws-table th.on .ws-sort { color: var(--accent); }
.ws-sort-arrow { font-size: .7rem; line-height: 1; color: var(--accent); }
/* One alignment for the whole table: every heading starts exactly where its
   data starts.

   Widths set by what each column holds.

   Every column used to pick its own: joint left, condition centred, next due
   right, type left, due in right. Read across a row, nothing lined up with
   anything, and where a right-aligned column met a left-aligned one the two
   values ended up at opposite ends of a gap the width of both. A table is
   read across as well as down, and five alignments is five columns that
   happen to be adjacent rather than one table.

   Left for all of them: every column here holds a label, a name or a short
   value rather than magnitudes anybody adds up, and tabular figures keep the
   digits under each other within a column anyway. */
.ws-table th.j { width: 9%; padding-left: 0; }
.ws-table th.r { width: 28%; }
.ws-table th.c { width: 8%; }
.ws-table th.w { width: 20%; }
.ws-table th.d { width: 12%; }
.ws-table th.t { width: 10%; }
.ws-table th.o { width: 13%; padding-right: 0; }
.ws-table td {
  border-bottom: 1px solid var(--hair); padding: 9px 10px; font-size: .8rem;
}
.ws-table td.j {
  padding-left: 0; font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-weight: 500; box-shadow: inset 2px 0 0 0 transparent;
}
.ws-table td.r { color: var(--muted); overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; }

.ws-table td.w { display: table-cell; }
.ws-table td.w .ws-dot { margin-right: 7px; vertical-align: -1px; }
.ws-table td.d {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-size: .78rem; font-variant-numeric: tabular-nums;
}
.ws-table td.t { font-size: .76rem; color: var(--muted); }
.ws-table td.o { padding-right: 0; }
.ws-row { cursor: pointer; }
.ws-row:hover { background: var(--inset); }
.ws-row.on { background: var(--wash); }
.ws-row.on td.j { font-weight: 600; box-shadow: inset 2px 0 0 0 var(--accent); }
.ws-days {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .78rem;
  font-variant-numeric: tabular-nums; color: var(--faint);
}
.ws-days.near { color: var(--ink); }
.ws-days.over { color: #a32b23; font-weight: 600; }
.ws-days.ws-blank { font-family: inherit; }
.ws-group td { padding: 16px 0 7px; border-bottom: 1px solid var(--edge); }
.ws-group-rig { font-size: .79rem; font-weight: 620; }
.ws-group-note { font-size: .72rem; color: var(--faint); float: right; }

.ws-shelf { margin-bottom: 26px; }
.ws-shelf-head {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 16px; flex-wrap: wrap; padding-bottom: 10px;
  border-bottom: 1px solid var(--rule);
}
.ws-shelf-rig { font-size: .8rem; font-weight: 620; }
.ws-shelf-note { font-size: .72rem; color: var(--faint); }
/* The flange is drawn on a 54 by 72 viewBox and carries its own number, so
   the tile is sized to that shape rather than to a square -- squashed into
   36 by 36 the ring went oval and the number underneath it disappeared. */
.ws-shelf-body { display: flex; flex-wrap: wrap; gap: 2px; padding-top: 12px; }
.ws-jt {
  display: flex; align-items: center; justify-content: center; flex: none;
  padding: 2px; border: 1px solid transparent; border-radius: 7px;
  cursor: pointer;
}
.ws-jt:hover { background: var(--inset); }
.ws-jt.on { border-color: var(--accent); background: var(--wash); }
.ws-jt svg { display: block; width: 42px; height: 56px; }
.ws-jt .jt { line-height: 0; }

/* -- the rail ----------------------------------------------------------- */
.ws-summary { padding: 20px 24px 18px; border-bottom: 1px solid var(--line); }
.ws-summary-count { display: flex; align-items: baseline; gap: 9px; margin-top: 8px; }
.ws-summary-n {
  font-size: 1.6rem; font-weight: 650; letter-spacing: -.02em;
  font-variant-numeric: tabular-nums; line-height: 1.1;
}
.ws-summary-of { font-size: .82rem; color: var(--muted); }
.ws-summary-rows { padding: 4px 24px 18px; }
.ws-summary-row {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; padding: 9px 0; border-bottom: 1px solid var(--hair);
}
.ws-summary-k { font-size: .78rem; color: var(--muted); }
.ws-summary-v {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .86rem;
  font-weight: 600; font-variant-numeric: tabular-nums;
}
.ws-summary-note {
  padding: 0 24px 22px; font-size: .76rem; color: var(--muted); line-height: 1.55;
}
.ws-owed { padding: 2px 24px 16px; }
.ws-owed-row {
  display: flex; align-items: center; gap: 9px; padding: 7px 0;
  border-bottom: 1px solid var(--hair); cursor: pointer;
}
.ws-owed-k {
  font-size: .7rem; color: var(--muted); overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}

.ws-picked { padding: 18px 24px 15px; border-bottom: 1px solid var(--line); }
.ws-picked-top {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
}
.ws-picked-who { min-width: 0; }
.ws-picked-name { display: flex; align-items: center; gap: 10px; }
.ws-picked-joint {
  font-size: 1.24rem; font-weight: 650; letter-spacing: -.016em; line-height: 1.15;
}
.ws-picked-rig {
  font-size: .78rem; color: var(--muted); margin-top: 4px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.ws-picked-facts {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
  margin-top: 14px;
}
.ws-picked-fact { font-size: .8rem; margin-top: 3px; }

.ws-band {
  padding: 12px 24px 13px; border-left: 4px solid transparent;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line);
}
.ws-band-top { display: flex; align-items: center; gap: 9px; }
.ws-band-word { font-size: .88rem; font-weight: 650; }
.ws-band-means { font-size: .74rem; color: var(--muted); line-height: 1.45; margin-top: 3px; }
.ws-band-unfit { font-size: .74rem; font-weight: 620; color: #a32b23; line-height: 1.4; margin-top: 7px; }

/* Drawn on a 196 square viewBox and left at it. Stretched to the rail's
   width the lines slid off the ring they belong to. */
/* Variant D's switch is sized to its own words; here it sits above a column
   of rows and lines up with them, so it is given their width. */
/* `!important` because variant D sizes this row to its own words with an
   inline `width: fit-content`, and an inline style beats a rule. */
.ws-shape .nicegui-row {
  width: 100% !important; margin-left: 0 !important; margin-right: 0 !important;
}
.ws-shape .nicegui-row > div { flex: 1; text-align: center; }

/* The whole width, wrapping: variant D draws a note beside the flange when
   no record has been read, and in a 330px rail that note sat on top of it. */
.ws-shape {
  padding: 18px 20px 6px; display: flex; flex-wrap: wrap;
  justify-content: center; align-items: center; gap: 8px;
}
.ws-shape svg { display: block; flex: none; }
.ws-shape > div { min-width: 0; width: 100%; }
.ws-shape > div > div { justify-content: center; }
.ws-shape-tabs { padding: 2px 24px 16px; }

.ws-sheet { padding: 0 24px 6px; }
.ws-sheet-row {
  display: flex; align-items: baseline; justify-content: space-between;
  gap: 14px; padding: 8px 0; border-bottom: 1px solid var(--hair);
}
.ws-sheet-k { font-size: .72rem; color: var(--faint); }
.ws-sheet-v {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .79rem;
  font-weight: 560; font-variant-numeric: tabular-nums; text-align: right;
}
.ws-sheet-v.quiet { font-family: inherit; color: var(--faint); }
.ws-sheet-vs { display: flex; align-items: baseline; gap: 7px; }
.ws-sheet-note {
  font-size: .62rem; text-transform: uppercase; letter-spacing: .05em;
  color: var(--faint);
}

.ws-records { padding: 18px 24px 0; }
.ws-records-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.ws-records-n {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .72rem;
  color: var(--faint);
}
.ws-rec {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  width: 100%; padding: 8px 11px; margin-bottom: 6px; border: 1px solid var(--line);
  border-left: 3px solid var(--edge); border-radius: 7px; background: #fff;
  cursor: pointer;
}
.ws-rec:hover { background: var(--inset); }
.ws-rec-what { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.ws-rec-kind { font-size: .78rem; font-weight: 600; }
.ws-rec-who {
  font-size: .7rem; color: var(--muted); overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.ws-rec-when { display: flex; flex-direction: column; gap: 2px; align-items: flex-end; flex: none; }
.ws-rec-state { font-size: .68rem; font-weight: 600; }
.ws-rec-date {
  font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .7rem;
  color: var(--muted); font-variant-numeric: tabular-nums;
}
</style>
'''
