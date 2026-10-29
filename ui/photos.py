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
import threading
import uuid
import weakref
from collections import OrderedDict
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
from ui import palette
from ui.tasks import step_task


#: Every photograph being served, by token, least recently used first.
#:
#: Each is (kind, body, owner, key). `owner` is a weak reference to the
#: AuthManager whose Merit session fetched it, and only a browser signed in on
#: that same session is served it: Merit decided that session may see the
#: photograph, and it decided nothing about anybody else's. Weak, so a cache
#: entry does not keep a signed-out session's cookies alive.
_PHOTOS: "OrderedDict[str, tuple]" = OrderedDict()

#: (owner, file id or file id + ':thumb') to the token it is served under.
_PHOTO_IDS: Dict[tuple, str] = {}

#: A count cap as well as a size one, so a page of tiny thumbnails cannot
#: grow the index without end.
PHOTO_CACHE = 400

_cache_lock = threading.RLock()


def _cache_bytes() -> int:
    """
    The most photograph the process holds, in bytes. A setting.

    Four hundred photographs was the only cap, and a full one averages six
    megabytes: two and a half gigabytes, reached by somebody stepping through
    a few components in the viewer, which fetches the neighbours at full size.
    """
    return max(1, int(settings.PHOTO_CACHE_MB)) * 1024 * 1024


def _owner(api):
    """Whose Merit session a fetch was made with: the api's AuthManager."""
    return getattr(api, 'auth', None)


def _ref(owner):
    try:
        return weakref.ref(owner)
    except TypeError:                   # not weakly referenceable
        return lambda: owner


def _theirs(token: Optional[str], owner) -> Optional[str]:
    """The token, if it is still held and was fetched by `owner`; else None."""
    if not token or owner is None:
        return None
    with _cache_lock:
        held = _PHOTOS.get(token)
        if held is None or held[2]() is not owner:
            return None
        _PHOTOS.move_to_end(token)
        return token


def _keep(owner, key: str, kind: str, body: bytes) -> str:
    """
    Hold one image under a fresh token and let the least recently used go.

    By size as well as by count. The newest is always kept, even alone over
    the cap, because it is the one somebody is waiting to see.
    """
    token = uuid.uuid4().hex
    index = (id(owner), key)
    with _cache_lock:
        _PHOTOS[token] = (kind, body, _ref(owner), index)
        _PHOTO_IDS[index] = token
        held = sum(len(entry[1]) for entry in _PHOTOS.values())
        cap = _cache_bytes()
        while len(_PHOTOS) > 1 and (len(_PHOTOS) > PHOTO_CACHE or held > cap):
            oldest, entry = _PHOTOS.popitem(last=False)
            held -= len(entry[1])
            if _PHOTO_IDS.get(entry[3]) == oldest:
                _PHOTO_IDS.pop(entry[3], None)
    return token


def _serve_photo(token: str):
    """
    One photograph, to the browser asking for it, or a refusal.

    The address is a token, and a token is not a key: it goes into page
    source, into a download link, into a browser's history. So the browser
    has to be signed in, and signed in on the session that fetched the
    photograph, which is the one Merit agreed may see it.
    """
    try:
        mine = session.current().auth
        signed_in = mine.is_authenticated()
    except Exception:                                         # noqa: BLE001
        signed_in = False
    if not signed_in:
        return Response(status_code=401)
    if _theirs(token, mine) is None:
        return Response(status_code=404)
    kind, body = _PHOTOS[token][:2]
    return Response(content=body, media_type=kind,
                    headers={'Cache-Control': 'private, max-age=600'})


def photo_route():
    """Register the route once, the first time a photograph is wanted."""
    if getattr(photo_route, 'done', False):
        return
    photo_route.done = True

    # Async, so it runs on the event loop with the request's session to hand,
    # as the NDT upload route does.
    @nicegui_app.get('/riser-photo/{token}')
    async def _serve(token: str):
        return _serve_photo(token)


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

    # Held per session. Another browser having fetched this photograph is not
    # Merit agreeing this one may see it, so it is asked for again.
    owner = _owner(api)
    wanted = file_id + (':thumb' if thumb else '')
    seen = _theirs(_PHOTO_IDS.get((id(owner), wanted)), owner)
    if seen:
        return seen

    if thumb:
        small = await merit_thumb(api, attachment)
        if small:
            return _keep(owner, wanted, _kind_of(attachment), small)

    full = _theirs(_PHOTO_IDS.get((id(owner), file_id)), owner)
    body = _PHOTOS[full][1] if full else None
    if body is None:
        body = await asyncio.to_thread(api.fetch_file, file_id)
        if not body:
            return None
        full = _keep(owner, file_id, _kind_of(attachment), body)

    if not thumb:
        return full

    # Merit had no thumbnail, so one is made here rather than putting five
    # megabytes into an eighty-eight pixel box.
    made = await asyncio.to_thread(shrink, body)
    return _keep(owner, wanted, 'image/jpeg', made) if made else full


def held_token(attachment: dict, thumb: bool = True,
               api=None) -> Optional[str]:
    """
    The address one photograph is already being served at, or None.

    No fetch. The strip has the thumbnail before anything is clicked, so
    the viewer can put it up at once and let the full one arrive over it --
    which is the difference between a window that appears and a window
    somebody waits several seconds in front of.

    Only one this session fetched, which is why it is told the api: without
    one there is nobody to have fetched it, and the answer is None.
    """
    file_id = str(attachment.get('id') or '')
    owner = _owner(api)
    if not file_id or owner is None:
        return None
    return _theirs(_PHOTO_IDS.get(
        (id(owner), file_id + (':thumb' if thumb else ''))), owner)


def warm(api, attachments, at: int, reach: int = 1):
    """
    Fetch the photographs either side of this one, quietly.

    Stepping through a component's photographs is the common thing to do
    with this window, and each step was a full download somebody waited
    for. The neighbours are asked for once the one in view is up, so the
    next step is a cache hit.
    """
    async def go():
        for step in range(1, reach + 1):
            for index in (at + step, at - step):
                if 0 <= index < len(attachments):
                    await photo_token(api, attachments[index], thumb=False)
    return go()


async def photo_gallery(part, api, twin=None, side: str = '',
                        said=('earlier', 'this visit')):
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
                # In a pair, a photograph opens beside the same part on the
                # other visit. That is the question being asked -- is this
                # pit deeper than it was -- and closing one viewer to open
                # the other answers it from memory.
                if twin is not None:
                    older = (part.photographs if side == 'then'
                             else twin.photographs)
                    newer = (twin.photographs if side == 'then'
                             else part.photographs)
                    await photo_compare(((said[0], older),
                                         (said[1], newer)), api, at)
                    return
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
            # The thumbnail first, which the strip already has, so the
            # window has a picture in it while the full one is fetched.
            # Merit sends the real thing at several megabytes and it used
            # to be several seconds of an empty stage.
            small = held_token(shot, api=api)
            if small:
                ui.run_javascript(f'PV.show("/riser-photo/{small}")')
            else:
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
            # The next one and the one before, so a step is a cache hit.
            step_task(warm(api, [one for _t, one in thumbs], held['at']))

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
/* One engine per stage, looked up by the suffix on its element ids.

   It was a single closure over `pv-stage`, `pv-img` and `pv-level`, which
   is all a viewer showing one photograph needs. Comparing two visits needs
   two stages at once -- the same seal, a year apart, zoomed to the same
   place -- and two of those cannot share one set of ids or one scale.

   The names the single viewer calls still work: no suffix is the stage
   called `pv-stage`, exactly as before. */
window.PV = (function () {
  var held = {};

  function make(suffix) {
    var img, stage, level, scale = 1, fitScale = 1, x = 0, y = 0;
    var dragging = false, lastX = 0, lastY = 0, moved = 0;

    function parts() {
      stage = document.getElementById('pv-stage' + suffix);
      img = document.getElementById('pv-img' + suffix);
      level = document.getElementById('pv-level' + suffix);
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
       then has to be chased with the scrollbars, which is what made the
       first version of this useless for looking at a pit in a seal. */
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

      /* A double-click goes in where it was aimed, and a second one comes
         back out -- so a close look is two clicks in and one click back. */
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
  }

  function of(suffix) {
    suffix = suffix || '';
    if (!held[suffix]) { held[suffix] = make(suffix); }
    return held[suffix];
  }

  /* Every stage that is on the page. What the compare window's controls act
     on: two visits of the same seal are worth looking at at one zoom, and
     driving them apart is a thing somebody would have to keep undoing. */
  function each(what, arg) {
    var done = 0;
    ['-a', '-b'].forEach(function (suffix) {
      if (!document.getElementById('pv-stage' + suffix)) { return; }
      done += 1;
      of(suffix)[what](arg);
    });
    if (!done) { of('')[what](arg); }
  }

  return {
    of: of,
    each: each,
    mount: function (suffix) { of(suffix).mount(); },
    show: function (src, suffix) { of(suffix).show(src); },
    waiting: function (suffix) { of(suffix).waiting(); },
    failed: function (suffix) { of(suffix).failed(); },
    fit: function (suffix) { of(suffix).fit(); },
    actual: function (suffix) { of(suffix).actual(); },
    step: function (factor, suffix) { of(suffix).step(factor); }
  };
})();
</script>
'''




async def photo_compare(sides, api, at: int = 0):
    """
    The same part on two visits, side by side, at one zoom.

    Two stages rather than one, because that is the whole question: is this
    pit deeper than it was. The zoom controls drive both -- a seal a year
    apart is worth looking at at one magnification, and driving the two
    apart is a thing somebody would have to keep undoing -- while the
    arrows are per side, because the photographs are not in correspondence.
    Four shots of a box end and two of the same box end a year later are
    not four pairs.

    `sides` is two (label, thumbs) pairs, older first. A side with no
    photographs says so rather than sitting empty: a part nobody
    photographed on one visit is itself worth seeing.
    """
    (left_said, left), (right_said, right) = (
        (one[0], list(one[1] or ())) for one in sides)
    held = {'-a': min(at, max(len(left) - 1, 0)),
            '-b': min(at, max(len(right) - 1, 0))}
    shots = {'-a': left, '-b': right}
    captions = {}
    stages = {}

    with ui.dialog().props('maximized') as dialog, ui.card().classes(
            'p-0').style('background: #0d0f12; width: 100%;'):
        with ui.column().classes('w-full gap-0').style('height: 100vh;'):
            with ui.row().classes(
                    'w-full items-center justify-between no-wrap').style(
                    'padding: 9px 16px; flex: none;'
                    'border-bottom: 1px solid rgba(255,255,255,.08);'):
                ui.label('Both visits, one zoom').style(
                    'font-size: .82rem; color: #e7eaee; font-weight: 560;')
                with ui.row().classes('items-center gap-1 no-wrap').style(
                        'flex: none;'):
                    _dark_button('zoom_out', "PV.each('step', 1/1.4)",
                                 'Zoom both out')
                    ui.html('<span id="pv-level-a">Fit</span>').style(
                        'font-size: .74rem; color: #9aa4ae; width: 52px;'
                        'text-align: center; font-variant-numeric:'
                        ' tabular-nums;')
                    _dark_button('zoom_in', "PV.each('step', 1.4)",
                                 'Zoom both in')
                    _dark_button('fit_screen', "PV.each('fit')",
                                 'Fit both to the window')
                    _dark_button('crop_free', "PV.each('actual')",
                                 'Both at actual size')
                    _dark_button('close', None, 'Close',
                                 on_click=dialog.close)

            with ui.row().classes('w-full no-wrap').style(
                    'flex: 1; min-height: 0; padding: 0;'):
                for suffix, said in (('-a', left_said), ('-b', right_said)):
                    with ui.column().classes('gap-0').style(
                            'flex: 1; min-width: 0; height: 100%;'
                            + ('border-right: 1px solid rgba(255,255,255,.08);'
                               if suffix == '-a' else '')):
                        with ui.row().classes(
                                'w-full items-center no-wrap').style(
                                'padding: 6px 10px; flex: none; gap: 6px;'):
                            ui.label(said).style(
                                'font-size: .72rem; font-weight: 650;'
                                'letter-spacing: .04em; color: #9aa4ae;'
                                'text-transform: uppercase; flex: none;')
                            captions[suffix] = ui.label().style(
                                'font-size: .74rem; color: #e7eaee;'
                                'overflow: hidden; text-overflow: ellipsis;'
                                'white-space: nowrap; min-width: 0;')
                        with ui.row().classes(
                                'w-full items-center no-wrap').style(
                                'flex: 1; min-height: 0;'):
                            back = ui.button(
                                icon='chevron_left',
                                on_click=lambda s=suffix: _step(s, -1)).props(
                                'flat round dense').style(
                                'color: #e7eaee; flex: none;')
                            stages[suffix] = ui.html(
                                f'<div class="pv-stage" id="pv-stage{suffix}">'
                                f'<img id="pv-img{suffix}" alt=""></div>'
                            ).style('flex: 1; min-width: 0; height: 100%;')
                            on = ui.button(
                                icon='chevron_right',
                                on_click=lambda s=suffix: _step(s, 1)).props(
                                'flat round dense').style(
                                'color: #e7eaee; flex: none;')
                            many = len(shots[suffix]) > 1
                            back.set_visibility(many)
                            on.set_visibility(many)

            ui.label('Drag to move \u00b7 wheel or double-click to zoom where '
                     'you point \u00b7 the controls above move both').style(
                'font-size: .68rem; color: #6f7a85; text-align: center;'
                'padding: 6px 0 8px; flex: none;')

    async def draw(suffix: str):
        mine = shots[suffix]
        stage = stages[suffix]
        if not mine:
            with stage:
                captions[suffix].text = 'No photographs on this visit'
                ui.run_javascript(f'PV.failed("{suffix}")')
            return
        shot = mine[held[suffix]]
        with stage:
            captions[suffix].text = (
                f"{shot.get('originalFilename') or 'photograph'}"
                f"   {held[suffix] + 1} of {len(mine)}")
            small = held_token(shot, api=api)
            if small:
                ui.run_javascript(
                    f'PV.show("/riser-photo/{small}", "{suffix}")')
            else:
                ui.run_javascript(f'PV.waiting("{suffix}")')
        token = await photo_token(api, shot, thumb=False)
        with stage:
            if token is None:
                ui.run_javascript(f'PV.failed("{suffix}")')
                return
            ui.run_javascript(f'PV.show("/riser-photo/{token}", "{suffix}")')
            step_task(warm(api, mine, held[suffix]))

    def _step(suffix: str, by: int):
        mine = shots[suffix]
        if not mine:
            return
        held[suffix] = (held[suffix] + by) % len(mine)
        step_task(draw(suffix))

    dialog.open()
    for suffix in ('-a', '-b'):
        await draw(suffix)
    return dialog
