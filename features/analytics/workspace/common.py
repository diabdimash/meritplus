"""
The pieces every part of the page uses.

`_html` is the important one: NiceGUI wraps raw markup in a div of its own,
which is fatal inside a table and wrong inside a flex row, so everything here
that emits markup goes through it and the wrapper is told to disappear.
"""
import re
from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Sequence

from nicegui import ui

from features.analytics import questions, stages
from ui import palette


def _asof(state: dict) -> datetime:
    return datetime.now() + timedelta(days=int(state.get('ws_days') or 0))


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
    # A cell of the inventory grid: one state at one condition. Its hint
    # always said a click kept only those joints; until this it only drew a
    # chip saying so.
    cell = state.get('ws_cell')
    out = []
    for one in placed:
        if cell and (_state_word(one.joint) != cell[0]
                     or one.joint.condition != cell[1]):
            continue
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
                or state.get('ws_cell')
                or state.get('ws_unfit'))


def on_screen(state: dict):
    """
    What the card is showing, for the export: the rigs with only the joints
    every filter leaves, the records about those joints, and what the
    narrowing was, in words, for the workbook's first sheet.

    From `_shown`, the one place the card decides what is showing. The
    export read a second set of filters nothing had set since the page was
    rebuilt, and held every joint ever read under a note saying it held
    exactly what the page showed.
    """
    asof = _asof(state)
    rigs = _rigs_shown(state)
    shown = _shown(state, _read(state, asof), asof) if rigs else []
    kept = {one.joint.riser_id for one in shown}
    narrowed = [replace(rig, joints=[j for j in rig.joints
                                     if j.riser_id in kept])
                for rig in rigs]
    records = [one for one in state.get('records') or []
               if one.riser_id in kept]
    return narrowed, records, _narrowing_words(state, asof)


def _narrowing_words(state: dict, asof: datetime) -> dict:
    from features.analytics.workspace.strip import _job_words
    said = {}
    if state.get('ws_job'):
        said['What is owed'] = _job_words(state['ws_job'])
    if state.get('ws_condition') is not None:
        grade = state['ws_condition']
        said['Condition'] = questions.condition_words(grade) or str(grade)
    if state.get('ws_cell'):
        kept, grade = state['ws_cell']
        said['Inventory'] = (f'{kept}, '
                             f'{questions.condition_words(grade) or grade}')
    if state.get('ws_month') is not None:
        month = state['ws_month']
        if month == -1:
            said['Due'] = 'overdue'
        else:
            # The inverse of _month_index.
            year, at = divmod(asof.month - 1 + month, 12)
            said['Due'] = datetime(asof.year + year, at + 1, 1).strftime(
                '%B %Y')
    if state.get('ws_within') is not None:
        said['Due within'] = f'{state["ws_within"]} days'
    if state.get('ws_only') is not None:
        said["Merit's figure"] = state.get('ws_only_words') or 'chosen'
    if state.get('ws_unfit'):
        said['Fit to return'] = 'only joints not fit to return'
    if state.get('ws_days'):
        said['As at'] = asof.strftime('%d %b %Y')
    said['Soon means'] = f'within {_soon(state)} days'
    return said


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


def _again(state: dict, **patch):
    """Change one thing and redraw. Every control on the page goes through it."""
    state.update(patch)
    redraw = state.get('redraw')
    if callable(redraw):
        redraw()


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


NOTHING = 'settled'


def _state_word(joint) -> str:
    """
    Active or preserved, which is what Merit's matrix splits on.

    Read off the joint's own lifecycle state rather than invented, and
    anything Merit has not said falls to Active -- a joint in the fleet is in
    service unless it has been taken out of it.
    """
    name = str(getattr(joint, 'state_name', '') or '').strip()
    return name.title() if name else 'Active'


KEY_CHAR, KEY_CAP = 6.6, 11.5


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


def _long(when: datetime) -> str:
    return when.strftime('%d %b %Y')


def _month_start(asof: datetime, index: int) -> datetime:
    month = asof.month - 1 + index
    return datetime(asof.year + month // 12, month % 12 + 1, 1)


FAR = datetime.max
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


def _name_of(one) -> str:
    """
    What a joint is called, in full.

    `Placed.label` is Merit's own, so a joint numbered PAR-100 reads as
    PAR-100 rather than as 100 -- three rigs in this fleet number their
    joints from one, and the prefix is the only thing telling them apart.
    """
    return str(getattr(one, 'label', '')
               or getattr(one.joint, 'joint_number', '') or '?')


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


