"""
The inspection form: what an inspector recorded, drawn as a page.

Lifted out of the analytics record window because a second tool needs it.
Gap Analysis finds the joints whose condition moved and then has nothing to
show for it beyond two grades; this is the rest of the answer, and a feature
cannot import another feature to get at it.

A tab per end -- box, main tube, pin -- because that is the order an
inspector walks a joint, and one card per sub-component that opens to show
everything Merit recorded about it: the grade, the notes, the photographs,
surface finish by zone, dimensional readings, seal depths.

`CSS` dresses the whole record window and not only this half of it: the
frame around it and the assessment page share the same rules, and splitting
three hundred and eighty lines of stylesheet by eye is how a page ends up
half-dressed. Both callers add the same one.

Nothing here knows which tool it is drawing for.
"""

import html
import re
from dataclasses import dataclass
from typing import Dict, Optional

from nicegui import ui

from core import session
from core.api_client import MeritAPIClient
from core.logger import logger
from domain import catalog
from domain.comparison import is_skipped, plain
from domain.model import Inspection, InspectionType
from ui import palette
from ui import photos
from ui.photos import photo_gallery, photo_route
from ui.tasks import step_task

#: The condition ramp, by grade. 1 to 5; nought is not on the ramp because
#: Access Not Permitted is the absence of a reading rather than the mild end
#: of one.
CONDITION_COLOURS = {grade: palette.condition(grade)
                     for grade in (1, 2, 3, 4, 5)}


def photo_api():
    """
    A client for fetching photographs, or None where there is no session.

    Built in the page's own context, because the strips fetch in background
    tasks which have no request to read a session out of.
    """
    photo_route()
    try:
        return MeritAPIClient(session.get_auth())
    except Exception as exc:                              # noqa: BLE001
        logger.error(f"No session for photographs: {exc}")
        return None


def condition_words(code: Optional[int]) -> str:
    """
    Damage severity, in words somebody can read.

    Merit calls the best grade NONE, meaning no damage found. Title-cased
    that becomes "None", which on a page of dates and numbers reads as a
    missing value -- so the one grade that is good news looked like absent
    data. It is spelled out instead.

    Reads the RiserStatus catalogue rather than the Condition one, which is
    deliberate and was so before this moved: the two scales run in parallel
    and it is RiserStatus that carries the single words.
    """
    if code is None:
        return ''
    if code == 1:
        return 'No damage'
    name = catalog.riser_status_name(code)
    return name.title() if name else ''


#: Grades loud enough to be filled rather than underlined. ui/theme.py
#: allows a status colour only where a state genuinely needs
#: distinguishing, and four and five are the two that do.
LOUD_GRADES = (4, 5)


def grade_rules() -> str:
    """One CSS rule per grade, so no colour is written into a style string."""
    out = []
    for grade, tint in sorted(CONDITION_COLOURS.items()):
        if grade in LOUD_GRADES:
            out.append(f'.gr.g{grade} {{ background: {tint};'
                       f' border: 1px solid {tint}; color: #fff; }}')
        else:
            out.append(f'.gr.g{grade} {{ background: var(--rec-inset);'
                       f' border: 1px solid var(--border);'
                       f' border-bottom: 2px solid {tint}; color: {tint}; }}')
    return '\n'.join(out)


#: How far along a record is, and how loudly to say so. Confirmed is the
#: one that is good news, so it borrows the bottom of the condition ramp
#: rather than being left the colour of everything else.
RECORD_STATE = {
    'CONFIRMED': ('Confirmed', 1),
    'PENDING': ('Pending', 3),
    'DRAFT': ('Draft', 3),
    'NEW': ('New', 3),
    'REJECTED': ('Rejected', 5),
}


def state_words(said: str):
    """A record's state, in words and in a colour."""
    name, grade = RECORD_STATE.get(str(said or '').upper(),
                                   (str(said or '').title(), None))
    tint = CONDITION_COLOURS.get(grade) if grade else palette.FAINT
    return name, tint or palette.FAINT


def is_annual(kind) -> bool:
    """
    Whether an inspection reads its own way.

    A major and an ad hoc record the same things in the same shape, and so
    does anything Merit adds later, so the test is "is it an annual" rather
    than a list of the kinds that happen to exist today.
    """
    return InspectionType.of(str(kind or '')) == InspectionType.ANNUAL


def grade_chip_html(grade, big: bool = False) -> str:
    """A grade as markup, for the places built as one piece."""
    size = ' gr-big' if big else ''
    if grade in (None, 0) or grade is False:
        return f'<span class="gr gr-absent{size}">-</span>'
    return f'<span class="gr g{grade}{size}">{html.escape(str(grade))}</span>'


def grade_chip(grade, big: bool = False):
    """
    A grade, filled at 4 and 5 and ruled below that.

    Every colour is in the stylesheet: this only picks the class. The version
    before wrote the hex into a style string at each of nine call sites.
    """
    size = ' gr-big' if big else ''
    if grade in (None, 0) or grade is False:
        ui.label('-').classes(f'gr gr-absent{size}')
        return
    ui.label(str(grade)).classes(f'gr g{grade}{size}')

END_TABS = (
    ('Box end', ('Box-End', 'Box')),
    ('Main tube', ('Main Tube', 'Main-Tube')),
    ('Pin end', ('Pin-End', 'Pin')),
)

FIELD_WORDS = {
    'preRepair': 'Wall conditions, before repair',
    'preRepairSurfaceFinish': 'Surface finish, before repair',
    'postRepairSurfaceFinish': 'Surface finish, after repair',
    'preRepairReading': 'Dimensions, before repair',
    'postRepairReading': 'Dimensions, after repair',
    'postRemovedReading': 'Dimensions, seal sub removed',
    'preRepairThreadCondition': 'Thread condition',
    'preRepairBallCamCondition': 'Ball cam condition',
    'preRepairCamRing': 'Cam ring',
    'preRepairLockingDogProfile': 'Locking dog profile',
    'preRepairMudSealCondition': 'Mud seal condition',
    'preRepairSecondaryLatch': 'Secondary latch',
    'preRepairAlignmentKey': 'Alignment key',
    'postRepairCondition': 'Condition after repair',
    'liftingToolProfile': 'Lifting tool profile',
    'liftingToolId': 'Lifting tool bore',
    'throughBoreId': 'Through bore',
    'sealGrooveDepth': 'Seal groove depth',
    'innerSealDepth': 'Inner seal depth',
    'innerSealWidth': 'Inner seal width',
    'innerThirdSeal1': 'Inner third seal 1',
    'innerThirdSeal2': 'Inner third seal 2',
    'outerSealDepth': 'Outer seal depth',
    'outerSealWidth': 'Outer seal width',
    'outerThirdSeal1': 'Outer third seal 1',
    'outerThirdSeal2': 'Outer third seal 2',
    'wallThickness': 'Wall thickness',
    'repairPerformed': 'Repair performed',
    'repairNotes': 'Repair notes',
    'sealChanged': 'Seal changed',
    'sealChangedDate': 'Seal changed on',
    'sealPartNumber': 'Seal part number',
    'sealSubRemoved': 'Seal sub removed',
    # A manual NDT test that either passes or fails. The code is kept
    # beside the words because LP is what it is called on the rig and in
    # Merit, and dropping it would make this row hard to tie back.
    'lP': 'Manual NDT (LP)',
    # Merit's own row keys inside a reading, which read as code otherwise.
    'degree0': 'At 0 deg',
    'degree90': 'At 90 deg',
    'pitting': 'Pitting',
    'scoring': 'Scoring',
    'nosePinOD': 'Nose pin OD',
    'surface': 'Surface',
}


def _words_for(key: str) -> str:
    if key in FIELD_WORDS:
        return FIELD_WORDS[key]
    spaced = re.sub(r'(?<!^)(?=[A-Z])', ' ', key).replace('_', ' ')
    return spaced[:1].upper() + spaced[1:].lower()


def inspection_page(held, api, side: str = '', plan=None, twins=None,
                    pair_said=('earlier', 'this visit'),
                    strip_into=None, open_at=None):
    """
    What the inspector recorded, one end at a time, in as much depth as asked.

    Three problems with what this was. The bar across the top repeated the
    dialog header word for word. Everything sat in one column, so twenty
    sub-components and their notes ran together and finding the choke line
    meant reading past the buoyancy module. And every measurement -- surface
    finish by zone, dimensions at nought and ninety, seal depths -- was thrown
    away at parse time and never shown at all.

    So: a summary of the inspection rather than a repeat of its header; a tab
    per end, because that is the order an inspector walks it; and one card per
    sub-component that opens to show everything Merit recorded about it.
    """

    # Welds and NDT are not shown at all. They are graded from scan
    # results rather than from what an inspector can see, so in a visual
    # form they are rows nobody reads -- and the comparison beside this one
    # has been dropping them since it was asked to. One rule, in
    # domain/comparison.py, so the two cannot disagree about what a joint
    # is made of.
    parts_shown = [one for one in held.sub_components
                   if not is_skipped(one.name)]
    if not parts_shown:
        with ui.element('div').classes('rec-body w-full'):
            with ui.element('div').style('padding: 34px 40px;'):
                ui.label('Nothing was recorded on this inspection.').style(
                    'font-size: .84rem; color: var(--text-muted);')
        return

    by_end = {}
    for part in parts_shown:
        by_end.setdefault(part.component or 'Other', []).append(part)

    made = []
    for title, keys in END_TABS:
        parts = [p for key in keys for p in by_end.get(key, [])]
        if parts or (plan and title in plan):
            made.append((title, parts))
    spare = [p for end, parts in by_end.items() for p in parts
             if not any(end in keys for _t, keys in END_TABS)]
    if spare or (plan and 'Other' in plan):
        made.append(('Other', spare))
    if plan:
        # Paired: both panes draw the same tabs in the same order, whether
        # or not this half of the pair has anything under one of them. A
        # tab on one side and not the other is a pane that cannot be
        # followed.
        held_tabs = dict(made)
        made = [(title, held_tabs.get(title, [])) for title in plan]
    if not made:
        return

    # Tabs drawn here rather than with Quasar's tab panels. A q-tab-panels
    # inside a scroll area sizes itself to nothing without an explicit height,
    # so every panel measured nought by nought and the whole form -- three
    # ends, every component, every reading -- was on the page and invisible.
    # An annual is the one that reads its own way. A major and an ad hoc
    # record the same things in the same shape, and so does anything Merit
    # adds later, so the test is "not an annual" rather than a list of the
    # kinds that happen to exist today.
    major = not is_annual(held.type)
    first = _tab_for(made, open_at)
    held_tab = {'end': first}
    # Into the caller's block where it has one, so a pair's dates and
    # ends stick to the top of the scroller as one piece rather than as
    # three rows arriving and leaving at three different moments.
    if strip_into is not None:
        with strip_into:
            strip = ui.element('div').classes('rec-tabs w-full')
    else:
        strip = ui.element('div').classes('rec-tabs w-full')
    body = ui.element('div').classes('rec-body w-full')
    if side:
        # Marked so the browser half can pass one pane's scroll to the
        # other. Only in a pair: a single form has nothing to keep up with.
        body.props(f'data-rec-side={side}')

    def show(name: str):
        held_tab['end'] = name
        strip.clear()
        with strip:
            for title, parts in made:
                _end_tab(title, parts, title == name, show)
        body.clear()
        with body:
            here = dict(made)[name]
            wanted = (plan or {}).get(name)
            if wanted:
                # In the order the pair agreed, not worst-first. Sorted by
                # grade, the two panes started on different parts and every
                # card below sat against a different one -- which is the
                # whole of what a comparison is for.
                found = {plain(one.name): one for one in here}
                for index, (key, shown) in enumerate(wanted):
                    part = found.get(key)
                    if part is None:
                        _absent_card(shown, index)
                    else:
                        _component_card(
                            part, api, major, index,
                            twin=(twins or {}).get(
                                (plain(part.component), key)),
                            side=side, pair_said=pair_said)
            else:
                for part in sorted(here, key=lambda p: -(p.grade or 0)):
                    _component_card(part, api, major)
        ui.run_javascript('RecStrips.sweep()')
        if open_at and name == first:
            _scroll_to_part(open_at, dict(made)[name], side)
        if plan:
            # Watch first: switching an end replaces every card, so the
            # ones the observer held are gone.
            ui.run_javascript('RecPair.watch(); RecPair.level();')

    show(first)


def end_slug(title: str) -> str:
    """A tab's name as an attribute value: no spaces for props to trip on."""
    return re.sub(r'[^a-z0-9]+', '-', str(title or '').lower()).strip('-')


#: Which tab an end of the riser is drawn on.
_END_TAB = {'box': 'Box end', 'pin': 'Pin end', 'maintube': 'Main tube'}


def _tab_for(made, open_at) -> str:
    """
    Which end to open on.

    The first tab unless somebody named a part, which the drawing does: a
    click on the choke line is a click on one specific choke line, and
    opening the box end because it is first showed a different part with a
    different grade.

    Where the end was named, that end. Where it was not -- the drawing's
    "worst" view does not name one -- the end where the part is worst,
    which is the reading the drawing was showing.
    """
    if not made:
        return ''
    want, end = (open_at or ('', ''))
    if not want:
        return made[0][0]
    key = plain(want)
    hits = [(title, one) for title, parts in made for one in parts
            if plain(one.name) == key]
    if not hits:
        return made[0][0]
    wanted_tab = _END_TAB.get(plain(end))
    for title, _one in hits:
        if title == wanted_tab:
            return title
    return max(hits, key=lambda pair: pair[1].grade or 0)[0]


def _scroll_to_part(open_at, parts, side: str):
    """
    Bring the part somebody clicked into view, once it has been drawn.

    On a timer, because the dialog is still being put on the page when this
    returns and scrolling to an element that is not there yet scrolls
    nothing. The id is worked out here rather than by the caller: this is
    the code that drew the card, so it is the only place that knows which
    end and which side the card ended up on.
    """
    want = plain((open_at or ('', ''))[0])
    found = next((one for one in parts if plain(one.name) == want), None)
    if found is None:
        return
    anchor = part_anchor(found.name, found.component, side)
    ui.run_javascript(
        'setTimeout(function () {'
        f'  var found = document.getElementById({anchor!r});'
        '  if (!found) { return; }'
        "  found.scrollIntoView({block: 'start', behavior: 'smooth'});"
        "  found.classList.add('rec-part-came-for');"
        '  setTimeout(function () {'
        "    found.classList.remove('rec-part-came-for');"
        '  }, 2400);'
        '}, 260);')


def _end_tab(title: str, parts, on: bool, pick):
    """One end of the riser, carrying the worst grade recorded on it."""
    worst = max((p.grade or 0) for p in parts) if parts else 0
    # Named in an attribute rather than left to be read off the label: the
    # label carries the worst grade beside the words, so matching on its
    # text would have the paired panes hunting for "Box end 4".
    tab = ui.element('div').classes(f'rec-tab{" on" if on else ""}')         .props(f'data-rec-end={end_slug(title)}')
    with tab:
        ui.label(title)
        grade_chip(worst)
    tab.on('click', lambda _e, name=title: pick(name))


AFTER_REPAIR = ('postRepairReading', 'postRepairSurfaceFinish',
                'postRepairCondition', 'postRemovedReading', 'repairNotes')


def _was_repaired(part) -> bool:
    return bool(part.recorded.get('repairPerformed'))


def _worth_showing(value) -> bool:
    """
    Whether a recorded value says anything.

    Merit fills an unused block with zeros and nulls rather than leaving it
    out, so "has a value" and "has something to say" are different questions.
    A bore reading of 0.000 across every zone is the first, not the second.
    """
    if isinstance(value, dict):
        # A grade, which Merit wraps as {"id": ...}. Nought is a grade here,
        # not an absence: it means the inspector could not get to it, which is
        # a finding about the joint. Judged on whether Merit put anything in
        # the wrapper at all, so {"id": null} is still nothing.
        if set(value) == {'id'}:
            return value['id'] is not None and str(value['id']).strip() != ''
        return any(_worth_showing(v) for v in value.values())
    if isinstance(value, list):
        return any(_worth_showing(v) for v in value)
    if value in (None, '', False):
        return False
    text = str(value).strip()
    if not text:
        return False
    try:
        return float(text) != 0.0
    except ValueError:
        return True


def _shown_readings(part) -> dict:
    """
    Every reading on one component that is worth putting on the page.

    Two things are dropped: anything empty, and -- when no repair was done --
    the whole "after repair" family, which Merit sends as zeros regardless.
    """
    keep = {}
    repaired = _was_repaired(part)
    for key, value in (part.recorded or {}).items():
        if key in ('repairPerformed',):
            continue
        if not repaired and key in AFTER_REPAIR:
            continue
        if _worth_showing(value):
            keep[key] = value
    return keep


def _has_anything(part) -> bool:
    """
    Whether a component was inspected at all.

    Merit lists every component a joint could have, so a report carries
    entries like NDT with no grade, no note, no photograph and no reading.
    An empty row is not a finding, and printing one is how a form ends up
    looking padded.
    """
    return bool(part.was_graded or (part.notes or '').strip()
                or part.photographs or _shown_readings(part))


def worst_of(held):
    """The worst grade on the inspection, and what carries it."""
    graded = [p for p in held.sub_components if p.was_graded]
    if not graded:
        return None, []
    worst = max((p.grade or 0) for p in graded)
    if not worst:
        return None, []
    return worst, [p for p in graded if (p.grade or 0) == worst]


MEASURE_TABLES = (
    ('Seal dimensions, inches', ('Inner seal', 'Outer seal'),
     ('Depth', 'Width'),
     {'Inner seal': {'Depth': 'innerSealDepth', 'Width': 'innerSealWidth'},
      'Outer seal': {'Depth': 'outerSealDepth', 'Width': 'outerSealWidth'}}),
    ('Third seal, inches', ('Inner', 'Outer'), ('Reading 1', 'Reading 2'),
     {'Inner': {'Reading 1': 'innerThirdSeal1',
                'Reading 2': 'innerThirdSeal2'},
      'Outer': {'Reading 1': 'outerThirdSeal1',
                'Reading 2': 'outerThirdSeal2'}}),
)

SEAL_GROOVE = (
    ('Primary', 'innerSealDepth', 'innerSealWidth'),
    ('Secondary', 'outerSealDepth', 'outerSealWidth'),
    ('Tertiary 1', 'innerThirdSeal1', 'outerThirdSeal1'),
    ('Tertiary 2', 'innerThirdSeal2', 'outerThirdSeal2'),
)

BLOCK_ORDER = {
    False: ('preRepair', 'preRepairSurfaceFinish', 'preRepairReading'),
    True: ('preRepairSurfaceFinish', 'preRepairReading', 'preRepair'),
}


def _in_order(keys, major: bool):
    """The reading blocks, in the order this kind of inspection reads them."""
    wanted = BLOCK_ORDER[bool(major)]
    ranked = sorted(keys, key=lambda k: (wanted.index(k) if k in wanted
                                         else len(wanted)))
    return ranked


SPLIT_MATRICES = ('preRepairSurfaceFinish', 'postRepairSurfaceFinish')

MAJOR_WORDS = {
    'preRepairReading': 'Wall ID Dimensions',
    'pitting': 'Seal groove',
    'scoring': 'Through bore',
}


def _field_words(key: str, major: bool = False) -> str:
    """What to call one of Merit's fields, given which job this was."""
    if major and key in MAJOR_WORDS:
        return MAJOR_WORDS[key]
    return _words_for(key)


def part_anchor(name, component='', side='') -> str:
    """
    A name a component's section can be reached by.

    So the drawing can open a record at the part somebody clicked rather
    than at the top of a page of eight of them.

    The end is part of the name. A riser carries a choke line at the box
    end and a choke line at the pin end, and on the name alone the two
    shared an id -- so a click on one of them scrolled to the other. The
    side is in it too, because in a pair both columns draw the same part
    and `getElementById` answers with whichever came first.
    """
    bits = [one for one in (component, name, side) if one]
    plain = re.sub(r'[^a-z0-9]+', '-',
                   ' '.join(str(one) for one in bits).lower()).strip('-')
    return f'rec-part-{plain or "unnamed"}'


def _absent_card(shown: str, index: int):
    """
    A part this inspection does not carry, where the other one does.

    Drawn rather than skipped: the two panes have to hold the same rows in
    the same order, and a gap on one side is itself the finding -- this
    visit did not record a part the last one did.
    """
    with ui.element('section').classes('rec-part rec-absent w-full').props(
            f'data-rec-card={index}'):
        ui.html(f'<div class="rec-part-head">'
                f'{grade_chip_html(None, big=True)}'
                f'<h2 class="rec-part-name">{html.escape(shown or "")}</h2>'
                '<span class="rec-word">Not recorded on this inspection'
                '</span></div>').classes('w-full')


def _component_card(part, api, major: bool = False, index=None,
                    twin=None, side: str = '',
                    pair_said=('earlier', 'this visit')):
    """
    One sub-component, laid out as a page of a report.

    The photographs come first. They are the evidence for the grade in the
    heading, and they used to sit underneath four tables of readings where
    nobody scrolled to them. Then the inspector's note, then the numbers.
    """
    measured = _shown_readings(part)
    tint = (CONDITION_COLOURS.get(part.grade, palette.FAINT)
            if part.was_graded and part.grade else palette.CONDITION_UNKNOWN)

    card = ui.element('section').classes('rec-part w-full').props(
        f'id="{part_anchor(part.name, part.component, side)}"')
    if index is not None:
        card.props(f'data-rec-card={index}')
    with card:
        # Emitted whole. `ui.html` wraps whatever it is given in a div of
        # its own, and a block-level div between the flex row and the
        # heading took a line to itself, dropping the condition word onto
        # the next one.
        word = (condition_words(part.grade) or 'Access not permitted'
                if part.was_graded else '')
        ui.html(
            f'<div class="rec-part-head">'
            f'{grade_chip_html(part.grade if part.was_graded else None, big=True)}'
            f'<h2 class="rec-part-name">{html.escape(part.name or "")}</h2>'
            + (f'<span class="rec-word" style="color:{tint}">'
               f'{html.escape(word)}</span>' if word else '')
            + '</div>').classes('w-full')

        if part.photographs and api is not None:
            holder = ui.element('div').classes('w-full')
            step_task(_fill_gallery(holder, part, api, twin, side,
                                    pair_said))

        if part.notes:
            ui.label(part.notes.strip()).classes('rec-notes')

        _component_readings(part, measured, major)


def _component_readings(part, measured, major: bool = False):
    """Every reading, one table under another, in the order they were taken."""
    if not measured:
        return

    matrices = {k: v for k, v in measured.items() if _is_matrix(v)}
    rows = {k: v for k, v in measured.items()
            if not _is_matrix(v) and isinstance(v, dict)}
    plain = {k: v for k, v in measured.items() if not isinstance(v, dict)}

    repaired = _was_repaired(part)

    # One pass over both shapes, in one order. Drawn as two loops -- every
    # matrix, then every single row -- the order was decided by which shape
    # Merit happened to store a block in, so the wall could never come before
    # the surface finish found on it however BLOCK_ORDER was written.
    blocks = {**matrices, **rows}
    for key in _in_order(blocks, major):
        value = blocks[key]
        if key in rows:
            _one_row(_reading_title(key, repaired, major), value)
        # Split where a major asks for it, and wherever the rows were graded
        # over different zones -- merging those puts every value under a zone
        # it was not measured in, whichever job it was.
        elif (major and key in SPLIT_MATRICES) or _ragged(value):
            _split_matrix(value, major)
        else:
            _matrix(_reading_title(key, repaired, major), value)
    used = _seal_groove(plain) if major else _measure_tables(plain)
    left = {k: v for k, v in plain.items() if k not in used}
    if left:
        _plain_fields(left)


def _ragged(data: dict) -> bool:
    """
    Whether the rows of a matrix are measured over different columns.

    Two rows graded over A, B, C1, C2 and A, B1, B2, C are not two rows of one
    table. Merged, every value lands under a column it was not measured in and
    the table gains three empty ones.
    """
    seen = [tuple(row) for row in data.values() if isinstance(row, dict)]
    return len(set(seen)) > 1


def _split_matrix(data: dict, major: bool = False):
    """One table per row, each over its own columns."""
    for name, row in data.items():
        if not isinstance(row, dict):
            continue
        columns = [key for key in row if _has_value(row.get(key))]
        if not columns:
            continue
        _table(_field_words(name, major), 'Zone', columns,
               [('Surface finish', [_cell_value(row.get(c)) for c in columns])])


def _measure_tables(plain: dict) -> set:
    """
    The seal readings as an annual records them, in Merit's own words.

    Returns the fields it used, so anything left over is still shown rather
    than quietly dropped for not being on the list.
    """
    used = set()
    for title, row_names, columns, layout in MEASURE_TABLES:
        rows = [name for name in row_names
                if any(layout[name].get(c) in plain for c in columns)]
        if not rows:
            continue
        body = []
        for name in rows:
            values = []
            for column in columns:
                field = layout[name].get(column)
                used.add(field)
                values.append(plain.get(field))
            body.append((name, values))
        _table(title, 'Seal', columns, body, pad=False)
    return used


def _seal_groove(plain: dict) -> set:
    """
    Every seal groove on the connector, in one table.

    Returns the fields it used, so anything Merit sends that is not a groove
    is still shown rather than quietly dropped for not being on the list.
    """
    used = set()
    body = []
    for name, at_0, at_90 in SEAL_GROOVE:
        used.update((at_0, at_90))
        if _has_value(plain.get(at_0)) or _has_value(plain.get(at_90)):
            body.append((name, [plain.get(at_0), plain.get(at_90)]))
    if body:
        _table('Seal groove ID, inches', 'Groove',
               ['At 0 deg', 'At 90 deg'], body, pad=False)
    return used


async def _fill_gallery(holder, part, api, twin=None, side: str = '',
                        pair_said=('earlier', 'this visit')):
    """Photographs arrive after the window, so the window never waits."""
    try:
        with holder:
            holder.clear()
            await photo_gallery(part, api, twin=twin, side=side,
                                said=pair_said)
    except Exception as exc:
        logger.error(f"Could not show photographs: {exc}")


def _cell_value(value):
    """A grade object, a reading, or nothing."""
    if isinstance(value, dict):
        held = value.get('id')
        return None if isinstance(held, dict) else held
    return value


def _has_value(value) -> bool:
    if value is None or value == '' or value is False:
        return value is False
    if isinstance(value, dict):
        return any(_has_value(v) for v in value.values())
    if isinstance(value, list):
        return bool(value)
    return True


def _is_matrix(value) -> bool:
    return (isinstance(value, dict)
            and any(isinstance(v, dict) and
                    any(not isinstance(x, dict) or 'id' in x
                        for x in v.values())
                    for v in value.values())
            and all(isinstance(v, dict) for v in value.values())
            and any(len(v) > 1 for v in value.values() if isinstance(v, dict)))


ZONE_COLUMNS = 4


PASS_FAIL = {'lP': ('Passed', 'Failed')}

FAILED = ('Failed',)


def _plain_words(key: str, value) -> str:
    if isinstance(value, bool):
        passed, failed = PASS_FAIL.get(key, ('Yes', 'No'))
        return passed if value else failed
    return str(value)


def _reading_title(key: str, repaired: bool, major: bool = False) -> str:
    """
    What to head a block of readings with.

    Merit names every field "pre repair", so a joint that was never repaired
    still had "Dimensions, before repair" over the only dimensions there are.
    The qualifier only tells you anything when there is a second set to tell
    it apart from.
    """
    words = _field_words(key, major)
    if not repaired and words.endswith(', before repair'):
        return words[:-len(', before repair')]
    return words


def _matrix(title: str, data: dict):
    """A grid of readings: rows are what was measured, columns are the zones."""
    rows = {k: v for k, v in data.items() if isinstance(v, dict)}
    columns = []
    for row in rows.values():
        for key in row:
            if key not in columns:
                columns.append(key)
    if not columns:
        return
    _table(title, 'Zone', columns,
           [(_words_for(name), [_cell_value(row.get(c)) for c in columns])
            for name, row in rows.items()])


def _one_row(title: str, data: dict):
    """A single line of readings, zone by zone."""
    columns = [k for k in data if _has_value(data.get(k))]
    if not columns:
        return
    _table(title, 'Zone', columns,
           [('Wall', [_cell_value(data.get(c)) for c in columns])])


def _table(title: str, corner: str, columns, rows, pad: bool = True):
    """
    One block of readings, ruled the way the design rules them.

    Emitted as one piece of markup rather than as nested `ui.element` calls.
    A table is the one structure where that matters: NiceGUI wraps each child
    in a div of its own, and a div between a `tr` and its `td` is markup the
    browser throws away, taking the row with it.
    """
    columns = list(columns)
    if pad:
        while len(columns) < ZONE_COLUMNS:
            columns.append('')

    head = ''.join(f'<th>{html.escape(str(c))}</th>' for c in columns)
    body = []
    for name, values in rows:
        values = list(values)
        if pad:
            while len(values) < len(columns):
                values.append(None)
        cells = ''.join(f'<td>{_reading_html(v)}</td>' for v in values)
        body.append(f'<tr><td>{html.escape(str(name))}</td>{cells}</tr>')

    ui.html(
        f'<div class="rec-block">'
        f'<p class="rec-block-title">{html.escape(title)}</p>'
        f'<table class="rec-table">'
        f'<thead><tr><th>{html.escape(corner)}</th>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>').classes('w-full')


def _plain_fields(fields: dict):
    """Whatever is left: a test that passed, a part number, a date."""
    _table('Also recorded', 'Reading', ['Value'],
           [(_words_for(key), [_plain_words(key, value)])
            for key, value in fields.items()], pad=False)


def _reading_html(value) -> str:
    """
    A grade shows as its badge; a dimension shows as a number.

    Merit puts both in the same shape, so which it is has to be judged from
    the value: a single digit inside the condition scale is a grade, anything
    else is a reading.
    """
    if value in (None, ''):
        return '<span class="rec-absent">-</span>'
    text = str(value)
    if (text.isdigit() and len(text) == 1
            and int(text) in CONDITION_COLOURS):
        return f'<span class="gr g{int(text)}">{text}</span>'
    if text in FAILED:
        return f'<span class="rec-fail">{html.escape(text)}</span>'
    return f'<span class="rec-reading">{html.escape(text)}</span>'

_RECORD_STYLE = """
<style>
.rec {
  --rec-hair:    #f1f3f5;   /* between table rows */
  --rec-rule:    #eef0f3;   /* between components */
  --rec-edge:    #cfd4da;   /* table head, buttons */
  --rec-inset:   #fafbfc;   /* badge and photo grounds */
  --rec-prose:   #3d4753;   /* the inspector's own words */
  --rec-absent:  #c3c9d1;   /* a zone with no reading */
  --rec-deep:    #16283f;   /* the accent, pressed */
  /* One step between the three lines of the header, so the eyebrow, the
     joint number and the overall condition are evenly spaced. They were 9px
     and 16px, which is the design's two separate numbers rather than one
     rhythm, and the middle line looked pushed towards the top one. */
  --rec-step:    12px;
}

/* Quasar styles h1 and h2 as display type: its h2 carries a 60px line
   height and its h1 more still. Setting a font-size on a heading and no line
   height leaves that inherited, so "Choke Line" sat in a box sixty pixels
   tall and the header's lines were pushed apart by an invisible one. Reset
   here, then set deliberately below. */
/* `:where()` carries no specificity at all, so this is a floor that any
   class below can stand on. Written as `.rec h1` it was a class plus an
   element -- which outranks a bare class -- and this reset beat the very
   rules it was meant to clear the way for: the title rendered at weight 400
   instead of 650 and lost its top margin. */
:where(.rec) :where(h1, h2, h3) {
  line-height: 1.3; letter-spacing: normal; margin: 0; font-weight: inherit;
}

/* -- the window ------------------------------------------------------- */
.rec-bar {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; padding: 10px 30px 10px 40px;
  border-bottom: 1px solid var(--border); background: var(--surface-sunken);
}
.rec-kind {
  font-size: .75rem; font-weight: 600; letter-spacing: .06em;
  text-transform: uppercase; color: var(--text-muted);
}
.rec-shut {
  width: 28px; height: 28px; display: flex; align-items: center;
  justify-content: center; border: 0; border-radius: 6px; background: none;
  color: var(--text-muted); font-size: 1.1rem; line-height: 1;
  cursor: pointer; font-family: inherit;
}
.rec-shut:hover { background: #e6e9ed; color: var(--text); }

/* -- who, what, when --------------------------------------------------- */
.rec-head {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 48px; flex-wrap: wrap; padding: 26px 40px 24px;
  border-bottom: 1px solid var(--border);
}
/* The left column keeps its own rhythm -- one --rec-step between each of its
   three lines. Spreading it to fill the height as well pulled those apart by
   different amounts and undid the even spacing it was given. Only the facts
   on the right are spread. */
.rec-eyebrow { display: flex; align-items: center; gap: 10px; }
.rec-label {
  font-size: .62rem; font-weight: 650; letter-spacing: .09em;
  text-transform: uppercase; color: var(--text-faint);
}
.rec-split { width: 1px; height: 11px; background: var(--border); }
.rec-title {
  display: flex; align-items: baseline; gap: 13px; flex-wrap: wrap;
  font-size: 1.5rem; font-weight: 650; letter-spacing: -.02em;
  line-height: 1.2; margin: var(--rec-step) 0 0;
}
.rec-serial {
  font-size: .82rem; font-weight: 400; color: var(--text-faint);
  font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  letter-spacing: 0;
}
/* Centred, not on the baseline: this is a pill beside its own wording
   rather than two runs of text, and a pill hung off a baseline sits high. */
.rec-overall {
  display: flex; align-items: center; gap: 10px;
  margin-top: var(--rec-step);
}
/* One grid for the whole block, not one per row. A grid per row sizes its
   own first column to its own label, so INSPECTOR, APPROVED BY, DATED and
   RIG each set their own indent and the values landed on four different
   left edges. `display: contents` puts every label and value into the one
   grid, so the column is a column. */
/* Four rows of facts against three lines of heading. Stretched to the same
   height and spread, the last fact sat below the last line; left at their
   natural heights it sat below it too, because four rows of anything are
   taller than three. So the rows are closed up until the block ends where
   the heading does. */
.rec-facts {
  display: grid; grid-template-columns: auto 1fr; gap: 4px 20px;
  align-items: baseline; min-width: 240px;
}
.rec-fact { display: contents; }
.rec-fact-v { font-size: .84rem; text-align: right; }

/* -- one end at a time -------------------------------------------------- */
.rec-tabs {
  display: flex; justify-content: center; gap: 8px; padding: 0 40px;
  border-bottom: 1px solid var(--border); flex-wrap: wrap;
}
.rec-tab {
  display: flex; align-items: center; gap: 9px; padding: 12px 16px;
  cursor: pointer; border: 0; background: none; font-family: inherit;
  font-size: .84rem; white-space: nowrap; color: var(--text-muted);
  border-bottom: 2px solid transparent; margin-bottom: -1px;
}
.rec-tab:hover { color: var(--text); }
.rec-tab.on {
  color: var(--accent); font-weight: 620; border-bottom-color: var(--accent);
}

.rec-body { max-height: 74vh; overflow-y: auto; background: var(--surface); }
.rec-part { padding: 28px 40px 32px; border-bottom: 1px solid var(--rec-rule); }
.rec-part:last-child { border-bottom: 0; }
/* Aligned on the baseline, not on the centre of each box. The name is set
   at 16px and the condition word at 12.5px, so centring their boxes left the
   two pieces of text sitting two and a half pixels apart -- close enough to
   look like a mistake rather than a choice. The badge is nudged back down by
   its own rule below, since its baseline is the digit inside a bordered box
   and would otherwise ride high. */
.rec-part-head {
  display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap;
}
.rec-part-head > .gr { align-self: center; }
.rec-part-name {
  font-size: 1rem; font-weight: 620; letter-spacing: -.006em;
  line-height: 1.35; margin: 0; white-space: nowrap;
}
.rec-word { font-size: .78rem; font-weight: 560; }
.rec-notes {
  font-size: .84rem; line-height: 1.7; color: var(--rec-prose);
  white-space: pre-line; margin: 20px 0 0; max-width: 82ch;
}

/* -- photographs -------------------------------------------------------- */
.rec-shots { position: relative; margin-top: 20px; }
/* Four photographs fill the width exactly, with the fifth beginning off the
   edge rather than showing a sliver -- a part-photograph reads as a layout
   that did not quite fit. Sized off the strip rather than fixed in pixels,
   so the window can be made wider or narrower without this having to be
   worked out again. */
.rec-strip {
  --across: 4; --shot-gap: 10px;
  display: flex; gap: var(--shot-gap); overflow-x: auto;
  scroll-behavior: smooth; padding-bottom: 6px;
}
.rec-strip::-webkit-scrollbar { height: 8px; }
.rec-strip::-webkit-scrollbar-thumb { background: #d6dae0; border-radius: 4px; }
.rec-strip::-webkit-scrollbar-track { background: transparent; }
.rec-shot {
  margin: 0;
  flex: 0 0 calc((100% - (var(--across) - 1) * var(--shot-gap))
                 / var(--across));
}
.rec-shot img, .rec-shot .rec-blank {
  width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block;
  border: 1px solid var(--border); border-radius: 6px;
  background: var(--rec-inset); cursor: zoom-in;
}
.rec-shot .rec-blank { animation: rec-pulse 1.1s ease-in-out infinite; }
@keyframes rec-pulse { 0%, 100% { opacity: .5 } 50% { opacity: .85 } }
.rec-cap {
  font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .66rem; color: var(--text-faint); margin-top: 5px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* Only shown once a strip is measured to be wider than its window, so the
   controls do not appear beside two photographs that already fit. */
.rec-arrows {
  position: absolute; top: 0; right: 0; display: none; gap: 6px;
  transform: translateY(-34px);
}
.rec-shots.spills .rec-arrows { display: flex; }
.rec-arrow {
  width: 28px; height: 28px; display: flex; align-items: center;
  justify-content: center; border: 1px solid var(--rec-edge);
  border-radius: 6px; background: var(--surface); color: var(--text-muted);
  font-family: inherit; font-size: .8rem; cursor: pointer;
}
.rec-arrow:hover { background: var(--surface-sunken); color: var(--text); }

/* -- readings ----------------------------------------------------------- */
.rec-block { margin-top: 24px; }
.rec-block-title {
  font-size: .63rem; font-weight: 650; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-faint); margin: 0 0 8px;
}
.rec-table { border-collapse: collapse; width: 100%; table-layout: fixed; }
.rec-table th {
  border-bottom: 1px solid var(--rec-edge); padding: 0 10px 7px;
  text-align: center; font-size: .63rem; font-weight: 650;
  letter-spacing: .06em; text-transform: uppercase; color: var(--text-faint);
}
.rec-table th:first-child {
  width: 28%; padding-left: 0; padding-right: 10px; text-align: left;
}
.rec-table td {
  border-bottom: 1px solid var(--rec-hair); padding: 8px 10px;
  text-align: center;
}
.rec-table td:first-child {
  padding-left: 0; text-align: left; font-size: .79rem;
  color: var(--text-muted);
}
.rec-table tr:last-child td { border-bottom: 0; }
.rec-reading {
  font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .78rem; font-variant-numeric: tabular-nums;
}

/* -- a grade ------------------------------------------------------------ */
/* Filled only at 4 and 5. Below that the numeral carries a rule, which is
   what `ui/theme.py` means by a status colour used "only where a state
   genuinely needs distinguishing, never as decoration". */
.gr {
  display: inline-flex; align-items: center; justify-content: center;
  padding: 0 6px; font-weight: 650; font-variant-numeric: tabular-nums;
  border-radius: 4px; min-width: 25px; height: 25px; font-size: .79rem;
}
/* Namespaced, every one of them. `lg` and `none` read as ours until you
   notice Quasar ships `.lg` as a responsive breakpoint class inside a media
   query: it resolved to `display: none`, so the large badge -- the grade
   before each component name, and the overall condition in the header --
   was on the page and invisible. */
.gr.gr-big { min-width: 27px; height: 27px; font-size: .83rem; }
.gr.gr-absent { background: transparent; border: 0; color: var(--rec-absent); }
.rec-absent { font-size: .79rem; color: var(--rec-absent); }
.rec-fail { font-size: .79rem; font-weight: 620; color: /* FAIL */; }
/* GRADES */

/* -- an assessment ------------------------------------------------------ */
/* An inspection is a wall of readings and reads as a table; an assessment is
   a handful of decisions and reads as a page. Same frame, same type, same
   grades -- different furniture. */
.rec-sec { padding: 26px 40px 28px; border-bottom: 1px solid var(--rec-rule); }
.rec-sec:last-child { border-bottom: 0; }
/* The component somebody came for. Named for a moment so the eye lands on
   it, then let go: a permanent mark would still be there next time the
   window is opened for a different reason. */
/* The parts of the big flange, as things to click. Drawn last so they sit
   over the picture, and transparent so they change nothing about it. */
.pf-hit { cursor: pointer; }
.pf-hit:hover { fill: rgba(31, 58, 95, .10); }
.rec-part-came-for {
  animation: rec-came-for 2.4s ease-out 1;
  scroll-margin-top: 12px;
}
/* A table row paints nothing of its own, so the mark has to go on the
   cells. */
tr.rec-part-came-for td { animation: rec-came-for 2.4s ease-out 1; }
/* Kept beside the class it turns off, rather than in the page's own sheet:
   every rule there is namespaced .ws- and a .rec- selector among them is a
   rule living in the wrong file. */
@media (prefers-reduced-motion: reduce) {
  .rec-part-came-for, tr.rec-part-came-for td { animation: none; }
}
@keyframes rec-came-for {
  0%, 55% { background: #fdf6e8; }
  100% { background: transparent; }
}

/* the one date the whole record is about */
.rec-due { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.rec-due-date {
  font-size: 1.35rem; font-weight: 650; letter-spacing: -.02em;
  font-variant-numeric: tabular-nums;
}
.rec-due-kind { font-size: .84rem; color: var(--text-muted); }

/* the dates around it */
.rec-cycle {
  display: grid; gap: 18px 34px;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
}
.rec-cycle-v {
  font-size: .95rem; font-weight: 620; font-variant-numeric: tabular-nums;
}
.rec-cycle-k { font-size: .72rem; color: var(--text-faint); margin-top: 3px; }
.rec-drive { font-size: .78rem; color: var(--text-muted); margin-top: 18px; }

.rec-groups { display: flex; gap: 36px; flex-wrap: wrap; }
.rec-group { display: flex; align-items: center; gap: 10px; }
.rec-group-k { font-size: .82rem; color: var(--text-muted); }

/* Remaining life. Short life is the figure the whole interval turns on, so
   it is stated in the critical colour as text -- never as a fill, which is
   what the theme reserves for a grade that needs distinguishing. */
.rec-life {
  font-family: "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: .79rem; font-variant-numeric: tabular-nums;
}
.rec-life.short { font-weight: 600; }
.rec-life.unscanned {
  font-family: inherit; font-size: .79rem; color: var(--text-faint);
}
.rec-footnote {
  font-size: .72rem; color: var(--text-faint); margin-top: 12px;
}

/* a wider first column than a zone table wants, and the life on the right */
.rec-table.elements th:first-child { width: 40%; }
.rec-table.elements th:last-child, .rec-table.elements td:last-child {
  text-align: right; padding-right: 0; padding-left: 10px;
}

/* sent back to the assessor */
.rec-sent-back { display: flex; align-items: baseline; gap: 10px;
  flex-wrap: wrap; }
.rec-sent-back-why {
  font-size: .63rem; font-weight: 650; letter-spacing: .08em;
  text-transform: uppercase; margin: 0;
}
.rec-sent-back-who { font-size: .72rem; color: var(--text-faint); }
.rec-sent-back-note {
  font-size: .84rem; line-height: 1.7; color: var(--rec-prose);
  white-space: pre-line; margin: 12px 0 0; max-width: 82ch;
  padding-left: 15px;
}
.rec-link {
  font-size: .78rem; color: var(--accent); text-decoration: none;
  cursor: pointer;
}
.rec-link:hover { color: var(--rec-deep); text-decoration: underline;
  text-underline-offset: 3px; }

/* -- the foot ----------------------------------------------------------- */
.rec-foot {
  display: flex; align-items: center; justify-content: space-between;
  gap: 16px; padding: 13px 40px; border-top: 1px solid var(--border);
  background: var(--surface-sunken); flex-wrap: wrap;
}
.rec-hint { font-size: .72rem; color: var(--text-faint); }
.rec-btn {
  padding: 0 15px; height: 32px; border: 1px solid var(--rec-edge);
  border-radius: 6px; background: var(--surface); color: var(--text-muted);
  font-family: inherit; font-size: .82rem; cursor: pointer;
}
.rec-btn:hover { background: #eef0f3; color: var(--text); }
.rec-btn.go {
  border-color: var(--accent); background: var(--accent); color: #fff;
  font-weight: 500;
}
.rec-btn.go:hover { background: var(--rec-deep); }
</style>
<script>
/* A photograph strip shows its arrows only when it has something to scroll
   to. Measured from the strip rather than counted from the photographs: four
   narrow ones fit where three wide ones do not, and the window is resizable. */
window.RecStrips = (function () {
  function measure(strip) {
    var shots = strip.closest('.rec-shots');
    if (!shots) return;
    shots.classList.toggle('spills', strip.scrollWidth > strip.clientWidth + 1);
  }
  function sweep() {
    document.querySelectorAll('.rec-strip').forEach(function (strip) {
      measure(strip);
      if (strip.dataset.watched) return;
      strip.dataset.watched = '1';
      if (window.ResizeObserver) {
        new ResizeObserver(function () { measure(strip); }).observe(strip);
      }
    });
  }
  document.addEventListener('click', function (e) {
    var arrow = e.target.closest('.rec-arrow');
    if (!arrow) return;
    var strip = arrow.closest('.rec-shots').querySelector('.rec-strip');
    if (strip) {
      strip.scrollBy({ left: (arrow.dataset.dir === 'back' ? -1 : 1)
                             * strip.clientWidth * 0.8, behavior: 'smooth' });
    }
  });
  window.addEventListener('resize', sweep);
  return { sweep: sweep };
})();
</script>
"""



CSS = (_RECORD_STYLE
       .replace('/* GRADES */', grade_rules())
       .replace('/* FAIL */', CONDITION_COLOURS.get(5, palette.CONDITION[5])))


#: How wide the window wants to be for one form, and for two.
ONE_WIDE = 780
PAIR_WIDE = 1480

#: The pair's own browser half: two forms that scroll and tab together.
#:
#: Both are the whole form, unchanged, which is the point -- nothing about
#: reading one inspection changes because a second is beside it. What the
#: script buys is that the two stay in step; what it cannot buy is the rows
#: lining up, because the panes are different heights. Where a part has
#: three photographs on one visit and none on the other, its card is taller
#: on one side, and everything below it sits lower.
PAIR_JS = """<script>
(function () {
  if (window.RecPair) { return; }

  /* No scroll to pass across any more: both columns are inside one
     scroller, so there is nothing to keep in step. What is left is the
     ends, and the heights that make a shared scroll worth having.

     Cards in the same position on both sides are the same part -- the
     panes are handed one agreed order, with a placeholder where a side
     lacks a part. Levelling them is what makes one scroll over two
     columns mean anything: left to their own heights, a part with four
     photographs on one visit and none on the other pushes everything
     below it out of step. */
  var settling = false;
  function level() {
    var found = document.querySelectorAll('[data-rec-pane]');
    if (found.length < 2) { return; }
    settling = true;
    var rows = {};
    found.forEach(function (pane) {
      pane.querySelectorAll('[data-rec-card]').forEach(function (card) {
        var at = card.dataset.recCard;
        card.style.minHeight = '';
        (rows[at] = rows[at] || []).push(card);
      });
    });
    /* Measured for every row first, then written, so the reads are not
       interleaved with the writes that invalidate them. */
    var tall = {};
    Object.keys(rows).forEach(function (at) {
      var high = 0;
      rows[at].forEach(function (card) {
        high = Math.max(high, card.getBoundingClientRect().height);
      });
      tall[at] = Math.ceil(high);
    });
    Object.keys(rows).forEach(function (at) {
      if (rows[at].length < 2) { return; }
      rows[at].forEach(function (card) {
        card.style.minHeight = tall[at] + 'px';
      });
    });
    /* Released after the frame the writes land in, so the observer does
       not read them back as a change worth levelling again. */
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { settling = false; });
    });
  }

  /* Cards do not finish their size when they are drawn. Photographs
     arrive afterwards, a strip that has just been filled is taller than
     the one that was measured, and a note wraps differently once its font
     has loaded. Waiting on `load` for every image was a guess at which of
     those mattered, and the guess was wrong: panels stayed ragged until
     something else forced a reflow -- opening a photograph and closing it
     again, which is a resize.

     So the browser is asked to say when a card changes size, rather than
     being predicted. */
  var later = null;
  function levelSoon() {
    if (later) { clearTimeout(later); }
    later = setTimeout(level, 90);
  }

  var watching = null;
  function watch() {
    if (typeof ResizeObserver === 'undefined') { return; }
    if (watching === null) {
      watching = new ResizeObserver(function () {
        if (settling) { return; }
        levelSoon();
      });
    }
    watching.disconnect();
    document.querySelectorAll('[data-rec-card]').forEach(function (card) {
      watching.observe(card);
    });
  }

  window.RecPair = {level: levelSoon, now: level, watch: watch};
  window.addEventListener('resize', levelSoon);

  /* And the ends move together. Left on its own, one pane could show the
     box end while the other showed the pin, which is two inspections of
     two different things side by side pretending to be a comparison. */
  document.addEventListener('click', function (e) {
    if (!e.target.closest) { return; }
    var tab = e.target.closest('[data-rec-end]');
    if (!tab) { return; }
    var pane = tab.closest('[data-rec-pane]');
    if (!pane) { return; }
    var want = tab.dataset.recEnd;
    document.querySelectorAll('[data-rec-pane]').forEach(function (other) {
      if (other === pane) { return; }
      var twin = other.querySelector('[data-rec-end="' + want + '"]');
      if (twin && !twin.classList.contains('on')) { twin.click(); }
    });
    levelSoon();
  });
})();
</script>"""

def head_html() -> str:
    """
    Everything the form needs in a page's head, in one string.

    Three stylesheets and a zoom engine, and a page that opens this form
    needs all of them. Gap Analysis added two of the three, so a
    photograph opened onto a viewer with no engine behind it and no stage
    to draw on -- it simply never loaded. One name, so there is nothing
    left to half-remember.
    """
    return photos.CSS + CSS + PAIR_CSS


def body_html() -> str:
    """And what it needs in the body: the pair's handlers, guarded."""
    return PAIR_JS


PAIR_CSS = """<style>
/* One scroll container over both columns, and not two kept in step.
   Two panes scrolling independently cannot be in step: whichever is
   followed is written a frame after the one that led, and a frame is
   exactly the lag that was reported. There is nothing to synchronise
   here -- both columns are inside the thing that scrolls.

   The cost is that the ends and the dates have to stay put on their own,
   which is what `position: sticky` is for. */
.rec-pair { display: grid; grid-template-columns: 1fr 1fr; min-width: 0;
            max-height: 74vh; overflow-y: auto; background: var(--surface); }
.rec-pair > div { display: flex; flex-direction: column; min-width: 0; }
/* The body inside a pair is not its own scroller: the pair is. */
.rec-pair [data-rec-side] { max-height: none; overflow: visible; }
/* One sticky block a column, not three rows each sticking at its own
   offset. Separately they arrived and left at three different moments as
   the content went under them, which reads as frames appearing and
   disappearing -- and the offsets had to be guessed from the heights,
   which is a number that goes wrong the first time a name wraps. */
.rec-pair .rec-pane-top {
  position: sticky; top: 0; z-index: 2; background: var(--surface);
  border-bottom: 1px solid var(--border);
}
.rec-pair .rec-pane-top .rec-tabs { border-bottom: 0; }
.rec-pair > div + div { border-left: 1px solid var(--rec-edge); }
/* Which of the two this is, said once at the top of its own column. The
   older one is quieter: somebody comparing is looking at the newer. */
/* Indented to the same 40px as the joint number above them, rather than
   sitting against the edge of their column. */
.rec-pane-head { display: flex; align-items: baseline; gap: 10px;
                 padding: 10px 40px 4px; }
.rec-pane-head .wh { font-size: .78rem; font-weight: 650; color: var(--text);
                     font-variant-numeric: tabular-nums; }
.rec-pane-head .kd { font-size: .68rem; letter-spacing: .05em;
                     text-transform: uppercase; color: var(--text-faint); }
.rec-pane-head .st { font-size: .68rem; letter-spacing: .05em;
                     text-transform: uppercase; color: var(--text-faint); }
.rec-pane-head .nw { margin-left: auto; font-size: .63rem; font-weight: 650;
                     letter-spacing: .05em; text-transform: uppercase;
                     color: var(--accent); }
/* Who inspected it and who signed it off, under the date they belong to.
   These were in the window's head, where a pair showed one record's and
   not the other's. */
.rec-pane-who { display: flex; flex-wrap: wrap; gap: 4px 22px;
                padding: 0 40px 10px; }
/* Ruled off from the ends below it. Inside the sticky block, so it travels
   with the rows it separates rather than arriving on its own. */
.rec-pair .rec-pane-who { border-bottom: 1px solid var(--border); }
.rec-pane-who span.lb { font-size: .6rem; font-weight: 650;
                        letter-spacing: .07em; text-transform: uppercase;
                        color: var(--text-faint); margin-right: 6px; }
.rec-pane-who span.vl { font-size: .74rem; color: var(--text); }

/* Both columns are dressed the same. The older one was given a quieter
   head to say which was which, and what that actually said was that the
   two halves of one window were two different kinds of thing. The words
   "the newer" mark it, which is enough. */
/* A part one visit recorded and the other did not. Shown, because the two
   panes have to hold the same rows in the same order and the gap is itself
   the finding. */
.rec-absent { opacity: .62; }
/* A second control in the foot, smaller than the way out and pushed to it
   rather than sitting in the middle of the strip. */
.rec-btn-sm { padding: 4px 10px !important; font-size: .72rem !important; }
.rec-btn-out { margin-left: auto; }
/* A pair's head has one column of its own and nothing to its right, so it
   neither spreads nor leaves room to spread into. */
.rec-head-pair { justify-content: flex-start !important; gap: 0;
                 padding-bottom: 18px; }
.rec-absent .rec-word { color: var(--text-faint); font-style: italic; }
@media (max-width: 1100px) {
  .rec-pair { grid-template-columns: 1fr; }
  .rec-pair > div + div { border-left: 0;
                          border-top: 1px solid var(--rec-edge); }
}
</style>"""


@dataclass(frozen=True)
class PaneFacts:
    """
    One inspection, as its own column describes it.

    Per inspection and not per window, which is the point. The window's head
    carried a single set of these, so a pair showed the newer one's
    inspector and date above both columns and the older one's above
    neither -- the head describing one of the two records under it.
    """

    when: str = ''
    kind: str = ''
    state: str = ''
    inspector: str = ''
    approved_by: str = ''


def pane_head(facts: PaneFacts, newest: bool):
    """
    Which of the two inspections this column is, and who did it.

    Separate children, not one block of markup: the row is a flex with a
    gap, and a gap is between children. Emitted whole they were one child
    and the words ran together -- "14 Jun 2026Annualthis one".
    """
    with ui.element('div').classes('rec-pane-head'):
        ui.label(facts.when or 'undated').classes('wh')
        ui.label(facts.kind or 'unknown kind').classes('kd')
        if facts.state:
            name, tint = state_words(facts.state)
            ui.label(name).classes('st').style(
                f'color: {tint}; font-weight: 650;')
        if newest:
            ui.label('the newer').classes('nw')
    if facts.inspector or facts.approved_by:
        with ui.element('div').classes('rec-pane-who'):
            if facts.inspector:
                ui.html('<span class="lb">Inspector</span>'
                        f'<span class="vl">{html.escape(facts.inspector)}'
                        '</span>')
            if facts.approved_by:
                ui.html('<span class="lb">Approved by</span>'
                        f'<span class="vl">{html.escape(facts.approved_by)}'
                        '</span>')


def pair_plan(newer, older):
    """
    The parts both panes will draw, per end, in one agreed order.

    Sorted worst-first by the newer inspection, so what needs attention is
    still at the top -- but by one of them rather than by each, because
    sorted separately the two panes started on different parts and every
    card below sat against a different one.

    Matched on `plain` spellings for the reason domain/comparison.py matches
    on them: Merit does not spell a part the same way on every inspection.
    """
    plan = {}
    for title, keys in END_TABS + (('Other', ()),):
        held = {}
        for which, inspection in (('now', newer), ('then', older)):
            if inspection is None:
                continue
            for part in inspection.sub_components:
                # The same rule the panes draw by. Left in the plan, a
                # skipped part was a row neither pane held, so both drew
                # the placeholder -- "NDT / Not recorded on this
                # inspection", on every joint, which is worse than the row
                # that was being removed.
                if is_skipped(part.name):
                    continue
                where = part.component or 'Other'
                if title == 'Other':
                    if any(where in ends for _t, ends in END_TABS):
                        continue
                elif where not in keys:
                    continue
                key = plain(part.name)
                was = held.get(key)
                grade = part.grade if part.was_graded else 0
                # The newer inspection's spelling and its grade decide the
                # order, for the same reason the comparison shows its
                # names: it is what somebody checking Merit is looking at.
                if was is None or which == 'now':
                    held[key] = (part.name, grade if which == 'now'
                                 else (was[1] if was else 0))
        if held:
            plan[title] = [(key, name) for key, (name, _g) in
                           sorted(held.items(),
                                  key=lambda kv: (-(kv[1][1] or 0), kv[1][0]))]
    return plan


def paired_pages(newer, older, api, newer_facts: PaneFacts,
                 older_facts: PaneFacts):
    """
    Two inspections side by side, scrolling and tabbing together.

    Older on the left and newer on the right, because that is the direction
    a change is read in -- 2 became 4, not 4 came from 2.

    Each column is the whole form. Nothing about reading one inspection
    changes because a second is beside it, which is worth more than making
    the rows line up: they cannot line up, since a part with three
    photographs on one visit and none on the other is taller on one side.
    """
    plan = pair_plan(newer, older)
    # Which part on the other visit answers which. Worked out once and
    # handed to both panes, so a photograph can open beside the same part a
    # year apart rather than beside whatever happens to be in that slot.
    said = (older_facts.when or 'earlier', newer_facts.when or 'this visit')
    mine = _by_plain(newer)
    theirs = _by_plain(older)
    with ui.element('div').classes('rec-pair w-full'):
        with ui.element('div').classes('then').props('data-rec-pane=then'):
            top = ui.element('div').classes('rec-pane-top w-full')
            with top:
                pane_head(older_facts, False)
            if older is None:
                _pane_trouble('That inspection could not be read.')
            else:
                inspection_page(older, api, side='then', plan=plan,
                                twins=mine, pair_said=said, strip_into=top)
        with ui.element('div').props('data-rec-pane=now'):
            top = ui.element('div').classes('rec-pane-top w-full')
            with top:
                pane_head(newer_facts, True)
            inspection_page(newer, api, side='now', plan=plan,
                            twins=theirs, pair_said=said, strip_into=top)


def _by_plain(inspection):
    """
    An inspection's parts, keyed by where they sit and what they are.

    Both, and not the name alone. A riser carries a choke line at the box
    end and a choke line at the pin end, so keyed on the name one of them
    overwrote the other -- and a photograph of the box choke opened beside
    the pin choke a year earlier, which is two different parts presented
    as one part changing.
    """
    if inspection is None:
        return {}
    return {(plain(part.component), plain(part.name)): part
            for part in inspection.sub_components}


def _pane_trouble(said: str):
    with ui.element('div').classes('rec-body w-full'):
        with ui.element('div').style('padding: 30px 26px;'):
            ui.label(said).style('font-size: .84rem; color: var(--text-muted);')
