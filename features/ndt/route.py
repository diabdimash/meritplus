"""
The one door the bytes come through.

A file posted here is handed straight to Merit and not kept. What comes back
is the name Merit stored it under, which the run remembers and the bytes are
let go of. See `carry` for why it is shaped that way rather than as a batch.

FastAPI spools an upload to a temporary file once it is over a megabyte, so a
forty megabyte scan is on disk here rather than in memory, and requests
streams it on from there. The high-water mark for a seventy gigabyte campaign
is therefore one scan.
"""

import asyncio

from fastapi import Request
from fastapi.responses import JSONResponse
from nicegui import app

from core import session
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import carry

#: Where the browser posts. Under the module's own name so it reads in a
#: server log as what it is.
PATH = '/ndt/file'

_wired = False


def wire() -> None:
    """
    Add the route to the app. Safe to call on every page build.

    A route is a property of the application rather than of a page, and a
    page that is opened twice must not add it twice.
    """
    global _wired
    if _wired:
        return
    _wired = True

    @app.post(PATH)
    async def _take_a_file(request: Request):          # noqa: ANN202
        return await receive(request)


async def receive(request: Request):
    """
    One file, through to Merit.

    Every refusal is the same shape and says which of the two ends said no,
    because "upload failed" over a seventy gigabyte campaign is not something
    anybody can act on.
    """
    # Signed in, first. This route reaches Merit with the server's session,
    # so it must not be reachable by a browser that has not signed in.
    try:
        mine = session.current()
        if not mine.auth.is_authenticated():
            return _no(401, 'Not signed in.')
    except Exception:                                         # noqa: BLE001
        return _no(401, 'Not signed in.')

    form = await request.form()
    token = str(form.get('token') or '')
    path = str(form.get('path') or '')
    upload = form.get('file')
    run = carry.carrier.get(token)
    if run is None:
        return _no(409, 'This filing run is no longer open. Start it again.')
    # And theirs. Signed in is not enough: a token is the address of
    # somebody's run, and a file posted into it goes onto their inspection.
    if not run.belongs_to(mine.id):
        if upload is not None and hasattr(upload, 'close'):
            await upload.close()
        logger.warning(f'A file was offered to a filing run opened by another '
                       f'session (run {token[:8]})')
        return _no(403, 'This filing run was started in another session. '
                        'Start it again from this page.')
    if not run.wants(path):
        # Either a file nobody asked for, or one already sent. Both are
        # answered the same way: a browser retrying a file it has already
        # got through should carry on rather than stop.
        if path in run.stored:
            return _yes(run, already=True)
        logger.warning(f'A file nobody asked for was offered: {path}')
        return _no(400, 'That file is not part of this run.')
    if upload is None or not hasattr(upload, 'read'):
        return _no(400, 'No file arrived with that.')

    # Not read into memory. FastAPI has already spooled anything over a
    # megabyte to disk, and the client streams the body from there: reading
    # it here put the whole scan in the heap, and requests then held the
    # encoded copy beside it. Forty megabytes became eighty, three at a time
    # became two hundred and forty, and a small container has not got that.
    handle = getattr(upload, 'file', None)
    if handle is None:
        return _no(400, 'That file came through empty.')

    try:
        # Off the event loop. upload_inspection_file is requests, with retries
        # and a sleeping backoff, and awaiting nothing: run here it held the
        # whole server for the length of every file, on the one path a
        # seventy gigabyte campaign goes through. The auth is read first,
        # because that wants the request context this is still inside.
        auth = session.get_auth()
        api = MeritAPIClient(auth)
        name = getattr(upload, 'filename', None) or _leaf(path)
        stored = await asyncio.to_thread(
            lambda: api.upload_inspection_file(name, handle))
    finally:
        # Closed here whatever happened, so a refusal by Merit does not leave
        # a spooled scan behind on the way out.
        await upload.close()
    if not stored:
        return _no(502, 'Merit would not take the file, or it was empty.')

    run.took(path, stored, int(form.get('size') or 0) or 0)
    return _yes(run)


def _yes(run: carry.Run, already: bool = False):
    return JSONResponse({'ok': True, 'already': already,
                         'sent': run.sent, 'of': len(run.wanted)})


def _no(code: int, said: str):
    return JSONResponse({'ok': False, 'said': said}, status_code=code)


def _leaf(path: str) -> str:
    return str(path or '').replace(chr(92), '/').rpartition('/')[2]
