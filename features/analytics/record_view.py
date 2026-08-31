"""
One inspection or one assessment, drawn as a page of a report.

An inspection is a wall of readings and reads as a table; an assessment is a
handful of decisions and reads as a page. Same frame, same type, same grades
-- different furniture.

A condition is a numeral over a hairline rule, filled only at significant and
severe, because `ui/theme.py` allows a status colour only where a state
genuinely needs distinguishing. Photographs come first: they are the evidence
for the grade in the heading, and under four tables of readings nobody
scrolled to them.

Every component carries an anchor, so the drawing can open a record at the
part somebody clicked rather than at the top of a page of eight.
"""
import asyncio
import contextlib
import html
import io
import json
import re
import uuid
from datetime import datetime, timedelta
from typing import Dict, Optional

from PIL import Image
from fastapi import Response
from nicegui import app as nicegui_app, background_tasks, ui

from config.settings import settings
from core import session
from core.api_client import MeritAPIClient
from core.logger import logger
from domain.assessment import Assessment
from domain.model import Inspection
from features.analytics import (merit, palette, questions, stages, todo,
                                workflow)
from features.analytics.riser_facts import (date, grade_rules,
    shared_client, step_task)
from features.analytics.photos import (photo_gallery, photo_route)


async def load_record(state: dict, record):
    """One record in full, from Merit. One request, kept for the session."""
    cache = state.setdefault('proto_detail', {})
    if record.record_id in cache:
        return
    cache[record.record_id] = 'asking'
    try:
        api = shared_client(state)
        if record.kind == workflow.INSPECTIONS:
            raw = await asyncio.to_thread(api.get_inspection_detail,
                                          record.record_id)
            cache[record.record_id] = (
                Inspection.from_merit(raw) if raw else
                'failed: Merit returned nothing, see the log for the status')
        else:
            raw = await asyncio.to_thread(api.get_assessment, record.record_id)
            cache[record.record_id] = (
                Assessment.from_merit(raw) if raw else
                'failed: Merit returned nothing, see the log for the status')
    except Exception as exc:
        logger.error(f"Could not read {record.record_id}: {exc}")
        cache[record.record_id] = f'failed: {type(exc).__name__}: {exc}'[:160]


async def show_record(state: dict, record, part: str = ''):
    """
    Fetch if it is new, then draw. One request, remembered for the session.

    `part` is a component name. Given one, the window opens scrolled to that
    component rather than at the top: a joint has eight of them, and somebody
    who clicked the choke line on the drawing has already said which one they
    came for.
    """
    if record.record_id not in (state.get('proto_detail') or {}):
        await load_record(state, record)
    state['proto_record'] = record.record_id
    record_window(state, record)
    if part:
        _scroll_to_part(part)


def _scroll_to_part(name: str):
    """
    Bring one component into view, once the window has been drawn.

    Run on a timer rather than at once: the dialog is still being put on the
    page when this returns, and scrolling to an element that is not there yet
    scrolls nothing.
    """
    anchor = part_anchor(name)
    ui.run_javascript(f"""
        setTimeout(function () {{
          var found = document.getElementById({anchor!r});
          if (!found) {{ return; }}
          found.scrollIntoView({{block: 'start', behavior: 'smooth'}});
          found.classList.add('rec-part-came-for');
          setTimeout(function () {{
            found.classList.remove('rec-part-came-for');
          }}, 2400);
        }}, 260);
    """)


def record_window(state: dict, record):
    held = (state.get('proto_detail') or {}).get(record.record_id)
    is_inspection = record.kind == workflow.INSPECTIONS
    said = str(record.state or 'UNKNOWN').upper()

    previous = state.pop('_record_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    # Built into the page's own root rather than into whichever slot the click
    # arrived from. A record opened from the rail comes from the page body and
    # worked; one opened from a link inside another record came from the
    # dialog the two lines above have just deleted, so the replacement was
    # parented to a dead element and simply never appeared -- no error, no
    # window. `client.content` is the page's own container and outlives every
    # dialog opened on it.
    with _page_root():
        _build_record(state, record, held, is_inspection, said)


def _page_root():
    """The page's own container, to hang a dialog on."""
    try:
        return ui.context.client.content
    except Exception:
        return contextlib.nullcontext()


def _build_record(state: dict, record, held, is_inspection: bool, said: str):
    """Draw the window itself, in whatever slot the caller has entered."""
    with ui.dialog() as dialog, ui.card().classes('rec p-0').style(
            'width: 780px; max-width: 96vw; max-height: 94vh;'
            'border: 1px solid var(--rec-edge); border-radius: 10px;'
            'box-shadow: 0 14px 38px rgba(26,29,33,.15),'
            ' 0 2px 6px rgba(26,29,33,.06); overflow: hidden;'):
        with ui.column().classes('w-full gap-0').style('max-height: 94vh;'):
            _record_bar(dialog, is_inspection)
            _record_head(record, held, said, is_inspection)

            if held in (None, 'asking'):
                _waiting()
            elif isinstance(held, str):
                _record_trouble(held)
            elif isinstance(held, Inspection):
                _inspection_page(held, record, _photo_api())
            else:
                # Both pages make their own scrolling body. Wrapping this one
                # in a second put a `.rec-body` inside a `.rec-body`, each
                # with its own overflow, and the window grew two scrollbars.
                _assessment_page(held, record)

            _record_foot(dialog, state, record, held)

    state['_record_dialog'] = dialog
    dialog.open()


def _overall_fact(held):
    """The worst grade on the inspection, said once, under the joint number."""
    worst, _carriers = _overall(held)
    if not worst:
        return
    tint = questions.CONDITION_COLOURS.get(worst, palette.FAINT)
    with ui.element('div').classes('rec-overall'):
        _grade(worst, big=True)
        ui.label(questions.condition_words(worst) or '').style(
            f'font-size: .86rem; font-weight: 600; color: {tint};')
        ui.label('Overall condition').classes('rec-label')


def _grade_html(grade, big: bool = False) -> str:
    """A grade as markup, for the places built as one piece."""
    size = ' gr-big' if big else ''
    if grade in (None, 0) or grade is False:
        return f'<span class="gr gr-absent{size}">-</span>'
    return f'<span class="gr g{grade}{size}">{html.escape(str(grade))}</span>'


def _grade(grade, big: bool = False):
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


RECORD_STATE = {
    'CONFIRMED': ('Confirmed', 1),
    'PENDING': ('Pending', 3),
    'DRAFT': ('Draft', 3),
    'NEW': ('New', 3),
    'REJECTED': ('Rejected', 5),
}


def _state_words(said: str):
    name, grade = RECORD_STATE.get(said, (said.title(), None))
    tint = (questions.CONDITION_COLOURS.get(grade) if grade
            else palette.FAINT)
    return name, tint or palette.FAINT


def _record_bar(dialog, is_inspection: bool):
    """The strip along the top: what this window is, and a way out of it."""
    with ui.element('div').classes('rec-bar w-full'):
        ui.label('Inspection record' if is_inspection
                 else 'Assessment record').classes('rec-kind')
        ui.html('<button class="rec-shut" type="button" '
                'aria-label="Close">&times;</button>').on(
            'click', dialog.close)


def _record_head(record, held, said: str, is_inspection: bool):
    """
    The joint, what was done to it, and how it came out.

    The overall condition sits here, under the joint number, because it is the
    one thing the whole record adds up to and everything below is the working.
    """
    name, tint = _state_words(said)
    with ui.element('div').classes('rec-head w-full'):
        with ui.element('div'):
            with ui.element('div').classes('rec-eyebrow'):
                ui.label(f'{record.type_name or "Record"} '
                         f'{"inspection" if is_inspection else "assessment"}'
                         ).classes('rec-label')
                ui.element('div').classes('rec-split')
                ui.label(name).classes('rec-label').style(f'color: {tint};')

            with ui.element('h1').classes('rec-title'):
                ui.label(f'Joint {record.joint or record.riser_id}')
                if record.serial:
                    ui.label(record.serial).classes('rec-serial')

            if isinstance(held, Inspection):
                _overall_fact(held)
            elif isinstance(held, Assessment):
                _left_at(held)

        with ui.element('div').classes('rec-facts'):
            for label, value in _record_facts(record, held, is_inspection):
                with ui.element('div').classes('rec-fact'):
                    ui.label(label).classes('rec-label')
                    ui.label(str(value)).classes('rec-fact-v')


def _long_date(when) -> str:
    """
    A date with its century, for a record that is about dates.

    An inspection's date is incidental to it and reads fine as "23 Aug 26".
    An assessment sets a date five years out and is read against others, so
    the year is written in full.
    """
    return when.strftime('%d %b %Y') if when else '-'


def _record_facts(record, held, is_inspection: bool):
    """
    Who did it, who signed it off, when, and where.

    An assessment is dated by when it was assessed rather than by when the
    record was opened -- those can be months apart, and it is the first that
    the next inspection is counted from.
    """
    when = date(record.started)
    if isinstance(held, Assessment) and held.assessed_date:
        when = _long_date(held.assessed_date)
    return (
        ('Inspector' if is_inspection else 'Assessor', record.raised_by or '-'),
        ('Approved by', record.finished_by or '-'),
        ('Dated' if is_inspection else 'Assessed', when),
        ('Rig', record.rig or '-'),
    )


def _left_at(held):
    """
    The condition the assessment leaves the joint at.

    Said without a label beside it, unlike an inspection's overall condition:
    on an assessment this is the finding, not a summary of one.
    """
    grade = held.present_riser_status
    if grade is None:
        return
    tint = questions.CONDITION_COLOURS.get(grade, palette.FAINT)
    with ui.element('div').classes('rec-overall'):
        _grade(grade, big=True)
        ui.label(questions.condition_words(grade) or '').style(
            f'font-size: .86rem; font-weight: 600; color: {tint};')
        # What the joint's own state is, which is a different fact from the
        # condition it was left at: a joint can be graded 4 and still be in
        # service, or graded 1 and be out of it.
        state = (held.riser_state_name or '').strip()
        if state:
            ui.element('div').classes('rec-split')
            ui.label(state).classes('rec-label')


def _record_foot(dialog, state: dict, record, held):
    """The way back to the inspection this was decided on, and the way out."""
    with ui.element('div').classes('rec-foot w-full'):
        _back_to_inspection(state, record, held)
        ui.html('<button class="rec-btn go" type="button">Close</button>').on(
            'click', dialog.close)


def _back_to_inspection(state: dict, record, held):
    """
    A way through to the inspection an assessment was decided on.

    Merit lists more than one on some assessments -- an annual and the major
    before it -- so the link names which one it opens rather than calling it
    "the inspection this was based on" and picking silently. Where Merit
    lists none, there is nothing to offer and nothing is drawn.
    """
    latest = _decided_on(held)
    if latest is None:
        ui.element('div')
        return

    kind = questions.inspection_kind(getattr(latest, 'type', ''))
    words = questions.INSPECTION_WORDS.get(kind, 'inspection').lower()
    when = getattr(latest, 'date', None)
    link = ui.html(
        f'<a class="rec-link">Open the {html.escape(words)} inspection'
        + (f' of {_long_date(when)}' if when else '') + '</a>')

    async def go(_event=None):
        await show_record(state, _as_record(latest, record))

    link.on('click', go)


def _decided_on(held):
    """
    The inspection an assessment was actually decided on.

    The latest one that had already happened when the assessment was made.
    Merit lists every inspection on the joint, including ones carried out
    afterwards, and taking the most recent of those offered a link forward in
    time to evidence the assessor never saw.
    """
    seen = getattr(held, 'inspections', None) if held is not None else None
    if not seen:
        return None
    cutoff = getattr(held, 'assessed_date', None)
    before = [i for i in seen
              if getattr(i, 'date', None) is not None
              and (cutoff is None or i.date <= cutoff)]
    if not before:
        return None
    return max(before, key=lambda i: i.date)


def _as_record(inspection, about):
    """
    One of Merit's linked inspections, as a record the window can open.

    It carries an id, a kind and a date and nothing about the joint, so the
    rest is taken from the assessment being read -- which is about the same
    joint by construction.
    """
    return workflow.Record(
        kind=workflow.INSPECTIONS,
        record_id=str(getattr(inspection, 'id', '') or ''),
        state=str(getattr(inspection, 'status', '') or ''),
        started=getattr(inspection, 'date', None),
        riser_id=about.riser_id, joint=about.joint, serial=about.serial,
        rig=about.rig, account=about.account,
        type_name=str(getattr(inspection, 'type', '') or '').title(),
        raised_by=str(getattr(inspection, 'inspector', '') or ''))


def _photo_api():
    """
    A client for fetching photographs, or None where there is no session.

    Built in the page's own context, because the strips fetch in background
    tasks which have no request to read a session out of.
    """
    photo_route()
    try:
        return MeritAPIClient(session.get_auth())
    except Exception as exc:
        logger.error(f"No session for photographs: {exc}")
        return None


def _waiting():
    with ui.column().classes('w-full items-center gap-2').style(
            'padding: 60px 0;'):
        ui.spinner(size='lg').props(f'color=primary')
        ui.label('Asking Merit for this record...').style(
            'font-size: 0.8rem; color: var(--text-muted);')


def _record_trouble(held: str):
    with ui.column().classes('w-full items-center gap-2').style(
            'padding: 50px 24px;'):
        ui.icon('cloud_off').style(
            f'font-size: 2rem; color: {palette.CONDITION[5]};')
        ui.label(held.replace('failed: ', 'Could not read it - ')).style(
            f'font-size: 0.8rem; color: {palette.CONDITION[5]};'
            'text-align: center; line-height: 1.5;')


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


def _inspection_page(held, record, api):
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

    parts_shown = [p for p in held.sub_components if _has_anything(p)]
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
        if parts:
            made.append((title, parts))
    spare = [p for end, parts in by_end.items() for p in parts
             if not any(end in keys for _t, keys in END_TABS)]
    if spare:
        made.append(('Other', spare))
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
    major = questions.inspection_kind(held.type) != questions.ANNUAL
    held_tab = {'end': made[0][0]}
    strip = ui.element('div').classes('rec-tabs w-full')
    body = ui.element('div').classes('rec-body w-full')

    def show(name: str):
        held_tab['end'] = name
        strip.clear()
        with strip:
            for title, parts in made:
                _end_tab(title, parts, title == name, show)
        body.clear()
        with body:
            for part in sorted(dict(made)[name], key=lambda p: -(p.grade or 0)):
                _component_card(part, api, major)
        ui.run_javascript('RecStrips.sweep()')

    show(made[0][0])


def _end_tab(title: str, parts, on: bool, pick):
    """One end of the riser, carrying the worst grade recorded on it."""
    worst = max((p.grade or 0) for p in parts) if parts else 0
    tab = ui.element('div').classes(f'rec-tab{" on" if on else ""}')
    with tab:
        ui.label(title)
        _grade(worst)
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


def _overall(held):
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


def part_anchor(name) -> str:
    """
    A name a component's section can be reached by.

    So the drawing can open a record at the part somebody clicked rather
    than at the top of a page of eight of them.
    """
    plain = re.sub(r'[^a-z0-9]+', '-', str(name or '').lower()).strip('-')
    return f'rec-part-{plain or "unnamed"}'


def _component_card(part, api, major: bool = False):
    """
    One sub-component, laid out as a page of a report.

    The photographs come first. They are the evidence for the grade in the
    heading, and they used to sit underneath four tables of readings where
    nobody scrolled to them. Then the inspector's note, then the numbers.
    """
    measured = _shown_readings(part)
    tint = (questions.CONDITION_COLOURS.get(part.grade, palette.FAINT)
            if part.was_graded and part.grade else palette.CONDITION_UNKNOWN)

    with ui.element('section').classes('rec-part w-full').props(
            f'id="{part_anchor(part.name)}"'):
        # Emitted whole. `ui.html` wraps whatever it is given in a div of
        # its own, and a block-level div between the flex row and the
        # heading took a line to itself, dropping the condition word onto
        # the next one.
        word = (questions.condition_words(part.grade) or 'Access not permitted'
                if part.was_graded else '')
        ui.html(
            f'<div class="rec-part-head">'
            f'{_grade_html(part.grade if part.was_graded else None, big=True)}'
            f'<h2 class="rec-part-name">{html.escape(part.name or "")}</h2>'
            + (f'<span class="rec-word" style="color:{tint}">'
               f'{html.escape(word)}</span>' if word else '')
            + '</div>').classes('w-full')

        if part.photographs and api is not None:
            holder = ui.element('div').classes('w-full')
            step_task(_fill_gallery(holder, part, api))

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


async def _fill_gallery(holder, part, api):
    """Photographs arrive after the window, so the window never waits."""
    try:
        with holder:
            holder.clear()
            await photo_gallery(part, api)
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
            and int(text) in questions.CONDITION_COLOURS):
        return f'<span class="gr g{int(text)}">{text}</span>'
    if text in FAILED:
        return f'<span class="rec-fail">{html.escape(text)}</span>'
    return f'<span class="rec-reading">{html.escape(text)}</span>'


ELEMENT_ORDER = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost',
                 'Hydraulic Line 1', 'Hydraulic Line 2')

SHORT_LIFE = 2.0


def _assessment_page(held, record, api=None):
    """
    What the assessment decided, and what it turns on.

    An inspection is a wall of readings; an assessment is a handful of
    decisions, and the first of them -- when this joint must next be looked at
    -- is the reason anybody opens the record. So it is the first thing on the
    page rather than the fourth row of a grid of eight dates.
    """
    with ui.element('div').classes('rec-body w-full'):
        _due_next(held)
        _cycle(held)
        _assessor_notes(held)
        _groups(held)
        _welds_table(held)
        _elements_table(held)
        _sent_back(held)


def _due_next(held):
    """The date the whole record exists to set."""
    if held.next_inspection is None:
        return
    kind = (held.next_inspection_type_name or '').title()
    with ui.element('div').classes('rec-sec'):
        ui.label('Next inspection due').classes('rec-block-title')
        with ui.element('div').classes('rec-due'):
            ui.label(_long_date(held.next_inspection)).classes('rec-due-date')
            if kind:
                ui.label(kind).classes('rec-due-kind')


def _cycle(held):
    """The dates either side of it, and the figure that set the interval."""
    dates = [(name, when) for name, when in
             (('next major', held.next_major_inspection),
              ('next choke and kill', held.next_ck_inspection),
              ('last major', held.last_major_inspection),
              ('last annual', held.last_annual_inspection),
              ('last choke and kill', held.last_ck_inspection))
             if when is not None]
    if not dates:
        return
    with ui.element('div').classes('rec-sec'):
        ui.label('Major inspection cycle').classes('rec-block-title')
        with ui.element('div').classes('rec-cycle'):
            for name, when in dates:
                with ui.element('div'):
                    ui.label(_long_date(when)).classes('rec-cycle-v')
                    ui.label(name).classes('rec-cycle-k')
        _driver(held)


def _shortest_life(held):
    """
    The element with the least life left, which is what sets the interval.

    Merit sends no interval of its own -- it sends a remaining life per
    element -- so this is worked out here rather than read off the record.
    """
    left = [(anomaly.remaining_life, anomaly.part)
            for anomaly in held.anomalies
            if anomaly.remaining_life is not None]
    left += [(weld.life, f'weld {weld.name}') for weld in held.welds
             if weld.life is not None]
    return min(left) if left else None


def _driver(held):
    """One sentence: how long is left, and on what."""
    shortest = _shortest_life(held)
    if shortest is None:
        return
    years, part = shortest
    tint = palette.CONDITION[5] if years <= SHORT_LIFE else palette.MUTED
    with ui.element('div').classes('rec-drive'):
        ui.html(
            f'Shortest remaining life on the joint: '
            f'<span style="font-weight:600;color:{tint}">'
            f'{html.escape(_years(years))}</span>, on '
            f'{html.escape(part.lower())}.')


def _assessor_notes(held):
    if not (held.notes or '').strip():
        return
    with ui.element('div').classes('rec-sec'):
        ui.label('Notes').classes('rec-block-title')
        ui.label(held.notes.strip()).classes('rec-notes').style('margin: 0;')


def _groups(held):
    """The three groups Merit grades as wholes."""
    groups = held.group_statuses
    if not groups:
        return
    with ui.element('div').classes('rec-sec'):
        ui.label('Summary conditions').classes('rec-block-title')
        with ui.element('div').classes('rec-groups'):
            for name, grade in groups:
                with ui.element('div').classes('rec-group'):
                    _grade(grade)
                    ui.label(name).classes('rec-group-k')


def _welds_table(held):
    recorded = [weld for weld in held.welds if weld.is_recorded]
    if not recorded:
        return
    rows = [(f'Weld {weld.name}',
             [_grade_html(weld.condition), '', _life_html(weld.life)])
            for weld in recorded]
    _elements('Welds', ('Weld', 'Condition', '', 'Remaining life'), rows)


def _elements_table(held):
    """Every line on the joint, both ends, and what is left in it."""
    by_name = {anomaly.part: anomaly for anomaly in held.anomalies}
    order = [name for name in ELEMENT_ORDER if name in by_name]
    order += [name for name in by_name if name not in ELEMENT_ORDER]

    rows = []
    for name in order:
        anomaly = by_name[name]
        if (anomaly.box is None and anomaly.pin is None
                and anomaly.remaining_life is None):
            continue
        rows.append((name, [_grade_html(anomaly.box), _grade_html(anomaly.pin),
                            _life_html(anomaly.remaining_life)]))
    if not rows:
        return
    _elements('Main tube and aux lines',
              ('Component', 'Box', 'Pin', 'Remaining life'), rows,
              note=_elements_note(held))


def _elements_note(held) -> str:
    """What is missing from the column, and why, so a blank is not a doubt."""
    said = []
    if any(a.remaining_life is None and a.part.startswith('Hydraulic')
           for a in held.anomalies):
        said.append('Hydraulic lines are never scanned, so they carry no '
                    'remaining life.')
    return ' '.join(said)


def _elements(title: str, headers, rows, note: str = ''):
    """
    One table of elements: a name, some grades, and a life on the right.

    Each row carries the same anchor an inspection's component section does,
    so clicking a line on the drawing lands on that line here too. An
    assessment has no component pages -- remaining life is a row in a table,
    which is the whole of what it has to say about a line.
    """
    head = ''.join(f'<th>{html.escape(h)}</th>' for h in headers[1:])
    body = ''.join(
        f'<tr id="{part_anchor(name)}"><td>{html.escape(name)}</td>'
        + ''.join(f'<td>{cell}</td>' for cell in cells) + '</tr>'
        for name, cells in rows)
    with ui.element('div').classes('rec-sec'):
        ui.label(title).classes('rec-block-title')
        ui.html(f'<table class="rec-table elements">'
                f'<thead><tr><th>{html.escape(headers[0])}</th>{head}</tr>'
                f'</thead><tbody>{body}</tbody></table>').classes('w-full')
        if note:
            ui.label(note).classes('rec-footnote')


def _life_html(years) -> str:
    """Years left, or a word saying why there are none."""
    if years is None:
        return '<span class="rec-life unscanned">not scanned</span>'
    is_short = ' is_short' if years <= SHORT_LIFE else ''
    tint = f' style="color:{palette.CONDITION[5]}"' if is_short else ''
    return (f'<span class="rec-life{is_short}"{tint}>'
            f'{html.escape(_years(years))}</span>')


def _years(years) -> str:
    return f'{years:g} yr'


def _sent_back(held):
    """Why an assessment was returned, and what was asked."""
    if not (held.is_rejected or held.rejection_notes):
        return
    reason = (held.rejection_reason or '').strip().lower()
    tint = palette.CONDITION[5]
    with ui.element('div').classes('rec-sec'):
        with ui.element('div').classes('rec-sent-back'):
            ui.label('Returned to the assessor'
                     + (f' - reason: {reason}' if reason else '')).classes(
                'rec-sent-back-why').style(f'color: {tint};')
            if held.rejected_by:
                ui.label(f'raised by {held.rejected_by[:8]}').classes(
                    'rec-sent-back-who')
        if held.rejection_notes:
            ui.label(held.rejection_notes.strip()).classes(
                'rec-sent-back-note').style(f'border-left: 2px solid {tint};')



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
              .replace('/* FAIL */',
                       questions.CONDITION_COLOURS.get(5, palette.CONDITION[5])))


