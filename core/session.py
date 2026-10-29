"""
Per-browser session state.

The app does not authenticate anyone itself: each person signs in with their
own Merit credentials, and the cookies Merit returns are what authorise every
subsequent API call. Those cookies live inside a requests.Session, which cannot
be JSON-serialised into app.storage.user -- so the browser cookie carries only
an opaque session id, and the live objects are held here, server side, keyed by
that id.

Previously each page module created one AuthManager at import time. That is
correct for a single user on their own machine and wrong everywhere else: with
one process serving several browsers, whoever logged in last owned the session
for everybody, and documents uploaded to Merit were attributed to the wrong
person.

Request context only
--------------------
app.storage.user exists while a request is being handled -- inside an @ui.page
function or an event handler -- and not inside a worker thread. So anything
handed to run_in_executor() or job_manager must capture the concrete
AuthManager *before* crossing the thread boundary:

    auth = session.get_auth()                       # in the handler
    await loop.run_in_executor(None, work, auth)    # thread receives the object

Reaching for the session from inside the thread raises rather than silently
falling back to someone else's credentials, which is the failure mode worth
being loud about.
"""

import threading
import uuid
from datetime import datetime, timedelta
from typing import Dict, Optional

from nicegui import app

from core.auth import AuthManager
from core.logger import logger

# Sessions idle longer than this are dropped, releasing their Merit cookies.
SESSION_IDLE_TIMEOUT = timedelta(hours=12)

_lock = threading.RLock()
_sessions: Dict[str, "UserSession"] = {}


class UserSession:
    """One browser's state: its Merit session and the modules bound to it."""

    def __init__(self, session_id: str):
        self.id = session_id
        self.auth = AuthManager()
        # Built at login, because each holds a MeritAPIClient bound to self.auth.
        self.disposition_module = None
        self.hmh_module = None
        self.created_at = datetime.now()
        self.last_seen = datetime.now()
        # Working state a feature needs to outlive a page reload, keyed by
        # whatever that feature wants to call it.
        #
        # A NiceGUI page's state lives in the closure that built it, so a
        # reconnect builds a new one and the old is gone. That is right for a
        # form and wrong for anything a person has spent time on: the NDT
        # loader had eight hundred filenames and a set of corrections read into
        # it, the socket dropped once, and all of it went. Here it is memory
        # rather than a file, held per browser and swept with the session.
        self.notes: Dict[str, object] = {}

    @property
    def user_email(self) -> Optional[str]:
        return self.auth.get_user_email()

    def reset(self):
        """Drop Merit credentials and anything derived from them."""
        self.auth.logout()
        self.disposition_module = None
        self.hmh_module = None


class NoRequestContext(RuntimeError):
    """Raised when session state is reached for outside a request."""


def current_id() -> str:
    """The calling browser's session id, minted on first use."""
    try:
        store = app.storage.user
    except Exception as exc:  # no request context, or storage_secret unset
        raise NoRequestContext(
            "No request context: session state is only available while handling "
            "a request. Capture the AuthManager in the handler and pass it into "
            "the worker thread instead of resolving it there."
        ) from exc

    session_id = store.get('sid')
    if not session_id:
        session_id = uuid.uuid4().hex
        store['sid'] = session_id
    return session_id


def current() -> UserSession:
    """The calling browser's session, created on first use."""
    session_id = current_id()
    with _lock:
        session = _sessions.get(session_id)
        if session is None:
            session = UserSession(session_id)
            _sessions[session_id] = session
            logger.info(f"New session {session_id[:8]} ({len(_sessions)} active)")
        session.last_seen = datetime.now()
        return session


def rotate(signed_in: Optional[AuthManager] = None) -> UserSession:
    """
    Move the calling browser's session to a fresh id. Call it at sign in.

    The id a browser holds before it signs in is one it was handed by a page
    anybody can open, and it went on being the id of the signed-in session
    after. Whoever learned it before -- from a shared machine's storage, a
    log, a screen -- held the key to the session that was about to be signed
    in. A new id at the moment the session becomes worth something closes
    that: the old one points at nothing.

    The session object itself moves, so what it holds -- the Merit login just
    made, notes, jobs keyed to it -- carries across. `signed_in` is the
    AuthManager the login was made on; if the session under the old id is
    gone by the time this runs (swept, or ended in another tab), it is the one
    the new session keeps, rather than a fresh one that is not signed in.
    """
    old = current_id()
    new = uuid.uuid4().hex
    with _lock:
        moved = _sessions.pop(old, None)
        if moved is None:
            moved = UserSession(new)
            if signed_in is not None:
                moved.auth = signed_in
        moved.id = new
        moved.last_seen = datetime.now()
        _sessions[new] = moved
    app.storage.user['sid'] = new
    logger.info(f"Session {old[:8]} is now {new[:8]}")
    return moved


def get_auth() -> AuthManager:
    """The calling browser's AuthManager. Safe to hand to a worker thread."""
    return current().auth


def end_current():
    """Discard the calling browser's session entirely (logout)."""
    try:
        session_id = current_id()
    except NoRequestContext:
        return
    with _lock:
        session = _sessions.pop(session_id, None)
    if session:
        session.reset()
        logger.info(f"Ended session {session_id[:8]} ({len(_sessions)} active)")
    try:
        app.storage.user.pop('sid', None)
    except Exception:
        pass


def remember_email(email: str):
    """
    Remember a login email for this browser so it can be pre-filled.

    Only the address: passwords are never persisted. The previous behaviour
    wrote email and password to a shared config/credentials.json and logged
    everyone in from it, which on a server means one person's account is used
    by whoever opens the page.
    """
    try:
        app.storage.user['email'] = email
    except Exception:
        pass


def remembered_email() -> Optional[str]:
    """The email last used from this browser, if any."""
    try:
        return app.storage.user.get('email')
    except Exception:
        return None


def forget_email():
    try:
        app.storage.user.pop('email', None)
    except Exception:
        pass


def prune(idle_timeout: timedelta = SESSION_IDLE_TIMEOUT) -> int:
    """Drop sessions idle beyond the timeout. Returns how many were removed."""
    cutoff = datetime.now() - idle_timeout
    with _lock:
        stale = [sid for sid, s in _sessions.items() if s.last_seen < cutoff]
        for sid in stale:
            session = _sessions.pop(sid)
            session.reset()
    if stale:
        logger.info(f"Pruned {len(stale)} idle session(s), {len(_sessions)} active")
    return len(stale)


def active_count() -> int:
    with _lock:
        return len(_sessions)


class _AuthProxy:
    """
    Module-level stand-in for the old global ``auth_manager``.

    Every attribute access resolves against the *calling browser's* AuthManager,
    so existing ``auth_manager.is_authenticated()`` style call sites keep working
    while no longer sharing one Merit session across everyone. Deliberately not a
    real AuthManager: there is no object here to accidentally hold credentials.

    Only valid inside a request context. Bind the real object via get_auth()
    before handing work to a thread.
    """

    def __getattr__(self, name):
        return getattr(current().auth, name)

    def __repr__(self):
        try:
            return f"<session auth for {current().id[:8]}>"
        except NoRequestContext:
            return "<session auth: no request context>"


#: Drop-in replacement for the former per-module ``auth_manager`` global.
auth_manager = _AuthProxy()
