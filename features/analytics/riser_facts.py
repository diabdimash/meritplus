"""
What a joint is, as opposed to how it is drawn.

The riser row carries a joint's dates and its condition and nothing else. Its
length, whether it has buoyancy, the remaining life of each of its lines and
the grade each end was left at all live behind a request apiece -- getRiser
for the shape, getAssessment for the readings -- so they are asked for one
joint at a time, when somebody opens one, and kept.

Length and buoyancy never change, so they are kept on disk between sessions.
The readings do change, so they are kept only while the page is open.

Nothing here draws anything. `joint_icon` and `record_view` both read from
here, and neither reads from the other.
"""
import asyncio
import contextlib
import html
import io
import json
import re
import threading
import time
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
from ui import palette
from ui.inspection_form import LOUD_GRADES, grade_rules  # noqa: F401
from ui.tasks import step_task


VARIANTS = {'D': 'Workspace'}

LABEL_W = 13.0          # the rig's name
GUTTER = 7.0            # everything already overdue, piled up
AXIS = LABEL_W + GUTTER  # where the months begin

MONTHS = 18

OPEN_SPAN = 6.0


def refresh(state: dict):
    """Rebuild the pictures, leaving the date bar above them alone."""
    (state.get('proto_refresh') or state.get('redraw') or (lambda: None))()


SHAPES_FILE = settings.DATA_DIR / 'riser_shapes.json'


def _shapes() -> dict:
    """Everything already known about riser shapes, from disk."""
    try:
        return json.loads(SHAPES_FILE.read_text(encoding='utf-8'))
    except Exception:
        return {}


#: One writer at a time. The file is the whole process's -- every user's
#: sweep keeps to it -- and the writes now happen in worker threads, where a
#: sweep cancelled mid-write and the next one starting could otherwise
#: interleave two copies into one file.
_SHAPES_WRITE = threading.Lock()


def _keep_shapes(known: dict):
    try:
        with _SHAPES_WRITE:
            SHAPES_FILE.parent.mkdir(parents=True, exist_ok=True)
            SHAPES_FILE.write_text(json.dumps(known, indent=1), encoding='utf-8')
    except Exception as exc:
        logger.error(f"Could not keep riser shapes: {exc}")


async def _keep_shapes_soon(known: dict):
    """
    Keep the shapes from a worker, from a copy taken now.

    A fleet's shapes are a few hundred kilobytes of JSON, and the sweep wrote
    them on the event loop after every batch. The copy is taken here, on the
    loop, so the worker serialises a dict nothing else is adding to.
    """
    await asyncio.to_thread(_keep_shapes, dict(known))


def timed(api, name: str):
    """
    Time this stretch if the client can, and do nothing if it cannot.

    Measuring must not be able to break the thing it measures. A client
    without a ledger -- a stand-in, an older one -- threw here, the fetch was
    swallowed by its own error handling, and a joint opened with no line
    conditions and no remaining life because of a timer.
    """
    from contextlib import nullcontext
    held = getattr(api, 'timing', None)
    return held.span(name) if held is not None else nullcontext()


def shared_client(state: dict):
    """
    The read's own client where there is one, a fresh one otherwise.

    Not for the connection: for the timings. Every per-joint fetch built its
    own client, so its ledger went out of scope with it and the cost of
    opening a joint -- a getRiser and a getAssessment apiece -- was the one
    thing the page could not measure about itself.
    """
    held = state.get('api')
    if held is not None:
        return held
    return MeritAPIClient(session.get_auth())


async def learn_shape(state: dict, riser_id: str) -> bool:
    """
    One joint's length and buoyancy, now, because somebody asked for it.

    Jumps the queue: a joint that has been clicked is the one on screen, and
    waiting for a background sweep to reach it in its own time is the kind of
    delay that makes a page feel broken.
    """
    known = state.setdefault('proto_shapes', _shapes())
    if not riser_id or riser_id in known:
        return False
    try:
        api = shared_client(state)
        with timed(api, 'One joint'):
            raw = await asyncio.to_thread(api.get_riser_info, riser_id)
    except Exception as exc:
        logger.error(f"Could not read riser {riser_id}: {exc}")
        return False
    known[riser_id] = _shape_from(raw)
    state['proto_shapes_dirty'] = True
    return True


def _shape_from(raw) -> dict:
    body = (raw or {}).get('riser') if isinstance(raw, dict) else None
    if not isinstance(body, dict):
        body = raw if isinstance(raw, dict) else {}
    return {'length': body.get('length'), 'buoyancy': body.get('buoyancy'),
            'waterDepth': body.get('waterDepth')}


#: Seconds between redraws while the sweep runs. A redraw of a 4,000-joint
#: fleet is ~0.4 s of the event loop, and redrawing after every batch of
#: twelve was some three hundred and thirty of them: two minutes of every
#: browser on the server waiting, to move a few pup marks at a time. Every
#: few seconds the marks still visibly arrive.
REDRAW_EVERY = 4.0

#: Seconds between keeping the shapes on disk while the sweep runs. The
#: cache is for the next visit; losing the last few seconds of it to a
#: crash costs a few requests, not an answer.
KEEP_EVERY = 15.0


async def keep_learning(state: dict, auth, redraw=None, batch: int = 12,
                        alive=None):
    """
    Learn the rest of the fleet's shapes in the background, a few at a time.

    This used to run to completion before the page appeared, which for a rig
    nobody had read before meant a hundred and forty requests of dead time --
    the page was already useful and was being held back to tell it something
    it could perfectly well say later.

    So it drips. Batches land, the fleet redraws every few seconds with those
    joints now marked correctly, and the sweep goes on. The cache keeps
    whatever was learned, so a second attempt resumes rather than restarting.

    `alive` says whether the page is still there. Nothing cancels this when a
    browser goes away for good, so it used to read the whole fleet for a page
    nobody had, then die about thirty seconds later redrawing into a deleted
    client -- an unhandled exception in a task. It is asked between requests,
    and the sweep stops quietly, keeping what it learned, once it says no.
    """
    # `auth` is handed in rather than read here: this runs as a background
    # task, and a background task has no request context to take the browser's
    # session from -- exactly the fault that twice made a fetch report that
    # Merit would not answer when Merit had never been asked.
    known = state.setdefault('proto_shapes', _shapes())
    still = alive or (lambda: True)
    api = None
    clock = time.monotonic
    drawn = kept = clock()
    unseen = unkept = False        # learned since the last redraw / keep
    try:
        while still():
            wanted = [joint.riser_id
                      for rig in (state.get('rigs') or ())
                      for joint in rig.joints
                      if joint.riser_id and joint.riser_id not in known]
            if not wanted:
                break
            if api is None:
                api = MeritAPIClient(auth)
            for riser_id in wanted[:batch]:
                if not still():
                    break
                try:
                    raw = await asyncio.to_thread(api.get_riser_info, riser_id)
                except Exception as exc:
                    logger.error(f"Stopped learning riser shapes: {exc}")
                    return
                known[riser_id] = _shape_from(raw)
                unseen = unkept = True
            if not still():
                break
            if unkept and clock() - kept >= KEEP_EVERY:
                await _keep_shapes_soon(known)
                kept, unkept = clock(), False
            if redraw and unseen and clock() - drawn >= REDRAW_EVERY:
                redraw()
                drawn, unseen = clock(), False
            # Let the page breathe between batches: this is enrichment and
            # must never compete with somebody clicking something.
            await asyncio.sleep(0.15)
        # The last of it, drawn once, while there is still a page to draw on.
        if redraw and unseen and still():
            redraw()
    finally:
        if unkept:
            # Kept even when the page has gone or the sweep was cancelled:
            # what was learned is true of the joints, not of the page.
            # Shielded from a second cancellation so the write is not torn.
            try:
                await asyncio.shield(_keep_shapes_soon(known))
            except asyncio.CancelledError:
                pass


def shape_of(state: dict, joint) -> dict:
    """What is known about this joint's build, from the cache or a detail."""
    held = (state.get('proto_shapes') or {}).get(joint.riser_id)
    if held:
        return held
    riser = (state.get('proto_riser') or {}).get(joint.riser_id)
    if riser is None:
        return {}
    return {'length': getattr(riser, 'length', None),
            'buoyancy': 1 if getattr(riser, 'has_buoyancy', False) else 0}


async def fetch_assessment(state: dict, riser_id: str) -> bool:
    """
    The full assessment for one joint. One request, only when asked.

    Returns whether anything changed, so the caller knows to redraw.

    The riser row carries the soonest next date and its type. The next major
    and next annual on their own clocks, the remaining life of each component,
    and the condition the assessment left the riser in are all here and
    nowhere else -- and asking for a fleet would be one request per joint.

    The assessment's id comes from rows already read for the workflow view, so
    finding which assessment to ask about costs nothing.
    """
    if not riser_id:
        return False
    cache = state.setdefault('proto_assess', {})
    if riser_id in cache:
        return False

    mine = sorted((r for r in (state.get('records') or ())
                   if r.kind == workflow.ASSESSMENTS and r.riser_id == riser_id),
                  key=lambda r: r.started or datetime.min, reverse=True)
    if not mine:
        cache[riser_id] = 'none'
        return True
    newest = mine[0]

    cache[riser_id] = 'asking'
    try:
        api = shared_client(state)
        with timed(api, 'One joint'):
            raw = await asyncio.to_thread(api.get_assessment,
                                          newest.record_id)
            held = (Assessment.from_merit(raw) if raw else
                    'failed: Merit returned nothing - see the log for the '
                    'status')
            cache[riser_id] = held
            if raw and getattr(held, 'riser', None) is not None:
                state.setdefault('proto_riser', {})[riser_id] = held.riser
            if isinstance(held, Assessment):
                await _older_life(state, api, held, mine[1:])
    except Exception as exc:
        logger.error(f"Could not read assessment for {riser_id}: {exc}")
        # The reason, not just the fact. "Merit would not answer" sent me
        # hunting the URL when the fault was that a background task had no
        # browser session to authenticate with.
        cache[riser_id] = f'failed: {type(exc).__name__}: {exc}'[:160]
    return True


BY_JOINT, BY_URGENCY = 'joint', 'urgency'


BARE = palette.FAINT

WANTED_FIELDS = (
    ('nextInspectionDate', 'the soonest next date'),
    ('nextInspectionType', 'which kind that date is'),
    ('nextMajorInspectionDate', 'next major, on its own clock'),
    ('nextStandardInspectionDate', 'next annual, on its own clock'),
    ('presentRiserStatus', 'the condition the assessment left it in'),
    ('mainTubeRemainingLife', 'remaining life, main tube'),
)

STATE_TINT = dict(palette.WORKFLOW)

PUP_UNDER_FT = 90.0


async def _older_life(state: dict, api, newest, older):
    """
    Walk back for remaining life, but only if the newest measured none.

    An assessment that recorded a life for any line is the answer, and the
    lines it left blank stay blank -- the hydraulics are routinely never
    scanned, and filling them from an older examination would put figures
    from two different years on one picture without saying so.

    Bounded at a few: this is a fallback for a joint whose newest assessment
    is silent, not a search of its whole history.
    """
    if any(a.remaining_life is not None for a in newest.anomalies):
        return
    detail = state.setdefault('proto_detail', {})
    for record in older[:3]:
        if record.record_id in detail:
            continue
        try:
            raw = await asyncio.to_thread(api.get_assessment, record.record_id)
        except Exception as exc:
            logger.error(f"Could not read older assessment: {exc}")
            return
        if not raw:
            continue
        held = Assessment.from_merit(raw)
        detail[record.record_id] = held
        if any(a.remaining_life is not None for a in held.anomalies):
            return


def per_line(state: dict, joint):
    """
    Each auxiliary line's box grade, pin grade and remaining life.

    Both ends are kept apart rather than reduced on the way in. A choke line at
    box 3 and pin 4 is a pin job, and collapsing that to "4" the moment it is
    read throws away which end somebody has to go and look at.

    Read from both records. The assessment carries a box and pin grade per part
    plus the remaining life; the inspection carries the same parts again as
    sub-components, named by end. The assessment wins on grades where they
    overlap, being the considered judgement rather than the raw finding, and it
    is the only source of remaining life.
    """
    lines = {}

    def slot(part):
        return lines.setdefault(part, {'box': None, 'pin': None, 'life': None})

    belongs = {r.record_id: r.riser_id for r in (state.get('records') or ())}
    for record_id, held in (state.get('proto_detail') or {}).items():
        if not isinstance(held, Inspection):
            continue
        if belongs.get(record_id) != joint.riser_id:
            continue
        for part in held.sub_components:
            if part.grade is None:
                continue
            end = ('box' if 'box' in (part.component or '').lower()
                   else 'pin' if 'pin' in (part.component or '').lower() else None)
            if end is None:
                continue
            held_slot = slot(part.name)
            if held_slot[end] is None or part.grade > held_slot[end]:
                held_slot[end] = part.grade

    held = (state.get('proto_assess') or {}).get(joint.riser_id)
    if isinstance(held, Assessment):
        for anomaly in held.anomalies:
            held_slot = slot(anomaly.part)
            if anomaly.box is not None:
                held_slot['box'] = anomaly.box
            if anomaly.pin is not None:
                held_slot['pin'] = anomaly.pin

    for anomaly in _life_source(state, joint):
        if anomaly.remaining_life is not None:
            slot(anomaly.part)['life'] = anomaly.remaining_life
    return lines


def _life_source(state: dict, joint):
    """
    The one assessment whose remaining life is used, whole.

    If the newest assessment recorded a life for any line, that assessment is
    the answer and the lines it left blank stay blank. Filling those from an
    older one would put figures from two different examinations on the same
    picture, and a reader comparing a choke line against a main tube would be
    comparing across years without being told.

    Only when the newest recorded nothing at all does an older one stand in --
    an assessment that measured no lives is silent rather than authoritative.
    """
    held, _record = life_source(state, joint)
    return held.anomalies if held is not None else ()


def life_source(state: dict, joint):
    """
    The assessment the drawing's remaining life came from, and its record.

    Both, because the figure and the record behind it can be years apart.
    The Life view opened the newest assessment whatever it was showing, so
    a joint whose latest examination measured nothing put an older year's
    figures on the picture and then opened a record with no mention of
    them -- which reads as the window having lost the number that was
    clicked.

    None where no assessment measured a life at all.
    """
    for held, record in _assessments_newest_first(state, joint):
        if any(a.remaining_life is not None for a in held.anomalies):
            return held, record
    return None, None


def _assessments_newest_first(state: dict, joint):
    """
    Every assessment fetched for this joint, newest first, with its record.

    The record comes along because a caller that wants to open one needs
    it, and this is the only place that knows which of them was chosen.
    The newest is cached by riser rather than by record id, so its record
    is looked up the same way `fetch_assessment` found it.
    """
    belongs = {r.record_id: r for r in (state.get('records') or ())}
    mine = sorted((r for r in (state.get('records') or ())
                   if r.kind == workflow.ASSESSMENTS
                   and r.riser_id == joint.riser_id),
                  key=lambda r: r.started or datetime.min, reverse=True)
    found = []
    newest = (state.get('proto_assess') or {}).get(joint.riser_id)
    if isinstance(newest, Assessment):
        found.append((newest.assessed_date or datetime.min, newest,
                      mine[0] if mine else None))
    for record_id, held in (state.get('proto_detail') or {}).items():
        if not isinstance(held, Assessment):
            continue
        record = belongs.get(record_id)
        if record is None or record.riser_id != joint.riser_id:
            continue
        if any(held is other for _when, other, _r in found):
            continue
        found.append((held.assessed_date or datetime.min, held, record))
    found.sort(key=lambda one: one[0], reverse=True)
    return [(held, record) for _when, held, record in found]


def grade_of(line, side: str):
    """The grade for the end being looked at, or the worse of the two."""
    if line is None:
        return None
    if side == 'box':
        return line['box']
    if side == 'pin':
        return line['pin']
    both = [g for g in (line['box'], line['pin']) if g is not None]
    return max(both) if both else None


def is_pup(state: dict, joint) -> bool:
    """
    Whether this joint is a pup, where that is known.

    Answered from the shape cache, which is filled once per joint ever, so it
    is known for the whole rack rather than only for whatever somebody has
    clicked. Unknown is drawn as an ordinary joint rather than guessed at: a
    standard joint wrongly marked as a pup would be asserting it has no
    buoyancy, and that is a claim about the hardware.
    """
    length = shape_of(state, joint).get('length')
    return length is not None and length < PUP_UNDER_FT


def short(label: str) -> str:
    """The part of a joint number that tells joints apart."""
    tail = str(label or '').split('-')[-1].strip()
    return (tail[-4:] if tail else '·') or '·'


CROWDED = 34

LANE_PX = 880


def date(moment):
    return '-' if moment is None else f'{moment:%d %b %y}'


def buoyant(state: dict, joint) -> bool:
    """
    Whether Merit says this joint carries buoyancy.

    A flag and nothing more: Merit records no rating anywhere -- every
    `numberOfBuoyancyModules` seen is null, and the figure on a COS letter
    comes from the certificate data instead.
    """
    return shape_of(state, joint).get('buoyancy') == 1



# The grade rules moved with the form they dress, to ui/inspection_form.py.
# Re-exported here because this module's own callers and tests ask for them
# by these names, and one definition is the point of the move.


