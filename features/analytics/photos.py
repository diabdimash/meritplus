"""
Photographs: the tiles, the strip, and the viewer with its pan and zoom.

Merit serves an inspection's photographs one file at a time from behind the
session, so they cannot be linked to from the page. Each is fetched here and
handed to the browser through a route of our own.

The viewer zooms about the pointer rather than the centre, because the thing
somebody wants a closer look at is the thing they are pointing at. All of it
in the browser: a wheel notch that costs a round trip is not a zoom.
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
from features.analytics.riser_facts import (step_task)


_PHOTOS: Dict[str, tuple] = {}

PHOTO_CACHE = 400


def photo_route():
    """Register the route once, the first time a photograph is wanted."""
    if getattr(photo_route, 'done', False):
        return
    photo_route.done = True

    @nicegui_app.get('/riser-photo/{token}')
    def _serve(token: str):
        held = _PHOTOS.get(token)
        if held is None:
            return Response(status_code=404)
        kind, body = held
        return Response(content=body, media_type=kind,
                        headers={'Cache-Control': 'private, max-age=600'})


THUMB_PX = 176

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


def shrink(body: bytes) -> Optional[bytes]:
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


async def merit_thumb(api, attachment: dict) -> Optional[bytes]:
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


async def photo_token(api, attachment: dict, thumb: bool = False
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
        small = await merit_thumb(api, attachment)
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
    made = await asyncio.to_thread(shrink, body)
    return _keep(wanted, 'image/jpeg', made) if made else full


_PHOTO_IDS: Dict[str, str] = {}


async def photo_gallery(part, api):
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
        token = await photo_token(api, shot, thumb=True)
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
        # on `step_task`.
        _thumb_token, shot = thumbs[held['at']]
        with stage:
            caption.text = (f"{shot.get('originalFilename') or 'photograph'}"
                            f"   {held['at'] + 1} of {len(thumbs)}")
            ui.run_javascript('PV.waiting()')

        token = await photo_token(api, shot, thumb=False)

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
        step_task(draw())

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



CSS = '''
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


