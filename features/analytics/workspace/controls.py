"""
Everything that changes what is asked for or what is shown.

Two kinds, and the difference matters: the rig picker and Merit's filters
change the question put to Merit and take effect on the next read; the
condition chips and the horizon field narrow what is already on screen.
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
from features.analytics import (merit, palette, questions, reconcile, stages,
                                todo, workflow)
from features.analytics.joint_icon import (AUX_LINES, big_flange, flange, ring)
from features.analytics.record_view import show_record
from features.analytics.riser_facts import (buoyant, date, fetch_assessment,
                                            is_pup, learn_shape)
from features.analytics.workspace.common import (_again, _any_filter,
    _caret, _chosen, _grade_face, _html, _rigs_shown, _roster, _soon)


SOON_MIN, SOON_MAX = 1, 365


def _head(state: dict, placed):
    """
    One row: what was read on the left, what reads it on the right.

    It carried a heading until the page had three of them -- the shell's own
    title, an eyebrow repeating its first word, and an h1 rephrasing its
    subtitle -- and a second row beneath it saying what had been read. Neither
    filled its row, so the card opened with two thin bands and a title nobody
    needed. The shell names the page; this states the reading and offers the
    controls that change it, on the one line.

    The expanded Merit filters wrap underneath rather than sit in the row:
    .ws-merit is flex-basis 100% and this row wraps.
    """
    with ui.element('div').classes('ws-head'):
        with ui.element('div').classes('ws-head-left'):
            if state.get('rigs'):
                _read_words(state, placed)
            else:
                ui.label('No rigs read yet').classes('ws-source-words')
        with ui.element('div').classes('ws-head-right'):
            _rig_picker(state)
            _export_button(state)
            _html('<button class="ws-btn go" type="button">Read</button>').on(
                'click', lambda: _read_now(state))
        if state.get('rigs') and state.get('ws_merit'):
            _merit_filters(state)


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


def _read_words(state: dict, placed):
    """
    Where the numbers came from, and what was asked of Merit.

    Drawn into the head's left side rather than a band of its own. It was a
    row to itself, carrying one short sentence across the full width of the
    card while the row above it carried three buttons and nothing else.
    """
    live = len(_rigs_shown(state))
    open_now = bool(state.get('ws_merit'))
    said = merit.narrowed(_asked(state))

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


