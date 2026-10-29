"""
The joint, drawn as a flange seen down its axis.

One geometry at two sizes: small enough to put six hundred of them on a page,
and large enough to name every line and carry a reading on each. Both come
out of `ring`, so the rack and the rail cannot drift apart.

The ring is the joint's stage, the numeral in the middle its overall
condition, a blue collar means buoyancy and a bare tube a pup joint, and a
dashed red ring means it is not fit to return to service.

Reads what it draws from `riser_facts`, and knows nothing about records.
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
from ui import palette
from features.analytics.riser_facts import (buoyant, grade_of, is_pup,
    per_line, refresh, short)


def arm_labels(cx, cy, tube, reach, texts, size, weight, colour):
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


AUX_LINES = (
    ('Choke', 'Choke Line', 6.5, 18),            # right, lifted off the axis
    ('Kill', 'Kill Line', 6.5, 162),             # left, same size, mirrored
    ('Booster', 'Mud Boost', 5.0, 90),           # top, a little smaller
    ('Hydraulic 1', 'Hydraulic Line 1', 4.4, 234),   # bottom left
    ('Hydraulic 2', 'Hydraulic Line 2', 4.4, 306),   # bottom right
)

AUX_LETTER = {
    'Choke': 'C', 'Kill': 'K', 'Booster': 'B',
    'Hydraulic 1': 'H1', 'Hydraulic 2': 'H2',
}

BUOYANT = palette.BUOYANT
def ring(size: float, cx: float, cy: float, tube: float,
          aux_colour, has_buoyancy: bool, ring_colour: str) -> str:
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
    if has_buoyancy:
        # The buoyancy module, in its own colour so has_buoyancy and bare joints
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


def flange(one, selected: bool, pup: bool = False,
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

    body = ring(54, 27, 27, 13.5, lambda part: colour, buoyant, colour)
    unfit = (f'<circle cx="27" cy="27" r="24.6" fill="none" stroke="{palette.CONDITION[5]}" '
             'stroke-width="2" stroke-dasharray="3 2.5"/>'
             if not one.joint.fit_to_return else '')
    # No "PUP" caption: it never fitted the glyph, and the missing buoyancy
    # collar is the difference somebody is actually looking for.
    mark = ''

    # The joint number and the riser id are Merit's, and a joint number is
    # whatever somebody typed into Merit. Both are escaped for where they
    # land: the id as a JavaScript string inside an attribute, the label as
    # attribute text and as SVG text.
    said = html.escape(f'{one.label} - {stages.WORDS[one.stage]}'
                       f' - condition {condition if condition is not None else "?"}'
                       f'{" - pup joint, no buoyancy" if pup else ""}', quote=True)
    shown = html.escape(str(condition) if condition is not None else '?')
    return (
        f'<div class="jt{" sel" if selected else ""}" '
        f'''onclick="emitEvent('proto_pick',{_js_arg(one.joint.riser_id)})" '''
        f'title="{said}">'
        f'<svg viewBox="0 0 54 72" width="54" height="72">'
        f'{body}{unfit}{mark}'
        f'<text x="27" y="32" text-anchor="middle" font-size="15" '
        f'font-weight="700" fill="{tint}">'
        f'{shown}</text>'
        f'<text x="27" y="65" text-anchor="middle" font-size="11" '
        f'font-weight="640" fill="var(--text-muted, #666)">'
        f'{html.escape(short(one.label))}</text>'
        f'</svg></div>')


def big_flange(state: dict, found):
    """
    The joint drawn large, each line carrying its own number.

    Three things are asked of a line and they are three questions: how bad is
    the box, how bad is the pin, and how long has it got. So there are three
    views of one picture rather than three pictures -- same shape, same
    positions, so the eye can compare them without moving.
    """
    import math

    joint = found.joint
    lines = per_line(state, joint)
    side = state.get('proto_side') or 'worst'
    showing_life = side == 'life'
    pup = is_pup(state, joint)
    has_buoyancy = buoyant(state, joint)
    known = any(any(v is not None for v in line.values())
                for line in lines.values())

    def colour_of(part):
        if showing_life:
            return palette.life((lines.get(part) or {}).get('life'))
        grade = grade_of(lines.get(part), side)
        if grade is None:
            return (questions.CONDITION_COLOURS.get(joint.condition,
                                                    palette.FAINT)
                    if not known else palette.CONDITION_UNKNOWN)
        return questions.CONDITION_COLOURS.get(grade, palette.FAINT)

    middle = grade_of(lines.get('Main Tube'), side)
    if middle is None and not known:
        middle = joint.condition
    ring_colour = questions.CONDITION_COLOURS.get(middle,
                                                 palette.FAINT)
    body = ring(150, 75, 75, 38, colour_of, has_buoyancy,
                ring_colour)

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
            grade = grade_of(lines.get(part), side)
            text = html.escape(str(grade)) if grade is not None else ''
        labels.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="middle" '
            f'font-size="12" font-weight="700" fill="#fff">{text}</text>')

    if showing_life:
        centre_life = (lines.get('Main Tube') or {}).get('life')
        centre = (f'{centre_life:g}'
                  f'<tspan font-size="15" font-weight="600">yr</tspan>'
                  if centre_life is not None else '·')
    else:
        centre = html.escape(str(middle)) if middle is not None else '?'

    letters, (bl, br, bt, bb) = arm_labels(
        75, 75, 38, 1.92,
        [(AUX_LETTER[label], angle) for label, _p, _b, angle in AUX_LINES],
        11, 700, palette.MUTED)
    pad = 5
    view = (f'{bl - pad:.0f} {bt - pad:.0f} '
            f'{br - bl + pad * 2:.0f} {bb - bt + pad * 2:.0f}')

    # A way into each part. Transparent circles over the drawing rather
    # than handlers threaded through `ring`, which draws the geometry for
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
                f'font-weight="700" fill="{ring_colour}">{centre}</text>'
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


def _js_arg(value) -> str:
    """
    A value as a JavaScript string, safe inside a double-quoted attribute.

    Both escapes, in that order. The browser decodes the attribute before the
    handler is run, so HTML escaping alone hands the script whatever quote it
    undid; and a JSON string alone has double quotes, which end the attribute.
    """
    return html.escape(json.dumps(str(value)), quote=True)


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
        refresh(state)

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



#: The joint as something to click. The rest of the sheet this came from
#: styled a page that no longer exists; these four rules are the flange.
CSS = """
<style>
.jt {
  cursor: pointer; line-height: 0; border-radius: 5px;
  transition: transform .1s ease, box-shadow .1s ease, background .1s ease;
}
.jt:hover { transform: translateY(-2px) scale(1.08); z-index: 2;
  background: rgba(0,0,0,.05); box-shadow: 0 4px 14px rgba(0,0,0,.18); }
.jt.sel { transform: translateY(-2px) scale(1.06); z-index: 3;
  box-shadow: 0 0 0 2.5px var(--text, #16181d); background: rgba(0,0,0,.05); }
.jt svg { display: block; }
</style>
"""
