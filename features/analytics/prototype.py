"""
PROTOTYPE -- the workspace. Throwaway, but the one that survived.

Reached with ?variant=D on /analytics. The real page is untouched underneath;
this sits beside it until it earns its place.

Three earlier variants -- a bare fleet map, a bare time swarm, and a
query-first page with no dashboard at all -- have been deleted. Two of their
ideas are here, joined: space (where the trouble is) and time (when it lands).
The third was interesting and nobody wanted it.

What this is trying to be:

  * A joint looks like a joint. A coloured square is an abstraction nobody
    asked for; a riser joint seen from the side -- two flanges and a tube --
    is the thing itself, and a fleet of them reads as a rack of pipe rather
    than a heatmap.

  * Nothing overlaps. The first timeline scattered dots with a random offset
    and they piled on top of each other, so a dense month looked like a
    sparse one. They are now packed by a rule that guarantees clear air
    between them.

  * Merit's own numbers are folded away. They are for quoting down a phone,
    which is a different job from working, and open by default they were the
    first thing in the way.

  * Detail is asked for, not fetched wholesale. Clicking a joint costs one
    request and gives what the riser row will never carry: the next major and
    next annual on their own clocks, remaining life, and the condition the
    assessment left it in.
"""

import asyncio
import json
import re
from datetime import datetime, timedelta
from typing import Dict, Optional

import contextlib
import html
import io
import uuid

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

#: Only one variant left. Kept as a dict so the URL contract does not change.
VARIANTS = {'D': 'Workspace'}

#: The timeline is three bands across, in percent. The rig name had been
#: sitting on top of the overdue column because both started at nought; it now
#: has a column of its own and nothing overlaps anything.
LABEL_W = 13.0          # the rig's name
GUTTER = 7.0            # everything already overdue, piled up
AXIS = LABEL_W + GUTTER  # where the months begin

MONTHS = 18

#: How many ordinary months wide an opened month becomes. The columns are
#: shared out of a fixed width, so opening one narrows the rest rather than
#: covering them -- growing a cell over its neighbours hid the very months
#: somebody had opened it to compare against.
OPEN_SPAN = 6.0


# ============================================================== clicking

def _refresh(state: dict):
    """Rebuild the pictures, leaving the date bar above them alone."""
    (state.get('proto_refresh') or state.get('redraw') or (lambda: None))()


# ================================ what a joint is, as opposed to how it is

#: Length and buoyancy never change, so they are asked for once ever and kept.
#: Merit puts them only on getRiser, one request per joint, which is far too
#: much to spend on every read and nothing at all to spend once.
SHAPES_FILE = settings.DATA_DIR / 'riser_shapes.json'


def _shapes() -> dict:
    """Everything already known about riser shapes, from disk."""
    try:
        return json.loads(SHAPES_FILE.read_text(encoding='utf-8'))
    except Exception:
        return {}


def _keep_shapes(known: dict):
    try:
        SHAPES_FILE.parent.mkdir(parents=True, exist_ok=True)
        SHAPES_FILE.write_text(json.dumps(known, indent=1), encoding='utf-8')
    except Exception as exc:
        logger.error(f"Could not keep riser shapes: {exc}")


def _timed(api, name: str):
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


def _shared_client(state: dict):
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
        api = _shared_client(state)
        with _timed(api, 'One joint'):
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


async def keep_learning(state: dict, auth, redraw=None, batch: int = 12):
    """
    Learn the rest of the fleet's shapes in the background, a few at a time.

    This used to run to completion before the page appeared, which for a rig
    nobody had read before meant a hundred and forty requests of dead time --
    the page was already useful and was being held back to tell it something
    it could perfectly well say later.

    So it drips. A batch lands, the fleet redraws with those joints now marked
    correctly, and the next batch starts. Cancelling is a matter of the page
    going away; the cache keeps whatever was learned before that, so a second
    attempt resumes rather than restarting.
    """
    # `auth` is handed in rather than read here: this runs as a background
    # task, and a background task has no request context to take the browser's
    # session from -- exactly the fault that twice made a fetch report that
    # Merit would not answer when Merit had never been asked.
    known = state.setdefault('proto_shapes', _shapes())
    api = None
    while True:
        wanted = [joint.riser_id
                  for rig in (state.get('rigs') or ())
                  for joint in rig.joints
                  if joint.riser_id and joint.riser_id not in known]
        if not wanted:
            break
        if api is None:
            api = MeritAPIClient(auth)
        for riser_id in wanted[:batch]:
            try:
                raw = await asyncio.to_thread(api.get_riser_info, riser_id)
            except Exception as exc:
                logger.error(f"Stopped learning riser shapes: {exc}")
                _keep_shapes(known)
                return
            known[riser_id] = _shape_from(raw)
        _keep_shapes(known)
        if redraw:
            redraw()
        # Let the page breathe between batches: this is enrichment and must
        # never compete with somebody clicking something.
        await asyncio.sleep(0.15)


def _shape_of(state: dict, joint) -> dict:
    """What is known about this joint's build, from the cache or a detail."""
    held = (state.get('proto_shapes') or {}).get(joint.riser_id)
    if held:
        return held
    riser = (state.get('proto_riser') or {}).get(joint.riser_id)
    if riser is None:
        return {}
    return {'length': getattr(riser, 'length', None),
            'buoyancy': 1 if getattr(riser, 'has_buoyancy', False) else 0}


# ================================== the one thing the riser row cannot say

async def _fetch_assessment(state: dict, riser_id: str) -> bool:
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
        api = _shared_client(state)
        with _timed(api, 'One joint'):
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


# ============================================================= the layout

# ============================================== the inventory, by condition

def _arm_labels(cx, cy, tube, reach, texts, size, weight, colour):
    """
    A word or a letter on the end of each arm of the star.

    Placed by continuing the line the circle already sits on, so the name and
    the thing it names point the same way and no leader is needed to join
    them. Returns the marks and the box they occupy, because a label that
    runs off the edge of a hand-picked viewBox is how "Hydraulic 1" became
    "ydraulic 1".
    """
    import math

    marks = []
    left = right = cx
    top = bottom = cy
    for label, angle in texts:
        at = math.radians(angle)
        tx = cx + tube * reach * math.cos(at)
        ty = cy - tube * reach * math.sin(at)
        anchor = ('middle' if abs(math.cos(at)) < 0.35
                  else 'start' if math.cos(at) > 0 else 'end')
        pad = 0 if anchor == 'middle' else (4 if anchor == 'start' else -4)
        x = tx + pad
        marks.append(
            f'<text x="{x:.1f}" y="{ty + size * 0.36:.1f}" '
            f'text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{colour}">{label}</text>')

        # Roughly how wide the text is, so the box can be sized from it.
        wide = len(label) * size * 0.56
        span = (0, wide) if anchor == 'start' else (
            (wide, 0) if anchor == 'end' else (wide / 2, wide / 2))
        left = min(left, x - span[0])
        right = max(right, x + span[1])
        top = min(top, ty - size)
        bottom = max(bottom, ty + size)
    return marks, (left, right, top, bottom)


BY_JOINT, BY_URGENCY = 'joint', 'urgency'


# ============================================================== the rack

#: The auxiliary lines around the main tube, as Merit names them, with the
#: bore each one actually has. Taken from a riser row's auxiliaryLines: choke
#: and kill are 6.5", mud boost 5", the two hydraulics 2.88". Drawing them all
#: the same size would make the picture tidier and wrong.
#: Where each auxiliary line sits on the flange, as (label, anomaly part,
#: radius, angle). Laid out the way the joint is actually built: choke and
#: kill facing each other on the sides at the same size, the booster smaller
#: at the top, and the two hydraulics splayed at the bottom like a pair of
#: legs. Anything else is a decoration that happens to have five circles.
AUX_LINES = (
    ('Choke', 'Choke Line', 6.5, 18),            # right, lifted off the axis
    ('Kill', 'Kill Line', 6.5, 162),             # left, same size, mirrored
    ('Booster', 'Mud Boost', 5.0, 90),           # top, a little smaller
    ('Hydraulic 1', 'Hydraulic Line 1', 4.4, 234),   # bottom left
    ('Hydraulic 2', 'Hydraulic Line 2', 4.4, 306),   # bottom right
)

#: The same five as single letters, for the card where there is no room to
#: spell them and no room for a leader line either. K, C, B, H1, H2 sit on the
#: arms of the star, so the letter and its line are the same gesture.
AUX_LETTER = {
    'Choke': 'C', 'Kill': 'K', 'Booster': 'B',
    'Hydraulic 1': 'H1', 'Hydraulic 2': 'H2',
}

#: Buoyant or bare, as a colour on the collar behind the tube.
#:
#: Merit sends `buoyancy` as a flag and nothing else: `numberOfBuoyancyModules`
#: and `waterDepth` are null on every riser seen, and the rating printed on a
#: COS letter ("8000 ft") comes from the certificate data rather than from the
#: riser. So this says buoyant or not, which is what Merit knows, and the
#: rating is left for wherever it actually lives.
BUOYANT = palette.BUOYANT
BARE = palette.FAINT

#: The fields that decide whether major and annual can be tracked on separate
#: due dates for free, or whether it costs one getAssessment per riser.
WANTED_FIELDS = (
    ('nextInspectionDate', 'the soonest next date'),
    ('nextInspectionType', 'which kind that date is'),
    ('nextMajorInspectionDate', 'next major, on its own clock'),
    ('nextStandardInspectionDate', 'next annual, on its own clock'),
    ('presentRiserStatus', 'the condition the assessment left it in'),
    ('mainTubeRemainingLife', 'remaining life, main tube'),
)

#: Merit's workflow states, coloured from palette.py. Anything not confirmed
#: is somebody's open work, whatever it is called. Kept up here with the other
#: constants: it lived between two functions and was swept away with one of
#: them, which a constant should never be close enough to happen to.
STATE_TINT = dict(palette.WORKFLOW)

#: A joint shorter than this is a pup: a short filler joint, and pups carry no
#: buoyancy. Merit does not put length on the riser row, so this is only known
#: for joints whose detail has been fetched -- unknown is drawn as an ordinary
#: joint rather than guessed at.
PUP_UNDER_FT = 90.0


def _ring(size: float, cx: float, cy: float, tube: float,
          aux_colour, buoyant: bool, ring_colour: str) -> str:
    """
    The flange, drawn once and reused at both sizes.

    `aux_colour` is asked for each line, so the small version can paint them
    all the stage colour and the big one can paint each by its own condition
    without two copies of the geometry drifting apart.

    A pup has no buoyancy, so it is drawn bare: no buoyancy collar behind the
    tube. That is the difference somebody is looking for when they ask which
    of these are pups.
    """
    import math

    parts = []
    if buoyant:
        # The buoyancy module, in its own colour so buoyant and bare joints
        # can be told apart across a rack without reading a single label.
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{tube * 1.42:.2f}" '
                     f'fill="{BUOYANT}" opacity=".22"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{tube * 1.42:.2f}" '
                     f'fill="none" stroke="{BUOYANT}" stroke-width="1.2" '
                     f'opacity=".55"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{tube:.2f}" fill="none" '
                 f'stroke="{ring_colour}" stroke-width="{size * 0.093:.2f}"/>')

    for label, part, bore, angle in AUX_LINES:
        radius = size * (0.037 + bore * 0.0102)
        at = math.radians(angle)
        ax = cx + tube * 1.42 * math.cos(at)
        ay = cy - tube * 1.42 * math.sin(at)
        colour = aux_colour(part)
        parts.append(
            f'<circle cx="{ax:.2f}" cy="{ay:.2f}" r="{radius:.2f}" '
            f'fill="{colour}" stroke="var(--panel, #fff)" stroke-width="1"/>')
    return ''.join(parts)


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


def _per_line(state: dict, joint):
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
    for held in _assessments_newest_first(state, joint):
        if any(a.remaining_life is not None for a in held.anomalies):
            return held.anomalies
    return ()


def _assessments_newest_first(state: dict, joint):
    """Every assessment fetched for this joint, newest first."""
    belongs = {r.record_id: r for r in (state.get('records') or ())}
    found = []
    newest = (state.get('proto_assess') or {}).get(joint.riser_id)
    if isinstance(newest, Assessment):
        found.append((newest.assessed_date or datetime.min, newest))
    for record_id, held in (state.get('proto_detail') or {}).items():
        if not isinstance(held, Assessment):
            continue
        record = belongs.get(record_id)
        if record is None or record.riser_id != joint.riser_id:
            continue
        if any(held is other for _when, other in found):
            continue
        found.append((held.assessed_date or datetime.min, held))
    found.sort(key=lambda pair: pair[0], reverse=True)
    return [held for _when, held in found]


def _grade_of(line, side: str):
    """The grade for the end being looked at, or the worse of the two."""
    if line is None:
        return None
    if side == 'box':
        return line['box']
    if side == 'pin':
        return line['pin']
    both = [g for g in (line['box'], line['pin']) if g is not None]
    return max(both) if both else None


def _is_pup(state: dict, joint) -> bool:
    """
    Whether this joint is a pup, where that is known.

    Answered from the shape cache, which is filled once per joint ever, so it
    is known for the whole rack rather than only for whatever somebody has
    clicked. Unknown is drawn as an ordinary joint rather than guessed at: a
    standard joint wrongly marked as a pup would be asserting it has no
    buoyancy, and that is a claim about the hardware.
    """
    length = _shape_of(state, joint).get('length')
    return length is not None and length < PUP_UNDER_FT


def _flange(one, selected: bool, pup: bool = False,
            buoyant: bool = False) -> str:
    """
    One riser joint, looking down the bore.

    The end view is how a riser is recognised: the main tube in the middle,
    choke and kill facing each other on the sides, the booster above and the
    two hydraulics splayed below.

    It carries both facts at once. The ring is the stage, so a rack reads for
    work at a glance; the number in the bore is the condition, so it also
    reads for damage. Those are the two questions asked of a joint and they
    were previously on different pictures.
    """
    colour = stages.COLOURS[one.stage]
    condition = one.joint.condition
    tint = questions.CONDITION_COLOURS.get(condition, palette.FAINT)

    body = _ring(54, 27, 27, 13.5, lambda part: colour, buoyant, colour)
    unfit = (f'<circle cx="27" cy="27" r="24.6" fill="none" stroke="{palette.CONDITION[5]}" '
             'stroke-width="2" stroke-dasharray="3 2.5"/>'
             if not one.joint.fit_to_return else '')
    # No "PUP" caption: it never fitted the glyph, and the missing buoyancy
    # collar is the difference somebody is actually looking for.
    mark = ''

    return (
        f'<div class="jt{" sel" if selected else ""}" '
        f"""onclick="emitEvent('proto_pick','{one.joint.riser_id}')" """
        f'title="{one.label} - {stages.WORDS[one.stage]}'
        f' - condition {condition if condition is not None else "?"}'
        f'{" - pup joint, no buoyancy" if pup else ""}">'
        f'<svg viewBox="0 0 54 72" width="54" height="72">'
        f'{body}{unfit}{mark}'
        f'<text x="27" y="32" text-anchor="middle" font-size="15" '
        f'font-weight="700" fill="{tint}">'
        f'{condition if condition is not None else "?"}</text>'
        f'<text x="27" y="65" text-anchor="middle" font-size="11" '
        f'font-weight="640" fill="var(--text-muted, #666)">'
        f'{_short(one.label)}</text>'
        f'</svg></div>')


def _short(label: str) -> str:
    """The part of a joint number that tells joints apart."""
    tail = str(label or '').split('-')[-1].strip()
    return (tail[-4:] if tail else '·') or '·'


# =========================================================== the timeline

#: Above this many joints in one month, the cell stops being individual dots
#: and becomes a block with the count on it. Semantic zoom: at fleet scale a
#: month is a quantity, and only when it is small enough to act on does it
#: become a list of joints.
CROWDED = 34

#: Nominal lane width in pixels, for guessing how many dots fit across a
#: month before the browser wraps them. Only the lane's height depends on the
#: guess; the packing itself is done by flex-wrap, which cannot be wrong.
LANE_PX = 880


# ================================================================ the rail

def _date(moment):
    return '-' if moment is None else f'{moment:%d %b %y}'


def _buoyant(state: dict, joint) -> bool:
    """
    Whether Merit says this joint carries buoyancy.

    A flag and nothing more: Merit records no rating anywhere -- every
    `numberOfBuoyancyModules` seen is null, and the figure on a COS letter
    comes from the certificate data instead.
    """
    return _shape_of(state, joint).get('buoyancy') == 1


def _big_flange(state: dict, found):
    """
    The joint drawn large, each line carrying its own number.

    Three things are asked of a line and they are three questions: how bad is
    the box, how bad is the pin, and how long has it got. So there are three
    views of one picture rather than three pictures -- same shape, same
    positions, so the eye can compare them without moving.
    """
    import math

    joint = found.joint
    lines = _per_line(state, joint)
    side = state.get('proto_side') or 'worst'
    showing_life = side == 'life'
    pup = _is_pup(state, joint)
    buoyant = _buoyant(state, joint)
    known = any(any(v is not None for v in line.values())
                for line in lines.values())

    def colour_of(part):
        if showing_life:
            return palette.life((lines.get(part) or {}).get('life'))
        grade = _grade_of(lines.get(part), side)
        if grade is None:
            return (questions.CONDITION_COLOURS.get(joint.condition,
                                                    palette.FAINT)
                    if not known else palette.CONDITION_UNKNOWN)
        return questions.CONDITION_COLOURS.get(grade, palette.FAINT)

    middle = _grade_of(lines.get('Main Tube'), side)
    if middle is None and not known:
        middle = joint.condition
    ring = questions.CONDITION_COLOURS.get(middle, palette.FAINT)
    body = _ring(150, 75, 75, 38, colour_of, buoyant, ring)

    labels = []
    for label, part, _bore, angle in AUX_LINES:
        at = math.radians(angle)
        lx = 75 + 38 * 1.42 * math.cos(at)
        ly = 75 - 38 * 1.42 * math.sin(at)
        # Years carry their unit. A bare "4" means condition 4 in one view and
        # four years left in the other, which is opposite news from the same
        # glyph, and the tab is too far away to be what tells them apart.
        if showing_life:
            years = (lines.get(part) or {}).get('life')
            text = (f'{years:g}<tspan font-size="8" font-weight="600">y</tspan>'
                    if years is not None else '·')
        else:
            grade = _grade_of(lines.get(part), side)
            text = str(grade) if grade is not None else ''
        labels.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="middle" '
            f'font-size="12" font-weight="700" fill="#fff">{text}</text>')

    if showing_life:
        centre_life = (lines.get('Main Tube') or {}).get('life')
        centre = (f'{centre_life:g}'
                  f'<tspan font-size="15" font-weight="600">yr</tspan>'
                  if centre_life is not None else '·')
    else:
        centre = str(middle) if middle is not None else '?'

    letters, (bl, br, bt, bb) = _arm_labels(
        75, 75, 38, 1.92,
        [(AUX_LETTER[label], angle) for label, _p, _b, angle in AUX_LINES],
        11, 700, palette.MUTED)
    pad = 5
    view = (f'{bl - pad:.0f} {bt - pad:.0f} '
            f'{br - bl + pad * 2:.0f} {bb - bt + pad * 2:.0f}')

    # A way into each part. Transparent circles over the drawing rather
    # than handlers threaded through `_ring`, which draws the geometry for
    # both sizes and has no business knowing what a click means.
    hits = []
    for label, part, _bore, angle in AUX_LINES:
        at = math.radians(angle)
        hx = 75 + 38 * 1.42 * math.cos(at)
        hy = 75 - 38 * 1.42 * math.sin(at)
        hits.append(_hit(hx, hy, 13, part, showing_life))
    hits.append(_hit(75, 75, 24, 'Main Tube', showing_life))

    with ui.element('div').classes('w-full').style(
            'display: flex; justify-content: center; padding: 10px 0 0;'):
        ui.html(f'<svg viewBox="{view}" width="196" height="196">'
                f'{body}{"".join(labels)}{"".join(letters)}'
                f'<text x="75" y="82" text-anchor="middle" font-size="30" '
                f'font-weight="700" fill="{ring}">{centre}</text>'
                f'{"".join(hits)}</svg>')

    _line_switch(state, side)

    if not known:
        trouble = (state.get('proto_assess') or {}).get(joint.riser_id)
        ui.label(trouble.replace('failed: ', 'could not read Merit - ')
                 if isinstance(trouble, str) and trouble.startswith('failed')
                 else 'overall condition, no record read yet').style(
            'font-size: 0.68rem; color: var(--text-faint); text-align: center;'
            'display: block; line-height: 1.35; padding-bottom: 2px;')
    elif showing_life:
        missing = [label for label, part, _b, _a in AUX_LINES
                   if (lines.get(part) or {}).get('life') is None]
        if missing:
            ui.label('Never scanned: ' + ', '.join(missing)).style(
                'font-size: 0.66rem; color: var(--text-faint);'
                'text-align: center; display: block; padding-bottom: 2px;')


def _hit(cx: float, cy: float, r: float, part: str, life: bool) -> str:
    """
    A transparent circle over one part of the drawing, and what it opens.

    Single quotes inside the handler. The attribute itself is delimited by
    double quotes, so a JSON string put there closed it early and the whole
    circle stopped being a circle -- it drew, it hovered, and it did nothing
    at all when clicked.
    """
    name = html.escape(part, quote=True).replace("'", '&#39;')
    return (f'<circle class="pf-hit" cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.0f}" '
            f'fill="transparent" onclick="event.stopPropagation();'
            f"emitEvent('proto_part','{name}')\"><title>"
            f'{html.escape(part)}'
            f'{" · remaining life" if life else ""}</title></circle>')


def _line_switch(state: dict, side: str):
    """
    Box, pin, worse of the two, or remaining life: one picture, four reads.

    Tabs rather than a checkbox, because "what am I looking at" should be
    readable without working out which way a tick means.
    """
    def pick(which):
        state['proto_side'] = which
        _refresh(state)

    with ui.row().classes('items-center gap-0 no-wrap').style(
            'margin: 4px auto 2px; border: 1px solid var(--border);'
            'border-radius: 8px; overflow: hidden; width: fit-content;'):
        for label, key in (('Worst', 'worst'), ('Box', 'box'),
                           ('Pin', 'pin'), ('Life', 'life')):
            on = side == key
            tab = ui.element('div').style(
                f'padding: 4px 13px; cursor: pointer; font-size: 0.72rem;'
                f'font-weight: {620 if on else 500};'
                f'background: {palette.ACCENT if on else "transparent"};'
                f'color: {"#fff" if on else "var(--text-muted)"};')
            with tab:
                ui.label(label)
            tab.on('click', lambda _e, v=key: pick(v))


# ============================================================ photographs

#: Photographs already fetched, keyed by an unguessable token rather than by
#: Merit's file id. The bytes are served by a plain route with no session of
#: its own, so the token is what stops a stranger reading a rig's photographs
#: by guessing ids: nothing lands here until somebody with a Merit session
#: asked for it, and the token is never written down anywhere else.
_PHOTOS: Dict[str, tuple] = {}

#: Enough for a few inspections' worth without holding a rig's whole library
#: in memory. Oldest out first.
PHOTO_CACHE = 400


def _photo_route():
    """Register the route once, the first time a photograph is wanted."""
    if getattr(_photo_route, 'done', False):
        return
    _photo_route.done = True

    @nicegui_app.get('/riser-photo/{token}')
    def _serve(token: str):
        held = _PHOTOS.get(token)
        if held is None:
            return Response(status_code=404)
        kind, body = held
        return Response(content=body, media_type=kind,
                        headers={'Cache-Control': 'private, max-age=600'})


#: How big a thumbnail is drawn, in pixels on the longest side. Only used
#: when Merit will not give one and one has to be made here.
THUMB_PX = 176

#: Which name Merit's thumbnail endpoint answers to, once one photograph has
#: found out. 'file' is the attachment's own id, 'generated' is the id in
#: `generatedThumbnailFilename`. None until asked, so the first photograph on
#: a page pays for finding out and none of the others do.
_THUMB_BY: Optional[str] = None


def _kind_of(attachment: dict) -> str:
    name = str(attachment.get('originalFilename') or '').lower()
    return ('image/png' if name.endswith('.png')
            else 'image/gif' if name.endswith('.gif') else 'image/jpeg')


def _thumb_names(attachment: dict):
    """The names Merit's thumbnail endpoint might answer to, best first."""
    names = [('file', str(attachment.get('id') or ''))]
    generated = str(attachment.get('generatedThumbnailFilename') or '')
    if generated:
        # The endpoint takes an id, not a filename: the URL Merit's own page
        # asks for carries no extension.
        names.append(('generated', generated.rsplit('.', 1)[0]))
    return [(how, name) for how, name in names if name]


def _keep(key: str, kind: str, body: bytes) -> str:
    """Hold one image under a fresh token and let the oldest ones go."""
    token = uuid.uuid4().hex
    _PHOTOS[token] = (kind, body)
    _PHOTO_IDS[key] = token
    while len(_PHOTOS) > PHOTO_CACHE:
        oldest = next(iter(_PHOTOS))
        _PHOTOS.pop(oldest, None)
        for held, tok in list(_PHOTO_IDS.items()):
            if tok == oldest:
                _PHOTO_IDS.pop(held, None)
    return token


def _shrink(body: bytes) -> Optional[bytes]:
    """
    One photograph, small enough to sit in a strip.

    Only reached when Merit has no thumbnail of its own. `draft` lets the JPEG
    decoder work at a fraction of full size, so a five megabyte photograph is
    not decoded whole only to be thrown away.
    """
    try:
        with Image.open(io.BytesIO(body)) as shot:
            shot.draft('RGB', (THUMB_PX * 2, THUMB_PX * 2))
            small = shot.convert('RGB')
            small.thumbnail((THUMB_PX, THUMB_PX), Image.LANCZOS)
            out = io.BytesIO()
            small.save(out, 'JPEG', quality=78)
            return out.getvalue()
    except Exception as exc:
        logger.warning('Could not shrink a photograph: %s', exc)
        return None


async def _merit_thumb(api, attachment: dict) -> Optional[bytes]:
    """
    Merit's thumbnail for one photograph, or nothing if it has none.

    Which name the endpoint takes is settled by asking, once, and remembered
    for the rest of the session. The alternative -- assuming -- is what made
    the first version of this fetch a name Merit answers 500 to, for every
    photograph on the page.
    """
    global _THUMB_BY
    wanted = _thumb_names(attachment)
    if _THUMB_BY is not None:
        wanted = [(how, name) for how, name in wanted if how == _THUMB_BY]

    for how, name in wanted:
        body = await asyncio.to_thread(api.fetch_file_thumb, name)
        if body:
            if _THUMB_BY != how:
                logger.info("Merit's thumbnails answer to the %s id", how)
                _THUMB_BY = how
            return body
    return None


async def _photo_token(api, attachment: dict, thumb: bool = False
                       ) -> Optional[str]:
    """
    Fetch one photograph and return the address it can be shown at.

    A strip of eighty-eight pixel squares asks `getInspectionFileThumb`, which
    is what Merit's own inspection page asks; the viewer asks
    `getInspectionFiles` for the real thing, and only when somebody opens one.
    A component with ten photographs is then ten small images rather than the
    fifty-odd megabytes the full ones come to.
    """
    file_id = str(attachment.get('id') or '')
    if not file_id:
        return None

    wanted = file_id + (':thumb' if thumb else '')
    seen = _PHOTO_IDS.get(wanted)
    if seen:
        return seen

    if thumb:
        small = await _merit_thumb(api, attachment)
        if small:
            return _keep(wanted, _kind_of(attachment), small)

    full = _PHOTO_IDS.get(file_id)
    body = _PHOTOS[full][1] if full in _PHOTOS else None
    if body is None:
        body = await asyncio.to_thread(api.fetch_file, file_id)
        if not body:
            return None
        full = _keep(file_id, _kind_of(attachment), body)

    if not thumb:
        return full

    # Merit had no thumbnail, so one is made here rather than putting five
    # megabytes into an eighty-eight pixel box.
    made = await asyncio.to_thread(_shrink, body)
    return _keep(wanted, 'image/jpeg', made) if made else full


#: file id, or file id and ":thumb", -> token, so nothing is fetched twice.
_PHOTO_IDS: Dict[str, str] = {}


async def _photo_gallery(part, api):
    """
    Every photograph on one sub-component, in a strip that can be walked.

    A strip rather than a wrapping grid, so a component with thirteen
    photographs does not push its readings a screen and a half down the page.
    The arrows appear only once the strip is measured to be wider than its
    window -- see `RecStrips` in the stylesheet -- so four photographs that
    already fit are not offered controls they do not need.
    """
    shots = part.photographs
    if not shots:
        return

    frame = ui.element('div').classes('rec-shots')
    with frame:
        strip = ui.element('div').classes('rec-strip')
        with strip:
            for _ in shots:
                with ui.element('figure').classes('rec-shot'):
                    ui.element('div').classes('rec-blank')
        ui.html('<div class="rec-arrows">'
                '<button class="rec-arrow" type="button" data-dir="back"'
                ' aria-label="Earlier photographs">&lsaquo;</button>'
                '<button class="rec-arrow" type="button" data-dir="on"'
                ' aria-label="More photographs">&rsaquo;</button>'
                '</div>')

    thumbs = []
    for shot in shots:
        token = await _photo_token(api, shot, thumb=True)
        if token:
            thumbs.append((token, shot))

    strip.clear()
    with strip:
        if not thumbs:
            ui.label('Merit would not send these photographs.').style(
                f'font-size: .74rem; color: {palette.CONDITION[5]};')
            return
        for index, (token, shot) in enumerate(thumbs):
            name = str(shot.get('originalFilename') or 'photograph')
            figure = ui.html(
                f'<figure class="rec-shot">'
                f'<img src="/riser-photo/{token}" alt="">'
                f'<figcaption class="rec-cap">{html.escape(name)}</figcaption>'
                f'</figure>').style('display: contents;')

            async def open_it(_e, at=index, all=thumbs):
                await _photo_viewer(all, at, api)

            figure.on('click', open_it)

    ui.run_javascript('RecStrips.sweep()')


async def _photo_viewer(thumbs, at: int, api):
    """
    One photograph, as large as the screen allows, and steerable.

    Zooming and panning are done in the browser rather than by asking the
    server to redraw: a wheel notch that costs a round trip is not a zoom.
    Python opens the window, fetches the full photograph and says which one to
    show; everything the hand does from then on is `PV` in the page.
    """
    held = {'at': at}

    with ui.dialog().props('maximized') as dialog, ui.card().classes(
            'p-0').style('background: #0d0f12; width: 100%;'):
        with ui.column().classes('w-full gap-0').style('height: 100vh;'):
            with ui.row().classes(
                    'w-full items-center justify-between no-wrap').style(
                    'padding: 9px 16px; flex: none;'
                    'border-bottom: 1px solid rgba(255,255,255,.08);'):
                caption = ui.label().style(
                    'font-size: 0.82rem; color: #e7eaee; font-weight: 560;'
                    'overflow: hidden; text-overflow: ellipsis;'
                    'white-space: nowrap;')
                with ui.row().classes('items-center gap-1 no-wrap').style(
                        'flex: none;'):
                    _dark_button('zoom_out', 'PV.step(1/1.4)', 'Zoom out')
                    ui.html('<span id="pv-level">Fit</span>').style(
                        'font-size: 0.74rem; color: #9aa4ae; width: 52px;'
                        'text-align: center; font-variant-numeric:'
                        ' tabular-nums;')
                    _dark_button('zoom_in', 'PV.step(1.4)', 'Zoom in')
                    _dark_button('fit_screen', 'PV.fit()', 'Fit to the window')
                    _dark_button('crop_free', 'PV.actual()',
                                 'Actual size, one pixel for one pixel')
                    download = ui.button(icon='download').props(
                        'flat dense round').style('color: #e7eaee;')
                    download.tooltip('Download this photograph')
                    _dark_button('close', None, 'Close', on_click=dialog.close)

            with ui.row().classes('w-full items-center no-wrap').style(
                    'flex: 1; min-height: 0; padding: 0;'):
                back = ui.button(icon='chevron_left',
                                 on_click=lambda: step(-1)).props(
                    'flat round size=lg').style(
                    'color: #e7eaee; flex: none; margin: 0 4px;')
                stage = ui.html('<div class="pv-stage" id="pv-stage">'
                                '<img id="pv-img" alt=""></div>').style(
                    'flex: 1; min-width: 0; height: 100%;')
                on = ui.button(icon='chevron_right',
                               on_click=lambda: step(1)).props(
                    'flat round size=lg').style(
                    'color: #e7eaee; flex: none; margin: 0 4px;')
                back.set_visibility(len(thumbs) > 1)
                on.set_visibility(len(thumbs) > 1)

            ui.label('Drag to move · wheel or double-click to zoom where you '
                     'point · double-click again to fit').style(
                'font-size: 0.68rem; color: #6f7a85; text-align: center;'
                'padding: 6px 0 8px; flex: none;')

    async def draw():
        # Every one of these needs a current slot to find the client through,
        # and stepping to the next photograph runs this from a task that has
        # none. Entering the stage's slot is what supplies it -- see the note
        # on `_step_task`.
        _thumb_token, shot = thumbs[held['at']]
        with stage:
            caption.text = (f"{shot.get('originalFilename') or 'photograph'}"
                            f"   {held['at'] + 1} of {len(thumbs)}")
            ui.run_javascript('PV.waiting()')

        token = await _photo_token(api, shot, thumb=False)

        with stage:
            if token is None:
                ui.run_javascript('PV.failed()')
                return
            ui.run_javascript(f'PV.show("/riser-photo/{token}")')
            download.on(
                'click', lambda _e=None, tok=token, sh=shot: ui.download(
                    f'/riser-photo/{tok}',
                    str(sh.get('originalFilename') or 'photograph.jpg')))

    def step(by: int):
        held['at'] = (held['at'] + by) % len(thumbs)
        _step_task(draw())

    dialog.open()
    await draw()


def _dark_button(icon: str, script: Optional[str], hint: str, on_click=None):
    """One control on the viewer's bar, doing its work in the page."""
    button = ui.button(icon=icon).props('flat dense round').style(
        'color: #e7eaee;')
    if on_click is not None:
        button.on('click', on_click)
    elif script:
        button.on('click', lambda _e, js=script: ui.run_javascript(js))
    button.tooltip(hint)
    return button


def _step_task(work):
    """
    Start work that will finish after the click that asked for it.

    NiceGUI finds the client through whichever slot is current, and a slot is
    only current inside a `with`. This does NOT carry one: the slot stack is a
    list the page build pushes to and pops from, and by the time a task like
    this runs the build has finished and emptied it. `background_tasks` over
    `asyncio.create_task` only buys a logged traceback instead of a silent
    one -- it was a mistake to write that it kept the context.

    So anything started here must enter a slot of its own before it touches
    `ui`, with `with some_element:`. Both callers do.
    """
    background_tasks.create(work)


# ============================================ every record on this joint

async def _load_record(state: dict, record):
    """One record in full, from Merit. One request, kept for the session."""
    cache = state.setdefault('proto_detail', {})
    if record.record_id in cache:
        return
    cache[record.record_id] = 'asking'
    try:
        api = _shared_client(state)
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


async def _show_record(state: dict, record, part: str = ''):
    """
    Fetch if it is new, then draw. One request, remembered for the session.

    `part` is a component name. Given one, the window opens scrolled to that
    component rather than at the top: a joint has eight of them, and somebody
    who clicked the choke line on the drawing has already said which one they
    came for.
    """
    if record.record_id not in (state.get('proto_detail') or {}):
        await _load_record(state, record)
    state['proto_record'] = record.record_id
    _record_window(state, record)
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


def _record_window(state: dict, record):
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


#: What a record's state is called, and in which of the theme's three status
#: colours. These used to borrow the workflow stages, which are saturated and
#: were drawn as a filled pill in the busiest corner of the window.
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
    when = _date(record.started)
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
        await _show_record(state, _as_record(latest, record))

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
    _photo_route()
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


# -- an inspection ---------------------------------------------------------

#: The three places a riser is inspected, in the order somebody walks it, with
#: the names Merit uses for each. Merit spells the middle one two ways.
END_TABS = (
    ('Box end', ('Box-End', 'Box')),
    ('Main tube', ('Main Tube', 'Main-Tube')),
    ('Pin end', ('Pin-End', 'Pin')),
)

#: Merit's field names, in the words an inspector uses. Anything not listed is
#: de-camel-cased, so a field Merit adds later still appears with a readable
#: name rather than being dropped for not being on a list.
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


#: Merit writes a full set of "after repair" fields whether or not anything
#: was repaired, filled with zeros and nulls. Shown, they read as measurements
#: that happen to be zero.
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


#: The grades that get a solid marker. `ui/theme.py` allows a status colour
#: "only where a state genuinely needs distinguishing", and on an inspection
#: that is significant and severe. One and two filled in white-on-green said
#: "look at me" about a joint with nothing wrong with it.
LOUD_GRADES = (4, 5)


#: The loose measurements, gathered into tables that say what they are. They
#: used to be one block headed "Recorded": six numbers all reading 6.4 to 6.7
#: with nothing to say that they are two dimensions of two different seals.
#: Each entry is (title, row names, column names, {row: {column: field}}).
#: What an annual inspection makes of the same six fields: Merit's own words,
#: laid out as Merit names them. This is what was there before the major's
#: reading of them arrived, and it stays for an annual.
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

#: What a major makes of them: one table, because on a major they are one set
#: of readings -- each groove measured across its bore at nought and ninety
#: degrees. The six field names say "depth", "width" and "third seal", none of
#: which is what they hold, so read literally they arrive as six numbers all
#: reading about six and a half under a heading nobody can act on.
#:
#: Rows are which groove, columns are which way across it.
SEAL_GROOVE = (
    ('Primary', 'innerSealDepth', 'innerSealWidth'),
    ('Secondary', 'outerSealDepth', 'outerSealWidth'),
    ('Tertiary 1', 'innerThirdSeal1', 'outerThirdSeal1'),
    ('Tertiary 2', 'innerThirdSeal2', 'outerThirdSeal2'),
)

#: The order the reading blocks are laid out in, per job. Merit's payload
#: order is whatever its own fields happen to be in, which put the surface
#: finish above the wall it was found on. Anything not named here keeps
#: Merit's order and follows.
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


#: Matrices whose rows are separate things rather than separate measurements
#: of one thing. Merit nests them together; a seal groove and a through bore
#: are different parts of a connector and do not belong in one grid, and on a
#: major inspection they are not even graded over the same zones.
SPLIT_MATRICES = ('preRepairSurfaceFinish', 'postRepairSurfaceFinish')

#: What a major inspection calls things.
#:
#: A major is a different job from an annual, taken further, and it names what
#: it measures differently. Merit stores both under the same field names, so
#: the difference lives here rather than in the payload. An annual keeps the
#: plain words in FIELD_WORDS, which is what it had before any of this.
#:
#: On a major, 'pitting' and 'scoring' are not two kinds of damage on one
#: surface: they are two different surfaces -- the seal groove and the through
#: bore -- each graded over its own zones, which is why they never share a
#: table there.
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
            _step_task(_fill_gallery(holder, part, api))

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
            await _photo_gallery(part, api)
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


#: Zone tables are laid out on a fixed number of columns whatever zones the
#: record names, so a column in one table sits under the same column in the
#: next. Merit records four on a box connector and three on a pin.
ZONE_COLUMNS = 4


#: Fields where "Yes" and "No" are the wrong words for what was recorded.
#: LP is a test, and a test passes or fails.
PASS_FAIL = {'lP': ('Passed', 'Failed')}

#: A result that is a finding rather than a reading. A failed NDT is the kind
#: of thing that must not be read past in a column of numbers, which is what
#: `ui/theme.py` means by a state that "genuinely needs distinguishing".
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


# -- an assessment ---------------------------------------------------------

#: The order the elements are read in: the main tube first, because it is the
#: joint, then the lines around it, with the two that are never scanned last
#: so the column of remaining lives is not broken up by blanks.
ELEMENT_ORDER = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost',
                 'Hydraulic Line 1', 'Hydraulic Line 2')

#: Below this many years left, the figure is the one the whole inspection
#: interval turns on, so it is said in the critical colour.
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
    short = ' short' if years <= SHORT_LIFE else ''
    tint = f' style="color:{palette.CONDITION[5]}"' if short else ''
    return (f'<span class="rec-life{short}"{tint}>'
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


# ================================================================ styling

_STYLE = '''
<style>
/* -- the rack: joints drawn as joints -- */
.rack { display: flex; flex-wrap: wrap; gap: 7px 8px; padding: 8px 18px 16px; }
.jt {
  cursor: pointer; line-height: 0; border-radius: 5px;
  transition: transform .1s ease, box-shadow .1s ease, background .1s ease;
}
.jt:hover { transform: translateY(-2px) scale(1.08); z-index: 2;
  background: rgba(0,0,0,.05); box-shadow: 0 4px 14px rgba(0,0,0,.18); }
.jt.sel { transform: translateY(-2px) scale(1.06); z-index: 3;
  box-shadow: 0 0 0 2.5px var(--text, %(ink)s); background: rgba(0,0,0,.05); }
.jt svg { display: block; }

/* -- the timeline -- */
.tl { position: relative; width: 100%%; padding: 6px 18px 16px; }
.ruler { position: relative; width: 100%%; height: 17px; }
.mtick { position: absolute; top: 0; font-size: .63rem; text-align: center;
  color: var(--text-faint); white-space: nowrap; overflow: hidden;
  border-left: 1px solid var(--border); }
.mtick.gut { color: %(danger)s; }

/* One month, one column. flex-wrap does the packing, so however many joints
   land in a month they cannot overlap -- only the column gets taller. */
.mcell { position: absolute; top: 4px; bottom: 2px;
  display: flex; flex-wrap: wrap; align-content: flex-start;
  gap: 3px; padding: 0 3px; }
.mcell.open { background: rgba(31,58,95,.09); border-radius: 7px;
  z-index: 5; overflow: visible; box-shadow: 0 2px 14px rgba(0,0,0,.16);
  outline: 1px solid rgba(31,58,95,.35); }
.pip { width: 13px; height: 13px; border-radius: 3px; cursor: pointer;
  flex: none; transition: transform .08s ease; color: #fff;
  font-size: 8.5px; font-weight: 700; line-height: 13px;
  text-align: center; }
.pip:hover { transform: scale(1.8); z-index: 6; }
.pip.sel { transform: scale(1.8); z-index: 7;
  box-shadow: 0 0 0 2px var(--text, %(ink)s); }
.lump { width: 100%%; border-radius: 6px; color: #fff; font-size: .82rem;
  font-weight: 700; display: flex; flex-direction: column;
  align-items: center; justify-content: center; min-height: 34px;
  cursor: pointer; line-height: 1.05; }
.lump:hover { filter: brightness(1.1); }
.lump .more { font-size: .55rem; font-weight: 600; opacity: .85;
  text-transform: uppercase; letter-spacing: .05em; }
.shut { width: 100%%; font-size: .58rem; text-transform: uppercase;
  letter-spacing: .05em; color: %(accent)s; cursor: pointer;
  font-weight: 700; padding-bottom: 2px; }
.brush-lane { position: relative; width: 100%%; cursor: crosshair;
  user-select: none; }
.brush-live, .brush-kept {
  position: absolute; top: 0; bottom: 0; z-index: 1; pointer-events: none; }
.brush-live { background: rgba(31,58,95,.16);
  border-left: 1px solid %(accent)s; border-right: 1px solid %(accent)s; }
.brush-kept { background: rgba(31,58,95,.09);
  border-left: 2px solid %(accent)s; border-right: 2px solid %(accent)s; }
.lane { position: relative; width: 100%%;
  border-top: 1px solid var(--border); }
.lane-name { position: absolute; left: 0; top: 7px; font-size: .74rem;
  color: var(--text-muted); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; padding-right: 6px; }
.axis { position: absolute; top: 0; bottom: 0; width: 1px;
  background: var(--border); }
.dot { position: absolute; width: 13px; height: 13px; border-radius: 50%%;
  cursor: pointer; opacity: .9; transition: transform .09s ease;
  box-shadow: 0 0 0 1.5px var(--panel, #fff); }
.dot:hover { transform: scale(1.55); opacity: 1; z-index: 3; }
.dot.sel { transform: scale(1.55); opacity: 1; z-index: 4;
  box-shadow: 0 0 0 2.5px var(--text, %(ink)s); }

/* Quasar's own controls, wearing this app's accent rather than its default
   blue -- a slider that is not the colour of the Read button reads as
   somebody else's widget dropped into the page. */
.q-slider { color: %(accent)s !important; }
.q-slider__track--active, .q-slider__thumb { color: %(accent)s !important; }
.q-toggle__inner--truthy .q-toggle__track,
.q-checkbox__inner--truthy .q-checkbox__bg { color: %(accent)s !important; }
</style>
''' % {
    'danger': palette.CONDITION[5],
    'unknown': palette.CONDITION_UNKNOWN,
    'warn': palette.stage('inspecting'),
    'good': palette.stage('settled'),
    'accent': palette.ACCENT,
    'ink': palette.INK,
    'faint': palette.FAINT,
    'buoyant': palette.BUOYANT,
}

#: The photograph viewer, and the tiles that open it.
#:
#: Kept out of `_STYLE` because that string is built with a percent format and
#: every width here would have to be written twice over to survive it.
_PHOTO_STYLE = '''
<style>
.pv-tile {
  width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block;
  border-radius: 7px; cursor: zoom-in; border: 1px solid var(--border);
  background: var(--border); transition: transform .1s ease,
    box-shadow .1s ease;
}
.pv-tile:hover { transform: translateY(-2px);
  box-shadow: 0 4px 14px rgba(0,0,0,.22); }
.pv-waiting { animation: pv-pulse 1.1s ease-in-out infinite; }
@keyframes pv-pulse { 0%,100% { opacity: .45 } 50% { opacity: .8 } }

.pv-stage {
  position: relative; overflow: hidden; width: 100%; height: 100%;
  background: #0d0f12; touch-action: none; cursor: grab;
}
.pv-stage.pv-dragging { cursor: grabbing; }
.pv-stage img {
  position: absolute; top: 0; left: 0; transform-origin: 0 0;
  max-width: none; max-height: none; user-select: none;
  -webkit-user-drag: none; image-rendering: auto;
}
.pv-stage.pv-busy::after {
  content: 'Loading'; position: absolute; inset: 0; display: flex;
  align-items: center; justify-content: center; color: #6f7a85;
  font-size: .8rem; letter-spacing: .06em; text-transform: uppercase;
}
</style>
<script>
window.PV = (function () {
  var img, stage, level, scale = 1, fitScale = 1, x = 0, y = 0;
  var dragging = false, lastX = 0, lastY = 0, moved = 0;

  function parts() {
    stage = document.getElementById('pv-stage');
    img = document.getElementById('pv-img');
    level = document.getElementById('pv-level');
    return stage && img;
  }

  function apply() {
    img.style.transform =
      'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
    if (level) {
      var near = Math.abs(scale - fitScale) < fitScale * 0.005;
      level.textContent = near ? 'Fit' : Math.round(scale * 100) + '%';
    }
  }

  function fit() {
    if (!parts() || !img.naturalWidth) return;
    var box = stage.getBoundingClientRect();
    fitScale = Math.min(box.width / img.naturalWidth,
                        box.height / img.naturalHeight);
    scale = fitScale;
    x = (box.width - img.naturalWidth * scale) / 2;
    y = (box.height - img.naturalHeight * scale) / 2;
    apply();
  }

  /* Zoom about one point, so what somebody is looking at stays under the
     pointer. Zooming about the centre walks the detail off the screen and
     then has to be chased with the scrollbars, which is what made the first
     version of this useless for looking at a pit in a seal. */
  function zoomAt(clientX, clientY, factor) {
    if (!parts() || !img.naturalWidth) return;
    var box = stage.getBoundingClientRect();
    var px = clientX - box.left, py = clientY - box.top;
    var next = Math.min(fitScale * 60, Math.max(fitScale * 0.4,
                                                scale * factor));
    x = px - (px - x) * (next / scale);
    y = py - (py - y) * (next / scale);
    scale = next;
    apply();
  }

  function centre(factor) {
    if (!parts()) return;
    var box = stage.getBoundingClientRect();
    zoomAt(box.left + box.width / 2, box.top + box.height / 2, factor);
  }

  function actual() {
    if (!parts() || !img.naturalWidth) return;
    var box = stage.getBoundingClientRect();
    centre(1 / scale);
  }

  function mount() {
    if (!parts() || stage.dataset.wired) return;
    stage.dataset.wired = '1';

    stage.addEventListener('wheel', function (e) {
      e.preventDefault();
      zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.18 : 1 / 1.18);
    }, { passive: false });

    stage.addEventListener('pointerdown', function (e) {
      dragging = true; moved = 0;
      lastX = e.clientX; lastY = e.clientY;
      stage.classList.add('pv-dragging');
      stage.setPointerCapture(e.pointerId);
    });

    stage.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      var dx = e.clientX - lastX, dy = e.clientY - lastY;
      moved += Math.abs(dx) + Math.abs(dy);
      x += dx; y += dy;
      lastX = e.clientX; lastY = e.clientY;
      apply();
    });

    function release(e) {
      if (!dragging) return;
      dragging = false;
      stage.classList.remove('pv-dragging');
      try { stage.releasePointerCapture(e.pointerId); } catch (err) {}
    }
    stage.addEventListener('pointerup', release);
    stage.addEventListener('pointercancel', release);

    /* A double-click goes in where it was aimed, and a second one comes back
       out -- so a close look is two clicks in and one click back. */
    stage.addEventListener('dblclick', function (e) {
      if (scale > fitScale * 1.05) fit();
      else zoomAt(e.clientX, e.clientY, 3);
    });

    img.addEventListener('load', function () {
      stage.classList.remove('pv-busy');
      fit();
    });

    window.addEventListener('resize', function () {
      if (Math.abs(scale - fitScale) < fitScale * 0.005) fit();
    });
  }

  return {
    mount: mount,
    show: function (src) { mount(); if (parts()) img.src = src; },
    waiting: function () { mount(); if (parts()) {
      stage.classList.add('pv-busy'); img.removeAttribute('src'); } },
    failed: function () { mount(); if (parts()) {
      stage.classList.remove('pv-busy'); } },
    fit: fit,
    actual: actual,
    step: function (factor) { centre(factor); }
  };
})();
</script>
'''


#: The record window, as designed. Written as classes rather than as inline
#: style strings: the previous version built every rule inside an f-string, so
#: the same border was typed out in nine places and drifted in six of them.
#:
#: The greys below are the design's, and they sit between the theme's own
#: tokens rather than replacing them -- `--rec-hair` is the rule between table
#: rows, lighter than `--border` because a table of readings ruled at full
#: strength reads as a grid rather than as a column of numbers.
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


def _grade_rules() -> str:
    """One CSS rule per grade, so no colour is written into a style string."""
    out = []
    for grade, tint in sorted(questions.CONDITION_COLOURS.items()):
        if grade in LOUD_GRADES:
            out.append(f'.gr.g{grade} {{ background: {tint};'
                       f' border: 1px solid {tint}; color: #fff; }}')
        else:
            out.append(f'.gr.g{grade} {{ background: var(--rec-inset);'
                       f' border: 1px solid var(--border);'
                       f' border-bottom: 2px solid {tint}; color: {tint}; }}')
    return '\n'.join(out)


# The stylesheet is a plain string, so every colour in it is filled in from
# palette here rather than written twice.
RECORD_CSS = (_RECORD_STYLE
              .replace('/* GRADES */', _grade_rules())
              .replace('/* FAIL */',
                       questions.CONDITION_COLOURS.get(5, palette.CONDITION[5])))


#: The stylesheet, with every colour taken from palette.py rather than typed
#: in again here. It was seventeen hex values across nine dictionaries before,
#: and the same hue meant four different things depending on which function
#: had drawn it.
CSS = _STYLE + _PHOTO_STYLE + RECORD_CSS
