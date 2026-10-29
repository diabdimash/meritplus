"""
API Client for Merit system
Handles all API interactions with proper error handling and retries
"""

import contextvars
import requests
import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from http.cookiejar import DefaultCookiePolicy
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from requests.adapters import HTTPAdapter
from core.logger import logger
from core.auth import AuthManager
from core.timing import Ledger
from config.settings import settings
from domain.serials import same_serial


#: Merit's document types. The record is the same either way; the type is what
#: tells a certificate from a data book in its own screens.
ATTACHMENT_CERTIFICATE = '1'
ATTACHMENT_DATA_BOOK = '4'


def _weigh(response) -> int:
    """
    How big a response was, without reading it twice.

    Content-Length where the server sends one, the body's own length where it
    does not. Never an exception: a size is a nice-to-have and must not be
    the reason a read fails.
    """
    try:
        said = (response.headers or {}).get('Content-Length')
        if said is not None:
            return int(said)
        return len(response.content or b'')
    except Exception:
        return 0


def _stamp(moment: Optional[datetime]) -> Optional[int]:
    """A date as Merit takes it, or nothing. Merit accepts null for no expiry."""
    return int(moment.timestamp()) if moment else None


def _patience_for(weight: int) -> int:
    """
    How long to wait for Merit to answer an upload of this many bytes.

    A flat thirty seconds is the read timeout for everything else and it is
    wrong for this: Merit takes a 175 MB scan at whatever rate its storage
    allows and answers only once it has the lot. Half a megabyte a second is
    allowed for, plus a minute for the answer itself. Generous on purpose,
    because a timeout here does not fail the file -- it sends the whole
    thing again.
    """
    return max(120, 60 + int(weight) // (512 * 1024))


def _multipart(name: str, blob):
    """
    One file as a multipart body, on disk, ready to be streamed.

    Assembled here rather than handed to requests because requests encodes a
    multipart body in memory, twice over for a file: once reading it and once
    holding the encoded result. On a forty megabyte scan that is eighty
    megabytes of process, and three uploads at once is what takes a small
    container down.

    Gives back an open temporary file positioned at the start, and the
    Content-Type carrying its boundary. The caller closes it, which deletes
    it.
    """
    line = uuid.uuid4().hex
    said = str(name or 'file')
    for bad in ('"', '\r', '\n'):
        said = said.replace(bad, '')
    head = (
        f'--{line}\r\n'
        f'Content-Disposition: form-data; name="file"; filename="{said}"\r\n'
        f'Content-Type: application/octet-stream\r\n\r\n'
    ).encode()
    tail = f'\r\n--{line}--\r\n'.encode()

    # Disk above a megabyte, memory below it: a small .csv never touches the
    # filesystem and a large .scn never sits in the heap.
    envelope = tempfile.SpooledTemporaryFile(max_size=1024 * 1024)
    envelope.write(head)
    if isinstance(blob, (bytes, bytearray)):
        if not blob:
            envelope.close()
            return None
        envelope.write(blob)
    elif hasattr(blob, 'read'):
        try:
            blob.seek(0)
        except (OSError, AttributeError):
            pass
        shutil.copyfileobj(blob, envelope, 1024 * 1024)
    else:
        envelope.close()
        return None
    envelope.write(tail)

    if envelope.tell() <= len(head) + len(tail):
        envelope.close()
        return None            # nothing between the wrappers
    envelope.seek(0)
    return envelope, f'multipart/form-data; boundary={line}'


def _status_name(code) -> str:
    """A status by name and number, so a log line reads without a lookup."""
    names = {1: 'DRAFT', 2: 'PENDING', 3: 'CONFIRMED', 4: 'REJECTED'}
    return f'{names.get(int(code), "?")} ({code})'


def _reason(response) -> str:
    """
    What Merit said went wrong, out of whichever field it used.

    Merit answers errors as JSON sometimes and as an HTML error page others.
    Both are worth showing; neither is worth showing in full.
    """
    try:
        body = response.json() or {}
        for key in ('message', 'error', 'ErrorMessage', 'detail'):
            said = body.get(key)
            if said:
                return str(said)[:300]
    except Exception:                                         # noqa: BLE001
        pass
    text = (getattr(response, 'text', '') or '').strip()
    if not text or text.lstrip().startswith('<'):
        return ''
    return text[:300]


def _type_id(row: Dict) -> Optional[int]:
    """
    An inspection's kind, as a number, however Merit wrote it.

    A search row carries ``{"type": {"id": 3, "name": "ADHOC"}}``; a saved
    inspection carries ``"type": 3``. Both turn up, and reading only one of
    them filters every inspection out without saying so.
    """
    raw = row.get('type') if isinstance(row, dict) else None
    if isinstance(raw, dict):
        raw = raw.get('id')
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _when(row: Dict) -> Optional[datetime]:
    """The inspection's date, from whichever field this deployment used."""
    if not isinstance(row, dict):
        return None
    for name in ('dateCreated', 'date', 'submittedDate', 'inspectionDate'):
        raw = row.get(name)
        if raw in (None, ''):
            continue
        try:
            if isinstance(raw, (int, float)):
                return datetime.fromtimestamp(raw)
            return datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
        except (ValueError, OSError, OverflowError):
            continue
    return None


def _with_page(payload: Dict, page: int, count: int) -> Dict:
    """
    The same payload, asking for one particular page of it.

    Where the payload keeps its page: under `data` where it has one, at the
    top where it has not. Every search so far wraps in `data`; a payload
    that did not would otherwise be asked for page one on every page and
    the last copy called a fleet.
    """
    asked = dict(payload)
    if isinstance(asked.get('data'), dict):
        data = dict(asked['data'])
        data['page'] = page
        data['count'] = count
        asked['data'] = data
    else:
        asked['page'] = page
        asked['count'] = count
    return asked


#: Rows per page. Merit's own dashboard asks for a hundred at a time; this is
#: larger because this reads a fleet rather than a screen, and small enough
#: that a page is not a payload nobody can hold.
PAGE = 500

#: How many requests are in the air at once.
#:
#: Enough to turn nine seconds of waiting into two; few enough that this is
#: not the thing that takes somebody's API down. Merit is being asked the
#: same questions either way -- the change is only that this stops waiting
#: for each answer before asking the next.
AT_ONCE = 6


#: Threads the whole process may lend to fan-outs, between every user.
#:
#: One pool, made once and kept. A pool per call was a new set of threads per
#: call, and because every thread got its own HTTP session that was a new
#: TCP and TLS handshake for three requests in four: four hundred detail
#: reads opened three hundred sessions. Kept threads keep nothing of anyone's
#: -- what a request carries is passed to it -- so sharing them between users
#: shares only the waiting.
#:
#: Bounded for the whole process rather than per caller. `workers` still
#: caps how much of it any one call takes, so one person's fleet read cannot
#: occupy every thread, and the caller always works alongside its helpers,
#: so a full pool slows a read rather than stopping it.
POOL_SIZE = 32

_POOL: Optional[ThreadPoolExecutor] = None
_POOL_MADE = threading.Lock()


def _pool() -> ThreadPoolExecutor:
    """The process's one fan-out pool, made on first use."""
    global _POOL
    if _POOL is None:
        with _POOL_MADE:
            if _POOL is None:
                _POOL = ThreadPoolExecutor(max_workers=POOL_SIZE,
                                           thread_name_prefix='merit-read')
    return _POOL


def all_at_once(jobs, workers: int = AT_ONCE) -> List:
    """
    Run several independent waits at once, answers in the order asked.

    For work that is per rig however it is asked: `searchLibrary` cannot take
    more than one site without losing which rig a document is on, and
    `searchStatusDashboard` charges about 184ms a rig inside a single call.
    Both are the same shape -- a queue of independent waits -- and waiting on
    them one after another is the whole cost.

    A single job is run here rather than in a pool, so nothing pays for a
    thread it does not need and a one-rig read behaves exactly as before.

    The jobs are a queue that the caller and up to `workers - 1` helpers from
    the shared pool take from, rather than one task each in the pool. That is
    what lets the pool be shared and bounded without deadlocking: the
    analytics read runs three reads at once and one of those fans fifty-two
    library calls out again, so with every pool thread busy waiting on its
    own inner jobs, inner jobs queued behind them would never start. Here a
    caller only ever waits on jobs somebody has already started -- whatever
    nobody has picked up, it runs itself.
    """
    jobs = list(jobs)
    if len(jobs) < 2:
        return [job() for job in jobs]
    # Each job carries a copy of the caller's context. A plain submit does
    # not -- unlike asyncio.to_thread -- and the timings depend on it: the
    # span a request happened inside is held in a context variable, so
    # without this every pooled call came back belonging to nothing.
    # A copy each, because one Context cannot be entered twice at once.
    contexts = [contextvars.copy_context() for _ in jobs]
    answers: List[Any] = [None] * len(jobs)
    failed: List[Optional[BaseException]] = [None] * len(jobs)
    lock = threading.Lock()
    queue = {'next': 0, 'left': len(jobs)}
    finished = threading.Event()

    def take() -> Optional[int]:
        with lock:
            at = queue['next']
            if at >= len(jobs):
                return None
            queue['next'] = at + 1
            return at

    def run_queue() -> None:
        while True:
            at = take()
            if at is None:
                return
            try:
                answers[at] = contexts[at].run(jobs[at])
            except BaseException as exc:                      # noqa: BLE001
                # Kept and raised in the caller, in the order asked, as a
                # future's result() would have.
                failed[at] = exc
            finally:
                with lock:
                    queue['left'] -= 1
                    if not queue['left']:
                        finished.set()

    pool = _pool()
    for _ in range(min(workers, len(jobs)) - 1):
        pool.submit(run_queue)
    run_queue()
    finished.wait()
    for exc in failed:
        if exc is not None:
            raise exc
    return answers


class _SharedAdapter(HTTPAdapter):
    """
    The process's connection pool to Merit, which no one session may close.

    Mounted on every client's session, so it is not any one of theirs to
    shut: `Session.close()` closes what is mounted on it, and one client
    closing would drop every other user's open connections mid-read.
    """

    def close(self):  # noqa: D401 - deliberately nothing
        pass


#: Kept connections to Merit, shared by every client in the process.
#:
#: A connection is a socket and a TLS session, nothing of a user's: cookies
#: and headers go on each request, not on the connection. So the pool is
#: shared by everybody, and only the cookie jar -- the one part of a
#: `requests.Session` that is about a person -- stays per client. Sized for
#: the fan-out pool plus the threads callers read from, so a full fan-out
#: does not open and throw away connections past the cap.
_ADAPTER = _SharedAdapter(pool_connections=4, pool_maxsize=POOL_SIZE + 8)


def _client_session() -> requests.Session:
    """
    One client's HTTP session: the shared connections, and a jar that keeps
    nothing.

    The jar refuses every cookie a response sets. Every request already
    carries its user's cookies explicitly, so the jar was never what signed
    a request in; and a jar that is never written is one that many threads
    can read at once. `requests` iterates the jar without its lock when it
    merges cookies, so a Set-Cookie arriving on one thread while another
    request was being prepared was a "dictionary changed size" waiting to
    happen. Empty, it is shared safely.
    """
    held = requests.Session()
    held.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    held.mount('https://', _ADAPTER)
    held.mount('http://', _ADAPTER)
    return held


#: Guards making a client's session once, when its first two requests race.
_SESSION_MADE = threading.Lock()
#: Guards the shortfall lists, which threads append to after checking.
_HELD = threading.Lock()


#: Rigs per status-dashboard request. Merit charges roughly 184ms a rig
#: and does it all inside one call, so the only way to shorten it is to ask
#: for fewer rigs at a time and ask several times at once. Nine keeps a
#: fifty-two rig fleet to six requests, which is one round of the pool.
PER_DASHBOARD = 9

#: The most rows worth asking for in a single page, when paging has gone
#: wrong and the whole set has to be fetched at once. Above this the cure
#: would be worse than the fault.
ONE_PAGE = 25_000

#: A page count nothing legitimate reaches. Merit reporting a total it will
#: not serve would otherwise be an endless loop against somebody's API.
PAGE_CAP = 60


@dataclass
class Reading:
    """
    Every row of a search, and whether that is provably every row.

    `complete` is the point of this class. A list of rows cannot say whether
    it is the whole answer or the first page of one, and every caller that
    took a list and counted it was quietly reporting a page as a fleet. Merit
    sends a total beside every search; this is that total, checked.
    """
    rows: List[Dict] = field(default_factory=list)
    #: What Merit said matched. None means Merit did not say, which is not
    #: the same as nought and not the same as complete.
    total: Optional[int] = None
    #: Merit's total, reached.
    complete: bool = False
    #: Why not, when not. Empty when complete.
    trouble: str = ''
    #: Short of the total, but this is every row the endpoint will give.
    #:
    #: Asked page by page and again as one whole page, the same rows came
    #: back both times. There is no further way to ask, so the rows are not
    #: a hole somebody can read again to fill -- they are the answer, beside
    #: a total that counts something the search leaves out.
    #:
    #: Kept apart from `complete` on purpose. A server that silently caps
    #: every response at the same number looks exactly like this from
    #: outside, and calling that complete is how a fleet quietly loses four
    #: hundred joints. So it stays not-complete, and only the wording
    #: softens.
    served_all: bool = False

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self):
        return iter(self.rows)

    @property
    def short_by(self) -> int:
        """How many rows Merit counted and did not hand over."""
        if self.total is None:
            return 0
        return max(0, self.total - len(self.rows))


class MeritAPIClient:
    """Client for interacting with Merit API"""
    
    def __init__(self, auth_manager: AuthManager):
        self.auth = auth_manager
        self.base_url = settings.BASE_URL
        #: One site's risers, read once per client. See `risers_on_site`.
        self._rosters: Dict[str, List[Dict]] = {}
        #: Per thread: what is being asked, the total beside this thread's
        #: last search, and its last paged read.
        #:
        #: None of it is on the client itself any more. One client is shared
        #: by reads running at once -- analytics runs three, and one of them
        #: fans fifty-two library searches out -- and a total held on the
        #: client was whichever search had answered last. A 1,200-row walk
        #: picked up a five-row site's total, stopped at its first page and
        #: was stamped complete with 500 rows. The walk now carries its own
        #: total and failure from call to call; only the public "what did
        #: my last search say" is kept, and kept per thread, so it answers
        #: for the search the asking thread made.
        #:
        #: What is being asked lives here too. Held on the client it leaked
        #: between threads the moment reads fanned out: six dashboard chunks
        #: and fifty-two library calls all came back labelled
        #: searchStatusDashboard, so the one instrument that says where the
        #: time goes was pointing at the wrong endpoint.
        self._local = threading.local()
        #: This client's HTTP session, made on first use off the main thread.
        #: One per client rather than one per thread: its connections are the
        #: process's shared pool, so a new thread no longer means a new
        #: handshake, and its jar is this client's and keeps nothing. See
        #: `_client_session`.
        self._http: Optional[requests.Session] = None
        #: The latest reading and total on any thread, for a thread that has
        #: not searched itself. See `last_reading`.
        self._latest_reading: Optional[Reading] = None
        self._latest_total: Optional[int] = None
        #: Where this client's time went. Always on: it costs a clock read
        #: per request, and a measurement nobody has to remember to switch on
        #: is the only kind that is there when something is slow.
        self.timing = Ledger()
        #: Every read this client has made that could not be shown to be
        #: whole. Collected rather than only logged: a shortfall makes every
        #: figure derived from it too low, and a number that is too low reads
        #: as good news. The page says so; the log is read by nobody.
        self.shortfalls: List[str] = []
        #: Reads that came back short and cannot come back fuller -- Merit
        #: counting more than it serves. Kept apart from `shortfalls`: one is
        #: a hole worth reading again for, the other is the shape of the
        #: endpoint, and an alarm that fires on every read stops being read.
        self.underserved: List[str] = []
    
    def search_inspections(self, site_ids: List[str], count: int = 300) -> Optional[Dict]:
        """
        Search for inspections across multiple sites
        
        Args:
            site_ids: List of site IDs to search
            count: Maximum number of results
        
        Returns:
            API response with inspection data or None on failure
        """
        try:
            url = f"{self.base_url}/searchInspections"
            
            payload = {
                "data": {
                    "term": "",
                    "count": count,
                    "page": 1,
                    "sortDir": "desc",
                    "sortCol": "date",
                    "filters": {
                        "status": [],
                        "type": [],
                        "submittedAfter": None,
                        "siteids": site_ids
                    }
                }
            }
            
            response = self._make_request('POST', url, json=payload)
            
            if response and response.status_code == 200:
                data = response.json()
                logger.info(f"Found {len(data.get('data', {}).get('inspections', []))} inspections")
                return data
            else:
                logger.error(f"Failed to search inspections: {response.status_code if response else 'No response'}")
                return None
                
        except Exception as e:
            logger.error(f"Error searching inspections: {str(e)}")
            return None
    
    #: Merit's own numbering, from domain/catalogs.json. Named here because
    #: the filing code reads as a sentence with them and as a puzzle without.
    MAJOR, ANNUAL, ADHOC = 1, 2, 3
    DRAFT, PENDING, CONFIRMED, REJECTED = 1, 2, 3, 4

    def find_inspections(self, site_ids: List[str],
                         types: Optional[List[int]] = None,
                         since: Optional[datetime] = None,
                         until: Optional[datetime] = None,
                         count: int = 300) -> List[Dict]:
        """
        The inspections a scan could be filed against, newest first.

        Narrowed by kind and by date because the answer is otherwise every
        inspection the rig has ever had. Only ad hoc and major inspections
        take NDT files, so those are the default: offering an annual would
        offer somewhere the file cannot go.

        `until` is applied here rather than asked of Merit. searchInspections
        takes a `submittedAfter` and nothing for the other end, so the far end
        of a range has to be trimmed from what comes back.
        """
        kinds = list(types) if types else [self.MAJOR, self.ADHOC]
        payload = {
            "data": {
                "term": "",
                "count": count,
                "page": 1,
                "sortDir": "desc",
                "sortCol": "date",
                "filters": {
                    "status": [],
                    "type": kinds,
                    "submittedAfter": _stamp(since),
                    "siteids": list(site_ids),
                },
            }
        }
        response = self._make_request(
            'POST', f"{self.base_url}/searchInspections", json=payload)
        if not response or response.status_code != 200:
            logger.error("Could not search inspections: "
                         f"{response.status_code if response else 'no response'}")
            return []
        try:
            found = ((response.json() or {}).get('data') or {})
        except ValueError:
            logger.error("Inspection search returned something that is not JSON")
            return []
        rows = found.get('inspections') or []

        # Merit has been seen to ignore an empty type filter and, on some
        # deployments, the type filter altogether. Filtering again here costs
        # nothing and means a file can never be offered an annual inspection,
        # which is the one outcome that must not happen.
        wanted = set(kinds)
        out = []
        for row in rows:
            if _type_id(row) not in wanted:
                continue
            when = _when(row)
            if until and when and when > until:
                continue
            if since and when and when < since:
                continue
            out.append(row)
        logger.info(f"{len(out)} inspections can take files, of {len(rows)} read")
        return out

    def upload_inspection_file(self, name: str, blob) -> Optional[str]:
        """
        Put one file on Merit and give back the name it stored it under.

        That name is the whole point: the inspection record points at it, so
        an attachment saved without one points at nothing.

        `blob` is bytes or an open file. A file is preferred and is what the
        upload route passes, because of how the body gets built:

        requests reads any file it is handed straight into memory to encode
        the multipart body, and then holds the encoded body too. A forty
        megabyte scan therefore cost eighty megabytes of process, three
        uploads at once cost two hundred and forty, and a small container
        does not have that. So the envelope is assembled into a temporary
        file on disk instead, and requests streams it from there with a
        length it can measure. Peak memory becomes a copy buffer.

        Content-Type is left off the headers deliberately, as it is for the
        library upload: the session sets application/json, and the boundary
        has to travel with the multipart type or Merit cannot read the body.
        """
        headers = {
            'Accept': '*/*',
            'User-Agent': self.auth.get_session_headers().get('User-Agent', ''),
            'X-Requested-With': 'XMLHttpRequest',
        }
        body = _multipart(name, blob)
        if body is None:
            logger.error(f"Nothing to upload for {name}")
            return None
        envelope, kind = body
        envelope.seek(0, 2)
        weight = envelope.tell()
        envelope.seek(0)
        # Said at both ends, with the size and the time, because this is the
        # leg nothing else can see. The browser watches its own bytes reach
        # this server and then waits; whether Merit is slow or stuck is only
        # knowable from here.
        began = time.monotonic()
        logger.info(f"Sending {name} to Merit, {weight / 1048576:.0f} MB")
        try:
            response = self._make_request(
                'POST', f"{self.base_url}/inspectionFiles",
                headers={**headers, 'Content-Type': kind},
                data=envelope,
                timeout=(settings.REQUEST_TIMEOUT, _patience_for(weight)))
        finally:
            envelope.close()
        took = time.monotonic() - began

        # `is None`: a 500 response is falsy, so the old reading logged
        # "no response" for a refusal Merit had explained.
        if response is None or response.status_code not in (200, 201):
            logger.error(
                f"Upload of {name} failed after {took:.0f} s: "
                + ('no response' if response is None else
                   f'{response.status_code} {_reason(response)}'.strip()))
            return None
        try:
            body = response.json() or {}
        except ValueError:
            logger.error(f"Upload of {name} returned something that is not JSON")
            return None
        data = body.get('data')
        data = data if isinstance(data, dict) else {}
        # Merit answers with its own success flag inside a successful request,
        # and has been seen to say 200 over a refusal.
        if data.get('Success') is False:
            logger.error(f"Merit refused {name}: {data.get('ErrorMessage')}")
            return None
        stored = data.get('GeneratedFilename')
        if not stored:
            logger.error(f"Merit took {name} but named no stored copy")
            return None
        logger.info(f"Merit took {name} in {took:.0f} s, "
                    f"{weight / 1048576 / max(took, 0.001):.1f} MB/s")
        return str(stored)

    def save_inspection(self, inspection: Dict) -> Tuple[bool, str]:
        """
        Write an inspection back, whole.

        Merit takes the entire record rather than a patch, so what goes up is
        what came down with the attachments added. Anything dropped on the way
        through is dropped from the inspection, which is why the payload is
        never rebuilt from parts.

        Saving puts the inspection into DRAFT whatever it was before. That is
        Merit's behaviour, not a choice made here, and it is why filing is
        three calls rather than one.
        """
        response = self._make_request(
            'POST', f"{self.base_url}/saveInspection",
            json={"data": {"inspection": inspection}}, keep_errors=True)
        return self._said_yes(response, 'save the inspection')

    def change_inspection_status(self, inspection_id: str, status: int,
                                 notify: str = '-1') -> Tuple[bool, str]:
        """
        Move an inspection to submitted or confirmed.

        Two calls in sequence, because Merit will not take a saved draft
        straight to confirmed: DRAFT -> PENDING -> CONFIRMED. `notify` is
        Merit's "tell this user"; -1 is nobody, which is what its own screen
        sends when the box is left alone.
        """
        # One attempt, and the error kept. A refused transition is Merit's
        # answer rather than its weather: asking three times gets the same
        # 500 three times, six seconds later, with the reason still thrown
        # away.
        # Wrapped in `data`, like every other write here. The first live run
        # sent it bare, on a capture that showed only the inner body, and
        # Merit answered {"error": "'data'"} -- a key error from its own
        # handler, which is as clear as an API ever is about what it wanted.
        response = self._make_request(
            'POST', f"{self.base_url}/changeInspectionStatus",
            json={"data": {"userToNotify": {"id": str(notify)},
                           "inspection": {"id": str(inspection_id),
                                          "status": {"id": int(status)}}}},
            retries=1, keep_errors=True)
        return self._said_yes(response, f'set status to {_status_name(status)}')

    def _said_yes(self, response, what: str) -> Tuple[bool, str]:
        """
        Whether Merit did it, and what it said if not.

        Merit answers a refusal with 200 and success: false, so the status
        code alone is not an answer. A write that reports itself as done when
        it was not is the worst thing this module could do.
        """
        # `is None`, not falsiness. requests defines a response's truth as
        # its `ok`, so a 500 -- the case this function exists for -- is
        # falsy, and the reason Merit gave was reported as no answer at all.
        if response is None:
            return False, f'No answer from Merit trying to {what}.'
        if response.status_code >= 400:
            # Merit's own words where it has any. A 500 with a reason in it is
            # a different problem from a 500 with nothing, and "no response"
            # for both is how a fault stays unexplained.
            said = _reason(response)
            return False, (f'Merit returned {response.status_code} trying to '
                           f'{what}.' + (f' It said: {said}' if said else ''))
        try:
            body = response.json() or {}
        except ValueError:
            return False, f'Merit answered {what} with something that is not JSON.'
        if body.get('success') is False:
            return False, str(body.get('message') or
                              f'Merit refused to {what} and said nothing.')
        return True, ''

    def get_inspection_detail(self, inspection_id: str) -> Optional[Dict]:
        """
        Get detailed inspection data
        
        Args:
            inspection_id: Inspection ID
        
        Returns:
            Detailed inspection data or None on failure
        """
        try:
            url = f"{self.base_url}/getInspection?id={inspection_id}&_={int(time.time() * 1000)}"
            
            response = self._make_request('GET', url)
            
            if response and response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get inspection {inspection_id}: {response.status_code if response else 'No response'}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting inspection detail: {str(e)}")
            return None
    
    def get_assessment(self, assessment_id: str) -> Optional[Dict]:
        """
        One assessment in full, by id.

        The riser row carries only the soonest next inspection date and which
        kind it is. Everything else an assessment decided -- the next major and
        next annual on their own clocks, the remaining life of each component,
        and the condition it left the riser in -- lives here and nowhere else.

        So this is asked for one riser at a time, when somebody opens it. Asked
        for a fleet it would be one request per joint, which is hundreds; asked
        for the joint in front of you it is one.

        Shaped like getInspection above, which is the house pattern for
        fetching a single record.
        """
        try:
            url = (f"{self.base_url}/getAssessment?id={assessment_id}"
                   f"&_={int(time.time() * 1000)}")
            response = self._make_request('GET', url)
            if response and response.status_code == 200:
                return response.json()
            logger.error(
                f"Failed to get assessment {assessment_id}: "
                f"{response.status_code if response else 'no response'}")
            return None
        except Exception as exc:
            logger.error(f"Error getting assessment detail: {exc}")
            return None

    def get_riser_info(self, riser_id: str) -> Optional[Dict]:
        """
        Get riser information including buoyancy data
        
        Args:
            riser_id: Riser ID
        
        Returns:
            Riser information or None on failure
        """
        try:
            url = f"{self.base_url}/getRiser?riserid={riser_id}&_={int(time.time() * 1000)}"
            
            response = self._make_request('GET', url)
            
            if response and response.status_code == 200:
                data = response.json()
                if data.get('success') and data.get('data', {}).get('riser'):
                    return data['data']['riser']
            
            return None
                
        except Exception as e:
            logger.error(f"Error getting riser info: {str(e)}")
            return None
    
    def fetch_file(self, file_id: str) -> Optional[bytes]:
        """
        One attachment as bytes, for showing rather than saving.

        `download_file` below writes to disk, which is what the disposition
        report needs. A page that wants to put a photograph on screen needs
        the bytes and nothing on disk, so it asks here instead of writing a
        temporary file and reading it straight back.
        """
        try:
            url = f"{self.base_url}/getInspectionFiles/{file_id}"
            # Asked once. Merit answers 500 for a file it will not serve, so
            # retrying is three requests and several seconds of backoff to be
            # told the same thing again, once per photograph on the page.
            response = self._make_request('GET', url, retries=1)
            if response and response.status_code == 200:
                return response.content
            logger.error(
                f"Failed to fetch file {file_id}: "
                f"{response.status_code if response else 'no response'}")
            return None
        except Exception as exc:
            logger.error(f"Error fetching file: {exc}")
            return None

    def fetch_file_thumb(self, file_id: str) -> Optional[bytes]:
        """
        Merit's own thumbnail for one attachment.

        Merit's inspection page fetches these from `getInspectionFileThumb`,
        and they are what a strip of eighty-eight pixel squares should show:
        a full photograph off `getInspectionFiles` runs to five megabytes.

        Asked once, like `fetch_file`, because a 500 here means Merit has no
        thumbnail under that name rather than that Merit is busy.
        """
        try:
            url = f"{self.base_url}/getInspectionFileThumb/{file_id}"
            response = self._make_request('GET', url, retries=1)
            if response and response.status_code == 200:
                return response.content
            logger.info(
                f"No thumbnail at {file_id}: "
                f"{response.status_code if response else 'no response'}")
            return None
        except Exception as exc:
            logger.error(f"Error fetching thumbnail: {exc}")
            return None

    def download_file(self, file_id: str, output_path: str) -> bool:
        """
        Download an inspection file
        
        Args:
            file_id: File attachment ID
            output_path: Path to save the file
        
        Returns:
            True if download successful, False otherwise
        """
        try:
            url = f"{self.base_url}/getInspectionFiles/{file_id}"
            
            response = self._make_request('GET', url, stream=True)
            
            if response and response.status_code == 200:
                with open(output_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                return True
            else:
                logger.error(f"Failed to download file {file_id}: {response.status_code if response else 'No response'}")
                return False
                
        except Exception as e:
            logger.error(f"Error downloading file: {str(e)}")
            return False
    
    def _make_request(self, method: str, url: str, **kwargs) -> Optional[requests.Response]:
        """
        Make HTTP request with retries and error handling
        
        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            **kwargs: Additional request parameters
        
        Returns:
            Response object or None on failure
        """
        headers = kwargs.pop('headers', self.auth.get_session_headers())
        cookies = kwargs.pop('cookies', self.auth.cookies)
        timeout = kwargs.pop('timeout', settings.REQUEST_TIMEOUT)
        # Most calls should retry a 500: Merit is briefly busy and the second
        # ask works. A few know that a 500 is Merit's answer rather than its
        # weather, and those say so instead of asking three times.
        tries = kwargs.pop('retries', None) or settings.MAX_RETRIES
        # A 500 is usually Merit being briefly busy, and the response is worth
        # nothing. For the few calls where it is Merit's considered answer,
        # the body carries the reason and throwing it away leaves whoever is
        # looking at the screen with "no response" and nothing to act on.
        keep_errors = kwargs.pop('keep_errors', False)

        what = (getattr(self._here(), 'asking', None)
                or url.rsplit('/', 1)[-1].split('?')[0] or url)
        page = int(((kwargs.get('json') or {}).get('data') or {}).get('page')
                   or 1) if isinstance(kwargs.get('json'), dict) else 1

        for attempt in range(tries):
            try:
                # A body that is a file is rewound for every attempt after
                # the first. A retry used to send it from wherever the last
                # attempt had left it, which for a scan was the end: a
                # timeout on a 175 MB upload was followed by two more
                # attempts that each sent nothing at all.
                body = kwargs.get('data')
                if attempt and hasattr(body, 'seek'):
                    body.seek(0)
                # Timed around the request only. Retries are timed with it,
                # on purpose: three attempts at a sick endpoint really did
                # cost that, and averaging it away would hide the reason a
                # read was slow.
                with self.timing.measure(what, page) as call:
                    response = self._session().request(
                        method=method,
                        url=url,
                        headers=headers,
                        cookies=cookies,
                        timeout=timeout,
                        **kwargs
                    )
                    call.ok = response.status_code < 400
                    call.size = _weigh(response)

                # Success
                if response.status_code < 500:
                    return response

                if keep_errors:
                    logger.warning(
                        f"Server error {response.status_code} from "
                        f"{url.rsplit('/', 1)[-1]}: "
                        f"{(response.text or '')[:400]}")
                    return response

                # Server error - retry. Merit's own words go in the log:
                # three bare "500, attempt n/3" lines said a search was
                # refused and nothing about why, and the body that would
                # have said was thrown away each time.
                said = getattr(response, 'text', '')
                logger.warning(
                    f"Server error {response.status_code}, attempt "
                    f"{attempt + 1}/{tries}"
                    + (f": {said[:300]}" if isinstance(said, str) and said
                       else ''))
                
            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout, attempt {attempt + 1}/{tries}")
            except requests.exceptions.RequestException as e:
                logger.warning(f"Request error: {str(e)}, attempt {attempt + 1}/{tries}")
            
            # Wait before retry (exponential backoff)
            if attempt < tries - 1:
                time.sleep(2 ** attempt)

        logger.error(f"Failed after {tries} attempts: {url}")
        return None
    
    def _here(self):
        """
        This thread's slot on this client: what it is asking, and what its
        last search said.

        Made here when missing, because tests build clients without
        `__init__` and a read must not fail for want of somewhere to note
        its own total.
        """
        held = self.__dict__.get('_local')
        if held is None:
            held = self._local = threading.local()
        return held

    @property
    def last_reading(self) -> Optional[Reading]:
        """
        The last paged search made on this thread, with its own account of
        completeness.

        Per thread because the client is shared by reads running at once:
        asked from the thread that searched, it is that search's reading and
        not whichever other one finished last.

        A thread that has made no search here gets the client's latest
        instead. Pages search in a worker and ask on the event loop -- one
        client, one search, two threads -- and for them "the last search" has
        only ever had one answer. Code reading several searches at once on
        one client asks from the thread that searched.
        """
        here = self._here()
        if hasattr(here, 'reading'):
            return here.reading
        return self.__dict__.get('_latest_reading')

    @property
    def last_total(self) -> Optional[int]:
        """
        What Merit said this thread's last search matched, or None if it did
        not say.

        None rather than the number of rows returned: those are different
        facts, and a caller counting rows when Merit sent a total would report
        a page as if it were the whole thing.

        Falls back to the client's latest on a thread that has not searched,
        as `last_reading` does and for the same reason.
        """
        here = self._here()
        if hasattr(here, 'total'):
            return here.total
        return self.__dict__.get('_latest_total')

    #: Every lifecycle state Merit has, including the two its own default
    #: leaves out. A caller wanting the whole roster rather than the working
    #: fleet passes this, and says why it wants it.
    EVERY_STATE = ['0', '1', '2', '3', '4', '5']

    def search_risers(self, site_ids: List[str], count: int = 2000,
                      *, expired: bool = False, overdue: bool = False,
                      assessment_due: bool = False, valid: bool = False,
                      cert_before: Optional[datetime] = None,
                      inspection_before: Optional[datetime] = None,
                      state: Optional[List[str]] = None,
                      now: Optional[datetime] = None) -> List[Dict]:
        """
        Risers on the given sites, narrowed by Merit's own filters.

        The COS sheet is keyed by serial number or by joint number and Merit is
        the only place that pairs the two, so by default the whole roster is
        fetched once and matched locally rather than searched once per row.

        The filters exist because Merit already knows which joints are expired,
        overdue or due assessment, and it is the authority on all three. Asking
        it is one request and gives its answer; fetching every riser to work it
        out here would be hundreds of requests and would give mine, which could
        differ from what the customer sees in Merit itself.

        `state` asks for every lifecycle state bar scrapped and not-in-program,
        because a joint can hold a valid certificate while preserved or in
        repair. That is Merit's own default and can be narrowed by the caller,
        or widened: pass `EVERY_STATE` for the whole roster rather than the
        working fleet. A caller matching filenames against joint numbers wants
        the whole roster, because a scan taken before a joint was scrapped is
        still that joint's scan.

        `now` is the moment the filters are measured against. Merit sends it on
        every one of these and it is what makes `overdue` mean anything; a
        caller wanting Merit's overdue must also set `inspection_before` to the
        same moment, which is how Merit asks itself.
        """
        payload = {
            "data": {
                "term": "",
                "count": count,
                "page": 1,
                "sortDir": "asc",
                "sortCol": "jointnumber",
                "filters": {
                    "status": [],
                    "state": (["3", "1", "2", "0"] if state is None
                              else [str(one) for one in state]),
                    "certBefore": _stamp(cert_before),
                    "inspectionBefore": _stamp(inspection_before),
                    "siteids": list(site_ids),
                    "assessmentDue": bool(assessment_due),
                    "overdue": bool(overdue),
                    "valid": bool(valid),
                    "expired": bool(expired),
                    "now": int((now or datetime.now()).timestamp()),
                }
            }
        }
        return self._kept(self._pages('searchRisers', payload, 'risers',
                                      len(site_ids), count))

    # ------------------------------------------------- bolts and inserts
    #
    # A separate family of records with its own three endpoints. The search
    # wraps its request in `data` like every other search -- sent bare it
    # answers 500 with {"error":"'data'"}, a KeyError -- and answers with
    # the list and the total at the top, which the reader looks for.

    def search_bolt_inspections(self, site_ids: List[str],
                                asset_type: Optional[int] = None,
                                count: int = 100) -> List[Dict]:
        """
        Every bolt and insert inspection on these sites, whole.

        Whole is checked, not assumed: this feeds a deletion, and a list
        that is quietly a page of the answer would delete a page and report
        the site clean. Any shortfall is on `shortfalls` afterwards and the
        caller is expected to look before acting.

        `asset_type` is Merit's own code, or None for both kinds. It is
        asked of Merit and checked again on what comes back, in
        `finder.of_kind`: Merit has been seen to ignore a filter on some
        deployments, and this list feeds a deletion.
        """
        payload = {
            "data": {
                "term": "",
                "count": count,
                "page": 1,
                "sortDir": "asc",
                "sortCol": "assettype",
                "filters": {
                    "state": [],
                    "status": [],
                    "type": [],
                    "submittedAfter": None,
                    "siteids": list(site_ids),
                    "assettype": asset_type,
                },
            }
        }
        return self._kept(self._pages('searchBoltsAndInsertsInspections',
                                      payload, 'inspections',
                                      len(site_ids), count))

    def count_bolt_inspections(self, site_ids: List[str]) -> Optional[int]:
        """
        How many bolt and insert inspections these sites hold, from one row.

        Merit states its total beside every page, so one row is enough to
        learn the count without carrying the rows. None where Merit did not
        say, which is not nought.
        """
        payload = {
            "data": {
                "term": "", "count": 1, "page": 1,
                "sortDir": "asc", "sortCol": "assettype",
                "filters": {"state": [], "status": [], "type": [],
                            "submittedAfter": None,
                            "siteids": list(site_ids), "assettype": None},
            }
        }
        _, total, _ = self._search('searchBoltsAndInsertsInspections',
                                   payload, 'inspections', len(site_ids))
        return total

    def search_bolt_assets(self, site_ids: List[str],
                           count: int = 500) -> List[Dict]:
        """
        Every bolt and insert on these sites, whole.

        Five hundred a page rather than the hundred Merit's own screen asks
        for. Twelve hundred assets is thirteen round trips at a hundred and
        three at five hundred, and the pages are read one after another.

        The searchRisers filter set, as Merit's own screen sends it: every
        lifecycle state, nothing else narrowed, and `now` for the filters
        that measure against a moment. Whole is checked, not assumed: this
        feeds a sheet of edits, and a sheet against a short list edits the
        wrong half of a site.
        """
        payload = {
            "data": {
                "term": "", "count": count, "page": 1,
                "sortDir": "", "sortCol": "",
                "filters": {
                    "assettype": None, "status": [],
                    "state": ["3", "1", "2", "0"],
                    "certBefore": None, "inspectionBefore": None,
                    "siteids": list(site_ids),
                    "overdue": False, "valid": False, "expired": False,
                    "now": int(datetime.now().timestamp()),
                },
            }
        }
        return self._kept(self._pages('searchBoltsAndInserts', payload,
                                      'boltsAndInserts', len(site_ids),
                                      count))

    def get_bolt_asset(self, asset_id: str) -> Optional[Dict]:
        """One bolt or insert, whole, as getBoltInsert gives it."""
        response = self._make_request(
            'GET', f"{self.base_url}/getBoltInsert",
            params={'boltinsertid': asset_id})
        if response is None or response.status_code != 200:
            return None
        try:
            body = response.json() or {}
        except ValueError:
            return None
        data = body.get('data') if isinstance(body.get('data'), dict) else body
        held = data.get('boltInsert')
        return held if isinstance(held, dict) else None

    def save_bolt_asset(self, record: Dict) -> Tuple[bool, str]:
        """
        Write a bolt or insert back, whole, in the save's own spelling.

        Bare, and this one really is. Wrapped in `data` like its neighbours
        it answered 500 with {"error":"\'action\'"}: the endpoint reads
        `action` off the top of the body, so the wrapper hid every field
        from it. The search and the delete want the wrapper and this does
        not, which is why each is settled by trying it rather than by
        reasoning from the others.

        One attempt, and Merit\'s words kept: a refusal is an answer.
        """
        response = self._make_request(
            'POST', f"{self.base_url}/saveBoltInsert",
            json=record, retries=1, keep_errors=True)
        return self._said_yes(response, 'save the asset')

    def get_bolt_inspection(self, inspection_id: str) -> Optional[Dict]:
        """One bolt or insert inspection, whole."""
        response = self._make_request(
            'GET', f"{self.base_url}/getBoltsAndInsertsInspection",
            params={'id': inspection_id})
        if response is None or response.status_code != 200:
            return None
        try:
            body = response.json() or {}
        except ValueError:
            return None
        data = body.get('data') if isinstance(body.get('data'), dict) else body
        held = data.get('inspection')
        return held if isinstance(held, dict) else None

    def delete_bolt_inspection(self, inspection_id: str) -> Tuple[bool, str]:
        """
        Delete one bolt or insert inspection. There is no undo.

        One attempt, and Merit's own words kept: a deletion that is refused
        is an answer, and asking three times for a record to be deleted is
        not something to do on a retry loop.

        Wrapped in `data`, like every other write. The capture showed the
        inner object; sent bare, Merit answered 500 with "'data'" on the
        first live run, one refusal per inspection.
        """
        response = self._make_request(
            'POST', f"{self.base_url}/deleteBoltsAndInsertsInspection",
            json={"data": {"inspection": {"id": inspection_id}}},
            retries=1, keep_errors=True)
        return self._said_yes(response, 'delete the inspection')

    def count_risers(self, site_ids: List[str], **filters) -> int:
        """
        How many risers match, without carrying them all back if it can be helped.

        One row is asked for first: where Merit reports a total, that is the
        answer and the rows are never fetched. Where it does not, the search is
        repeated for real and the rows counted, which costs a second request
        the first time and is still one question rather than one per joint.
        """
        self.search_risers(site_ids, count=1, **filters)
        # This thread's total: the search just made, whatever else is
        # reading on this client at the same time.
        if self.last_total is not None:
            return self.last_total
        return len(self.search_risers(site_ids, count=2000, **filters))

    # ------------------------------------------------- library documents
    #
    # A certificate and a data book are the same record to Merit, told apart by
    # their attachment type. Both were built and posted separately, in features
    # that each had their own copy of the endpoint, the envelope and the
    # headers -- so a fix to one was a fix to one.

    def upload_library_file(self, file_path) -> Optional[str]:
        """
        Put the file itself on Merit, and give back the name it stored it under.

        That name is what the document record then points at, so a document
        saved without one points at nothing.
        """
        path = Path(file_path)
        if not path.exists():
            logger.error(f"File not found: {path}")
            return None

        # Content-Type is left off deliberately. The session headers set
        # application/json, and requests has to set multipart itself so that it
        # carries the boundary; sending both uploads a file Merit cannot read.
        headers = {
            'Accept': '*/*',
            'User-Agent': self.auth.get_session_headers().get('User-Agent', ''),
            'X-Requested-With': 'XMLHttpRequest',
        }
        try:
            with open(path, 'rb') as handle:
                response = self._make_request(
                    'POST', f"{self.base_url}/libraryFiles",
                    headers=headers,
                    files={'file': (path.name, handle, 'application/pdf')})
        except OSError as exc:
            logger.error(f"Could not read {path.name}: {exc}")
            return None

        if not response or response.status_code != 201:
            logger.error("File upload failed: "
                         f"{response.status_code if response else 'no response'}")
            return None
        try:
            data = (response.json() or {}).get('data') or {}
        except ValueError:
            logger.error("Upload response is not JSON")
            return None
        name = data.get('GeneratedFilename') if isinstance(data, dict) else None
        if not name:
            logger.error("Merit accepted the file but named no stored copy")
            return None
        logger.info(f"File uploaded: {name}")
        return name

    def save_library_document(self, riser_id: str, site_id: str,
                              generated_filename: str, original_filename: str,
                              size_in_bytes: int, number: str,
                              attachment_type: str,
                              issued_by: str = '',
                              issue_date: Optional[datetime] = None,
                              expiry_date: Optional[datetime] = None,
                              is_current: bool = False,
                              revision: int = 1,
                              title: str = '') -> Tuple[bool, str]:
        """
        Record an already uploaded file against a riser and a site.

        Returns whether it went and, if it did not, what Merit said. The two
        callers reported failure differently -- one a bool, one a reason -- so
        both are given here and each keeps the half it uses.
        """
        document_id = str(uuid.uuid4())
        document = {
            "action": "create",
            "id": document_id,
            "certificateIssueDate": _stamp(issue_date or datetime.now()),
            "certificateExpirationDate": _stamp(expiry_date),
            "certificateIssuedBy": issued_by,
            "certificateNumber": number,
            "certificateTitle": title,
            "attachmentType": str(attachment_type),
            "generatedFilename": generated_filename,
            "originalFilename": original_filename,
            "isCurrentCertificate": bool(is_current),
            "revision": int(revision),
            "sizeInBytes": int(size_in_bytes),
            "riserLibraryDocuments": [{
                "riserid": riser_id,
                "librarydocumentid": document_id,
                # The same answer as the document's own. Set apart, Merit shows
                # the document as superseded while the joint still points at it
                # as the one in force.
                "iscurrentcertificate": bool(is_current),
            }],
            "siteLibraryDocuments": [{
                "siteid": site_id,
                "librarydocumentid": document_id,
            }],
            "accountLibraryDocuments": [],
            "boltsAndInsertsLibraryDocuments": [],
        }

        headers = dict(self.auth.get_session_headers())
        headers['Referer'] = f"{self.base_url}/riser-details.html?riserid={riser_id}"

        response = self._make_request(
            'POST', f"{self.base_url}/saveLibraryDocument", headers=headers,
            json={"data": {"librarydocument": document, "newLibraryDocument": {}}})

        if not response:
            return False, 'Merit did not answer'
        if response.status_code != 200:
            return False, f'Merit answered {response.status_code}'
        try:
            result = response.json() or {}
        except ValueError:
            return False, 'Merit answered with something that is not JSON'
        if result.get('success'):
            logger.info(f"Filed {number} against riser {riser_id}")
            return True, ''
        return False, str(result.get('message') or 'Merit refused it')

    def file_library_document(self, file_path, **fields) -> Tuple[bool, str]:
        """
        Upload a file and record it, which is the only order that works.

        Every caller did these two together and none of them wanted one
        without the other.
        """
        path = Path(file_path)
        generated = self.upload_library_file(path)
        if not generated:
            return False, 'The file would not upload'
        try:
            size = path.stat().st_size
        except OSError as exc:
            return False, f'Could not size {path.name}: {exc}'
        return self.save_library_document(
            generated_filename=generated, original_filename=path.name,
            size_in_bytes=size, **fields)

    def risers_on_site(self, site_id: str, *,
                       every_state: bool = False) -> List[Dict]:
        """
        Every riser on one site, read once and kept.

        Looking each serial up with its own search meant filing a run of fifty
        documents fetched the same roster fifty times, and the run took as long
        as the fetching rather than as long as the uploading.

        `every_state` widens it past Merit's own default, which leaves out
        scrapped and not-in-programme joints. The two rosters are kept apart,
        because a caller asking for the working fleet must not be handed the
        whole one because somebody else asked first. Telling a serial that is
        on no site from one that is scrapped needs both.
        """
        key = (site_id, bool(every_state))
        if key not in self._rosters:
            self._rosters[key] = self.search_risers(
                [site_id], state=self.EVERY_STATE if every_state else None)
        return self._rosters[key]

    def find_riser_by_serial(self, site_id: str, serial_number) -> Optional[Dict]:
        """
        The riser on this site carrying this serial, or None.

        Serials are compared with their punctuation taken out of both. Merit
        holds 11053607-001-76192 and a certificate number carries
        1105360700176192, so a literal comparison finds nothing and the
        document is reported as having no joint to go against.
        """
        for riser in self.risers_on_site(site_id):
            if same_serial(str(riser.get('serialNumber') or '').strip(),
                                  serial_number):
                return {
                    'id': riser['id'],
                    'serialNumber': str(riser.get('serialNumber') or '').strip(),
                    'jointNumber': str(riser.get('jointNumber') or '').strip(),
                    'status': (riser.get('status') or {}).get('id', 'N/A'),
                    'rig_name': (riser.get('rig') or {}).get('name', 'N/A'),
                }
        logger.warning(f"No riser with serial {serial_number} on site {site_id}")
        return None

    def why_no_riser(self, site_id: str, serial_number) -> str:
        """
        Why `find_riser_by_serial` found nothing, in words a person can act on.

        There are two quite different answers and they were the same sentence.
        Merit's default roster leaves out scrapped and not-in-programme
        joints, so a certificate cannot be filed against one -- correctly,
        and that is the point -- but the run said "no riser with that serial
        on that site", which reads as having chosen the wrong site. Somebody
        then checks the site, finds it right, and has nowhere else to look.

        Asked only when a serial has already failed to match, so the second
        roster is fetched once per site per run and only when something is
        wrong with it.
        """
        for riser in self.risers_on_site(site_id, every_state=True):
            if same_serial(str(riser.get('serialNumber') or '').strip(),
                           serial_number):
                joint = str(riser.get('jointNumber') or '').strip()
                return (f'Joint {joint} is on this rig but is scrapped or out '
                        f'of the programme in Merit, so nothing can be filed '
                        f'against it.' if joint else
                        f'Serial {serial_number} is on this rig but is '
                        f'scrapped or out of the programme in Merit, so '
                        f'nothing can be filed against it.')
        return (f'No riser {serial_number} on that site. Check the site is '
                f'the one this joint belongs to.')

    # ----------------------------------------------- assessments and documents

    # ------------------------------------------------------- operations
    #
    # A well, in Merit's words an operation, and the day-by-day record of
    # the conditions the riser was worked in. Nothing in this app has read
    # either before, although it has been reading their consequences for a
    # long time: an assessment's asset summary is these daily rows
    # aggregated -- days wet, average mud weight, worst wave height, the
    # fatigue life computed from them -- so the figure an engineer signs
    # could be read here and never checked.

    def search_operations(self, site_ids: List[str], count: int = 500,
                          **filters) -> List[Dict]:
        """
        Operations on the given rigs, the most recently latched first.

        Sorted by latchdate, which is Merit's own ordering for this search
        and the one that puts the well somebody is asking about at the top.

        Each row carries the well, its rig, the operator, the water depth,
        the latch and unlatch dates and a status. What it does NOT carry is
        the rig geometry -- BOP height, slip joint, the RKB distances --
        which lives on the detail and is a call each.

        `filters` go straight into Merit's own filter block, which for this
        search holds confirmedWells and latchedWells.
        """
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "latchdate",
                            "siteids": list(site_ids),
                            "filters": {"confirmedWells": [],
                                        "latchedWells": [], **filters}}}
        return self._kept(self._pages('searchOperations', payload,
                                      'operations', len(site_ids), count))

    def get_operation(self, operation_id: str) -> Optional[Dict]:
        """
        One operation whole, including the rig geometry the search omits.

        Returns Merit's `operation` object, or None. The caller reads it
        with domain.operations.OperationDetail.
        """
        if not operation_id:
            return None
        try:
            url = (f"{self.base_url}/getOperation?id={operation_id}"
                   f"&_={int(time.time() * 1000)}")
            response = self._make_request('GET', url)
            if response and response.status_code == 200:
                body = response.json()
                if body.get('success') and body.get('data'):
                    return body['data']
            logger.error(f"Failed to get operation {operation_id}")
            return None
        except Exception as exc:
            logger.error(f"Error getting operation {operation_id}: {exc}")
            return None

    def get_daily_reports(self, operation_id: str,
                          days: int = 365) -> List[Dict]:
        """
        Every daily report on one operation, as rows.

        One call per operation rather than per day, so a rig's year is a
        dozen calls and several hundred rows -- which puts this between the
        searches, free per rig, and the inspection detail, a call per
        record. A report over daily readings is therefore affordable in a
        way that one over sub-component conditions is not.

        `days` is Merit's own lookback window. A year covers any realistic
        well; a longer one costs nothing extra but returns more.
        """
        if not operation_id:
            return []
        try:
            url = (f"{self.base_url}/getDailyReports"
                   f"?operationid={operation_id}&days={int(days)}"
                   f"&_={int(time.time() * 1000)}")
            response = self._make_request('GET', url)
            if response and response.status_code == 200:
                body = response.json()
                rows = (body.get('data') or {}).get('dailyReports')
                if isinstance(rows, list):
                    return [row for row in rows if isinstance(row, dict)]
            logger.error(f"Failed to get daily reports for {operation_id}")
            return []
        except Exception as exc:
            logger.error(f"Error getting daily reports for "
                         f"{operation_id}: {exc}")
            return []

    def search_assessments(self, site_ids: List[str], count: int = 2000,
                           **filters) -> List[Dict]:
        """
        Assessments on the given sites, newest handling first.

        Each row carries the riser it is about -- joint number, serial, account,
        site, its condition and its state -- plus who assessed it, who approved
        it, the workflow status and the inspection it came from. That is enough
        for the assessment half of the dashboard without a second call per row.

        What it does NOT carry is the next inspection dates. Those live on the
        assessment detail, so anything about when an inspection is next due has
        to come from somewhere else; see docs and the analytics questions module.
        """
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "assesseddate",
                            "filters": {"status": [], "siteids": list(site_ids),
                                        **filters}}}
        return self._kept(self._pages('searchAssessments', payload, 'assessments',
                                      len(site_ids), count))

    def inspection_rows(self, site_ids: List[str], count: int = 2000,
                        **filters) -> List[Dict]:
        """
        Inspections on the given sites, as rows.

        Each carries the riser it is about, the workflow status, the type
        (Major, Annual, Ad Hoc), who created it and who confirmed it -- the two
        people in the inspection workflow. There is no inspection date on the
        row, only dateCreated, so anything about how long something has sat can
        only be measured from when the record was made.

        `search_inspections` above returns Merit's whole envelope and is what
        the disposition report uses; this returns the rows and is what counts
        them. Both are kept because changing the first would change a report
        that works.
        """
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "datecreated",
                            "filters": {"status": [], "type": [],
                                        "submittedAfter": None,
                                        "siteids": list(site_ids), **filters}}}
        return self._kept(self._pages('searchInspections', payload, 'inspections',
                                      len(site_ids), count))

    def search_library(self, site_ids: List[str], document_types=None,
                       count: int = 2000, **filters) -> List[Dict]:
        """
        Documents on the given sites: certificates, data books, dispositions.

        One endpoint for all of them, told apart by documentType -- see
        domain.catalog.document_type_name. `document_types` narrows it to the
        codes wanted, which is how Merit's own dashboard separates "Databooks"
        from "Dispositions" from "Valid Certificates".
        """
        chosen = ([int(one) for one in document_types]
                  if document_types is not None else [])
        payload = {"data": {"term": "", "count": count, "page": 1,
                            "sortDir": "desc", "sortCol": "createddate",
                            "filters": {"documentTypes": chosen,
                                        "siteids": list(site_ids),
                                        **filters}}}
        return self._kept(self._pages('searchLibrary', payload, 'libraryDocuments',
                                      len(site_ids), count))

    def _session(self) -> requests.Session:
        """
        The HTTP session for this request.

        Off the main thread, this client's one session, shared by every
        thread its reads run on: the connections underneath are the
        process's shared pool, which urllib3 hands out under its own lock,
        and the jar never changes (see `_client_session`), so nothing in it
        is written while another thread reads. Per thread, as it was, every
        new pool thread opened its own connection to Merit and threw it
        away with the thread.

        Per client rather than per process because the jar is the one part
        of a session that belongs to somebody. It keeps nothing today; kept
        per client, a change that let it keep something would still not
        hand one user's cookies to another.
        """
        # The main thread keeps the auth's own session, so a read that never
        # leaves it behaves exactly as it did.
        if threading.current_thread() is threading.main_thread():
            return self.auth.session
        held = self.__dict__.get('_http')
        if held is None:
            with _SESSION_MADE:
                held = self.__dict__.get('_http')
                if held is None:
                    held = self._http = _client_session()
        return held

    def spread(self, jobs, workers: int = AT_ONCE) -> List:
        """This client's requests, run at once. See `all_at_once`."""
        return all_at_once(jobs, workers)

    @contextmanager
    def asking(self, what: str):
        """
        Name what the next requests are for, so the report can say.

        Restores rather than clears: an ask inside an ask should not leave
        the outer one anonymous.
        """
        here = self._here()
        before = getattr(here, 'asking', None)
        here.asking = what
        try:
            yield
        finally:
            here.asking = before

    def _kept(self, reading: Reading) -> List[Dict]:
        """
        The rows, with any shortfall remembered rather than dropped.

        Returning a bare list is what let a page of a fleet be counted as the
        fleet. The list still comes back, because every caller wants rows --
        but the fact that it might be short now outlives the call.
        """
        self._here().reading = reading
        self._latest_reading = reading
        if not reading.complete and reading.trouble:
            logger.warning(reading.trouble)
            held = self.underserved if reading.served_all else self.shortfalls
            # Checked and appended under one lock: two sites short in the
            # same way, at the same moment, are one line on the page.
            with _HELD:
                if reading.trouble not in held:
                    held.append(reading.trouble)
        return reading.rows

    def status_dashboard(self, site_ids: List[str]) -> Dict:
        """
        Merit's own status dashboard: every headline figure in one request.

        This is where Merit's screens get their numbers, and it answers for
        every chosen site at once. Six filtered searches were being made to
        arrive at the same six figures, and on a real fleet they cost 4.8
        seconds of a 5.7 second read -- one of them 3.98 seconds on its own,
        for fifty-nine rows.

        What it does not carry is the rows behind each figure, so a figure
        somebody clicks still has to be searched for. That is one request
        when it is wanted, rather than six every time it is not.

        Returns the raw answer. Reading it is `merit.from_dashboard`, which
        is where the field names live.
        """
        sites = [str(one) for one in site_ids if one]
        if not sites:
            return {}

        # Merit charges about 184ms a rig for this and does the whole lot in
        # one blocking call: three rigs took 665ms, fifty-two took 9.56s. It
        # answers any set of sites with one aggregated entry, so the set can
        # be cut up and the pieces asked for at once, then added back
        # together -- which is what `merit.from_dashboard` already does with
        # however many entries it is given.
        lots = [sites[at:at + PER_DASHBOARD]
                for at in range(0, len(sites), PER_DASHBOARD)]
        answers = self.spread([lambda part=part: self._dashboard(part)
                               for part in lots])

        found = []
        for one in answers:
            if one is None:
                # One piece missing makes every figure too low, and a figure
                # that is too low reads as good news. Better to have none.
                logger.error('searchStatusDashboard did not answer for every '
                             'rig; its figures are not usable.')
                return {}
            found.extend(one)
        return {'sites': found}

    def _dashboard(self, site_ids: List[str]) -> Optional[List[Dict]]:
        """One dashboard request. None if it could not be had."""
        payload = {"data": {"filters": {"status": [],
                                        "siteids": list(site_ids)}}}
        with self.asking('searchStatusDashboard'):
            response = self._make_request(
                'POST', f"{self.base_url}/searchStatusDashboard", json=payload)
        if not response or response.status_code != 200:
            logger.error("searchStatusDashboard failed: "
                         f"{response.status_code if response else 'no response'}")
            return None
        try:
            body = response.json() or {}
        except ValueError as exc:
            logger.error(f"searchStatusDashboard sent no JSON: {exc}")
            return None
        if not body.get('success', True):
            logger.error('searchStatusDashboard reported failure')
            return None
        found = (body.get('data') or {}).get('sitesWithStatusInfo') or []
        self.timing.note_rows(len(found))
        return found

    def _pages(self, endpoint: str, payload: Dict, holds: str,
               sites: int, count: int) -> Reading:
        """
        Every page of a search, not just the first.

        Merit pages. Its own dashboard asks for a hundred rows at a time and
        walks through them; this asked for one large page and took whatever
        came back, so anything past that page was missing and nothing said
        so. A rig with more records than the count was silently short, and
        short reads make the page quieter rather than louder -- every figure
        derived from them comes out too low and looks like good news.

        The loop stops on Merit's own total, so "complete" is checked rather
        than assumed. Where Merit sends no total there is nothing to check
        against and the reading says so rather than claiming to be whole.
        """
        rows, total, seen, twice, stopped, failure = self._walk(
            endpoint, payload, holds, sites, count)

        if total is not None and len(rows) >= total:
            return Reading(rows, total, True)
        if total is None:
            # Nothing to page towards. One page is all that can be had, and
            # it is not called complete. A search that was refused looks the
            # same from here -- no rows, no total -- and is a different
            # thing to tell somebody, so its reason is carried instead.
            return Reading(rows, None, False,
                           failure or
                           f'{endpoint} sent no total, so this cannot be '
                           f'checked for completeness')

        # Short of the total. Ask for the whole set in one page before
        # believing it.
        #
        # Paging can come up short two ways. Rows arriving twice means the
        # boundary moved under us -- an unstable sort, which searchInspections
        # has because it orders by dateCreated and records made in one batch
        # share it. Running out of rows early means Merit stopped handing
        # them over, and searchLibrary does that: 105 of a stated 147, with
        # no duplicates and no cap reached.
        #
        # A single page has no boundary to move and nothing to run out
        # between, so it separates the two. If it returns the total, paging
        # was the fault and this is the answer. If it returns the same short
        # count, the rows are not there to be had and the total is counting
        # something the search then leaves out -- which is a different thing
        # to tell somebody, and not one to raise an alarm about on every read.
        if total <= ONE_PAGE and len(rows) < total:
            logger.warning(
                f'{endpoint} gave {len(rows)} of {total}; asking for all '
                f'{total} in one page to see which of the two it is.')
            whole, _, _ = self._search(endpoint,
                                       _with_page(payload, 1, total),
                                       holds, sites)
            if len(whole) >= total:
                return Reading(list(whole), total, True)
            if len(whole) > len(rows):
                rows = list(whole)
            elif len(whole) == len(rows) and not twice:
                # Asked page by page and again as one page; the same rows
                # came back. There is no further way to ask.
                return Reading(
                    rows, total, False,
                    f'{endpoint} counts {total} and serves {len(rows)} · '
                    f'asked page by page and all at once, the same rows come '
                    f'back, so this is every one it will give',
                    served_all=True)

        # Both facts where both are true. A server ignoring `page` repeats
        # rows and has nothing past page one, and saying only one of those
        # sends the next person looking in the wrong place.
        said = [f'{endpoint} gave {len(rows)} of {total} rows']
        if stopped:
            said.append(stopped)
        if twice:
            said.append(f'{twice} rows arrived twice, so that many never '
                        f'arrived at all')
        return Reading(rows, total, False, ' · '.join(said))

    def _walk(self, endpoint: str, payload: Dict, holds: str, sites: int,
              count: int):
        """
        Page through one search, keeping each row once.

        Returns what was gathered and why it stopped, so the caller can say
        which of several different things went wrong rather than reporting
        every one of them as "stopped at the page cap" -- and why the last
        page failed outright, if it did.

        Each page's total and failure come back from `_search` itself and
        stay in this call. Read off the client, they were whatever search
        on any thread had answered last.
        """
        rows: List[Dict] = []
        total: Optional[int] = None
        failure = ''
        seen: set = set()
        twice = 0
        page = 1

        while page <= PAGE_CAP:
            found, said, failure = self._search(
                endpoint, _with_page(payload, page, count), holds, sites)
            # The largest total any page reported, not the last. A total
            # that shrinks part-way -- somebody else deleting, or this tool
            # on a second pass -- would otherwise let a short read clear the
            # smaller late figure and be stamped complete, which is the one
            # flag a deletion is gated on.
            if said is not None:
                total = said if total is None else max(total, said)

            fresh = []
            for row in found:
                mark = str(row.get('id') or '') if isinstance(row, dict) else ''
                if mark and mark in seen:
                    twice += 1
                    continue
                if mark:
                    seen.add(mark)
                fresh.append(row)
            rows.extend(fresh)

            if not found:
                return (rows, total, seen, twice,
                        'Merit ran out of rows first', failure)
            if total is None or len(rows) >= total:
                return rows, total, seen, twice, '', failure
            if not fresh:
                # Every row on this page had been seen. Asking again gets the
                # same page, however many times it is asked.
                return (rows, total, seen, twice,
                        'a page repeated in full, so there is no way past it',
                        failure)
            page += 1

        return (rows, total, seen, twice,
                f'it reached the {PAGE_CAP} page limit', failure)

    def _search(self, endpoint: str, payload: Dict, holds: str,
                sites: int) -> Tuple[List[Dict], Optional[int], str]:
        """
        One search, unwrapped: its rows, the total beside them, and why it
        failed outright if it did.

        Every search endpoint answers the same shape: a list under its own name
        beside a total. Written once so a new one is a name and a key rather
        than another copy of the error handling.

        The total and the failure are given back rather than left on the
        client. A search that is refused and one that finds nothing both come
        back as no rows, and only the failure tells them apart; left on a
        client shared between threads, either could be another search's.
        The total is also noted for this thread, for `last_total`.
        """
        here = self._here()
        here.total = self._latest_total = None
        try:
            response = self._make_request(
                'POST', f"{self.base_url}/{endpoint}", json=payload)
            if response is None or response.status_code != 200:
                # `is None`, not falsiness: a 500 is falsy, and the trap
                # this file already documents said "did not answer" for a
                # refusal Merit had answered.
                # None here is the end of the retries, not silence: the
                # request loop has already logged what Merit said each time.
                why = ('Merit refused it on every attempt; its reason is in '
                       'the log' if response is None
                       else f'Merit answered {response.status_code}')
                logger.error(f"{endpoint} failed: {why}")
                return [], None, f'{endpoint} failed: {why}.'

            body = response.json() or {}
            # Merit does not answer these the same way twice. searchAssessments
            # and searchLibrary put the list at the top; searchInspections
            # wraps it in "data" beside a "success" flag. Both are looked for
            # rather than one being assumed, because assuming gives an empty
            # list and an empty list looks like a rig with nothing on it.
            if holds not in body and isinstance(body.get('data'), dict):
                body = body['data']
            found = body.get(holds) or []
            # Merit does not name its total the same way on every endpoint,
            # and the searchRisers one is not in any captured fixture, so
            # each spelling is looked for rather than one being assumed. A
            # total that is not found is None, never len(found): those are
            # different facts, and confusing them reports a page as a fleet.
            total = next(
                (body[key] for key in ('total', 'totalCount', 'recordsTotal')
                 if isinstance(body.get(key), int)), None)
            here.total = self._latest_total = total
            self.timing.note_rows(len(found))
            logger.info(f"{endpoint}: {len(found)} of "
                        f"{total if total is not None else len(found)}"
                        f" on {sites} site(s)")
            return found, total, ''
        except Exception as exc:
            logger.error(f"Error in {endpoint}: {exc}")
            return [], None, f'{endpoint} failed: {exc}'

    def get_sites(self) -> List[Dict]:
        """
        Fetch all accounts and sites from the API
        
        Returns:
            List of site dictionaries with id and name
        """
        try:
            timestamp = int(time.time() * 1000)
            url = f"{self.base_url}/getAccountsWithSites?_={timestamp}"
            
            # ⭐ FIX: Use _make_request like other methods
            response = self._make_request('GET', url)
            
            if not response or response.status_code != 200:
                logger.error(f"Failed to fetch sites: {response.status_code if response else 'No response'}")
                return []
            
            data = response.json()
            accounts = data.get('data', {}).get('accounts', [])
            
            # Flatten sites from all accounts
            sites = []
            for account in accounts:
                account_name = account.get('name', 'Unknown')
                for site in account.get('sites', []):
                    sites.append({
                        'id': site.get('id'),
                        'name': site.get('name'),
                        'account': account_name,
                        'account_id': account.get('id')
                    })
            
            logger.info(f"Fetched {len(sites)} sites from {len(accounts)} accounts")
            return sites
            
        except Exception as e:
            logger.error(f"Error fetching sites: {e}")
            return []