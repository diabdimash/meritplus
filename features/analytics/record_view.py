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
from features.analytics import merit, questions, stages, todo, workflow
from features.analytics.riser_facts import date, shared_client
from ui import palette
# The inspection half of this window lives in ui/ now, because Gap Analysis
# opens the same form. What stays here is the frame around it -- the dialog,
# the bar, the head, the foot -- and the assessment page, which are this
# page's own. The stylesheet dresses all three and comes from there too.
from ui.inspection_form import (CSS, ONE_WIDE, PAIR_WIDE, PaneFacts,
                                grade_chip, grade_chip_html,
                                inspection_page, paired_pages, part_anchor,
                                photo_api, worst_of)
from ui.photos import photo_route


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
    # The one before it, where somebody has asked for the comparison. Read
    # here rather than inside the drawing so the window knows how wide to be
    # before it is built: a card cannot be widened once it is on the page.
    older, older_record = _paired_with(state, record, is_inspection)
    wide = PAIR_WIDE if older is not None else ONE_WIDE
    with ui.dialog() as dialog, ui.card().classes('rec p-0').style(
            f'width: {wide}px; max-width: 96vw; max-height: 94vh;'
            'border: 1px solid var(--rec-edge); border-radius: 10px;'
            'box-shadow: 0 14px 38px rgba(26,29,33,.15),'
            ' 0 2px 6px rgba(26,29,33,.06); overflow: hidden;'):
        with ui.column().classes('w-full gap-0').style('max-height: 94vh;'):
            _record_bar(dialog, is_inspection)
            _record_head(record, held, said, is_inspection,
                         paired=older is not None)

            if held in (None, 'asking'):
                _waiting()
            elif isinstance(held, str):
                _record_trouble(held)
            elif isinstance(held, Inspection) and older is not None:
                paired_pages(
                    held, older if isinstance(older, Inspection) else None,
                    photo_api(), _pane_facts(record),
                    _pane_facts(older_record))
            elif isinstance(held, Inspection):
                inspection_page(held, photo_api())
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
    worst, _carriers = worst_of(held)
    if not worst:
        return
    tint = questions.CONDITION_COLOURS.get(worst, palette.FAINT)
    with ui.element('div').classes('rec-overall'):
        grade_chip(worst, big=True)
        ui.label(questions.condition_words(worst) or '').style(
            f'font-size: .86rem; font-weight: 600; color: {tint};')
        ui.label('Overall condition').classes('rec-label')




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


def _pane_facts(record) -> PaneFacts:
    """One inspection as its own column describes it."""
    return PaneFacts(when=_long_date(record.started),
                     kind=record.type_name or '',
                     state=str(record.state or '').title(),
                     inspector=record.raised_by or '',
                     approved_by=record.finished_by or '')


def _record_head(record, held, said: str, is_inspection: bool,
                 paired: bool = False):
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

        # Not in a pair. These are about one inspection -- who did it, who
        # signed it off, when -- and a window holding two showed the newer
        # one's above both columns and the older one's above neither, so
        # the head described one of the two records under it. In a pair
        # each column carries its own; see `pane_head`.
        if not paired:
            with ui.element('div').classes('rec-facts'):
                for label, value in _record_facts(record, held,
                                                  is_inspection):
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
        grade_chip(grade, big=True)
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
        _compare_button(state, record, held)
        ui.html('<button class="rec-btn go" type="button">Close</button>').on(
            'click', dialog.close)


def _previous_inspection(state: dict, record):
    """
    The inspection before this one on the same riser, or None.

    Out of the rows already read for the workflow view, so finding it costs
    nothing. Rejected records are skipped for the reason the comparison
    itself skips them: a rejected finding is one somebody threw out, and
    comparing against it reports damage that was decided not to be there.
    """
    if record is None or record.kind != workflow.INSPECTIONS:
        return None
    mine = sorted((one for one in (state.get('records') or ())
                   if one.kind == workflow.INSPECTIONS
                   and one.riser_id == record.riser_id
                   and one.state != 'REJECTED'),
                  key=lambda one: one.started or datetime.min, reverse=True)
    for index, one in enumerate(mine):
        if one.record_id == record.record_id:
            return mine[index + 1] if index + 1 < len(mine) else None
    # Not in the list at all -- opened from somewhere that holds a record
    # the workflow read did not. The newest that is not this one is still
    # the right answer.
    return next((one for one in mine
                 if one.record_id != record.record_id), None)


def _paired_with(state: dict, record, is_inspection: bool):
    """
    The inspection this window is paired with, and the record naming it.

    None unless somebody has asked: the pair is a mode the window is put
    into, not what it does by default. Two forms at once is a wider window
    and twice the reading, and most of the time one is what was wanted.
    """
    if not is_inspection or record is None:
        return None, None
    wanted = (state.get('proto_pair') or {}).get(record.record_id)
    if not wanted:
        return None, None
    older = (state.get('proto_detail') or {}).get(wanted.record_id)
    if older in (None, 'asking'):
        return None, None
    return older, wanted


def _compare_button(state: dict, record, held):
    """
    Put the window into its paired mode, or take it out again.

    Only for an inspection, and only where there is an earlier one to
    compare against. A button that explains it is disabled is better than
    one that is missing, so where a joint has been inspected once it says
    so rather than leaving somebody to wonder where the button went.
    """
    if not isinstance(held, Inspection):
        return
    if (state.get('proto_pair') or {}).get(record.record_id):
        ui.html('<button class="rec-btn rec-btn-sm rec-btn-right" '
                'type="button">Stop comparing</button>').on(
            'click', lambda _e: _stop_comparing(state, record))
        return
    previous = _previous_inspection(state, record)
    if previous is None:
        ui.html('<button class="rec-btn rec-btn-sm rec-btn-right" '
                'type="button" disabled title="This joint has no earlier '
                'inspection on the rigs that are loaded">Compare with '
                'previous</button>')
        return
    button = ui.html('<button class="rec-btn rec-btn-sm rec-btn-right" '
                     'type="button">Compare with previous</button>')

    # Handed to `.on` as a coroutine function, not started with `step_task`.
    # NiceGUI awaits an event handler inside the client's context, so the
    # dialog this ends in has a slot to be built in. Detached into a
    # background task it had none: "the slot stack for this task is empty",
    # raised from ui.dialog(), with the window never appearing.
    async def go(_event=None):
        await _compare(state, record, previous)

    button.on('click', go)


def _stop_comparing(state: dict, record):
    (state.get('proto_pair') or {}).pop(record.record_id, None)
    record_window(state, record)


async def _compare(state: dict, record, previous):
    """Read the earlier inspection, then rebuild the window around both."""
    state.setdefault('proto_pair', {})[record.record_id] = previous
    if previous.record_id not in (state.get('proto_detail') or {}):
        await load_record(state, previous)
    record_window(state, record)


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
                    grade_chip(grade)
                    ui.label(name).classes('rec-group-k')


def _welds_table(held):
    recorded = [weld for weld in held.welds if weld.is_recorded]
    if not recorded:
        return
    rows = [(f'Weld {weld.name}',
             [grade_chip_html(weld.condition), '', _life_html(weld.life)])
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
        rows.append((name, [grade_chip_html(anomaly.box), grade_chip_html(anomaly.pin),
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





