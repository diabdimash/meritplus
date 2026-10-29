"""
Where a read actually spends its time.

Written because the read was made faster twice on reasoning alone -- batching
requests, then paging them -- and neither change was measured. Fewer requests
is obviously better only if requests are what the time goes on, and nothing
here knew that. A page that parses two hundred thousand rows can spend longer
arranging them than fetching them, and no amount of batching touches that.

Two things are timed, kept apart, because the fix for each is different:

    waiting   the request is out, Merit is thinking. Fewer or smaller
              requests help; faster code does not.
    working   the rows are in hand and this process is busy. Faster code
              helps; fewer requests do not.

Nothing here decides anything or changes what is fetched. It records, and it
is written so that recording cannot itself be the fault: a monotonic clock, a
bounded list, and no exception it raises can reach the read it is measuring.
"""
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import perf_counter
from typing import Dict, List, Optional

#: The span currently being timed on this task.
#:
#: A context variable rather than a list on the ledger. Nesting was worked
#: out first from how many spans were open and then from whose clock window
#: sat inside whose, and both broke once three reads ran at once: the first
#: gave the second and third depths of 2 and 3, the second read two phases
#: that merely overlapped as one inside the other. A context variable is
#: copied per task and carried into `to_thread`, so a span opened inside
#: another finds it and one opened beside it does not.
_CURRENT: ContextVar = ContextVar('timing_span', default=None)

#: Calls kept. A fleet read is a few dozen; a runaway loop is not going to be
#: diagnosed any better with ten thousand rows of evidence than with this.
KEEP = 2000

#: Spans kept. A read opens a dozen; what grows is the client analytics keeps
#: for the life of the page, which opens one per joint somebody looks at and
#: kept every one of them -- the calls were capped and the spans were not.
#: The oldest go first, because what is being looked at now is the question;
#: the span around the whole read is never dropped, the report is built on it.
KEEP_SPANS = 500


@dataclass
class Call:
    """One request, and what it cost."""
    what: str
    page: int = 1
    rows: int = 0
    #: Bytes of response body, where the response says.
    size: int = 0
    ms: float = 0.0
    ok: bool = True
    #: When it started, on the same clock the spans use.
    at: float = 0.0
    #: The span this call was made inside. Held rather than worked out from
    #: the clock: three phases running at once overlap, so every one of them
    #: contained every call by time and each reported all three's requests.
    span: object = None

    @property
    def kb(self) -> float:
        return self.size / 1024.0


@dataclass
class Span:
    """One named stretch of the read: what it waited on and what it did."""
    name: str
    ms: float = 0.0
    #: Of that, the part spent waiting on Merit.
    waiting: float = 0.0
    calls: int = 0
    rows: int = 0
    size: int = 0
    #: Whether this is the span around the whole read. Said by the caller
    #: rather than guessed from the shape: one top-level span could as
    #: easily be the read or the only phase of it, and guessing wrong empties
    #: the breakdown.
    root: bool = False
    #: When it began and ended, for placing calls inside it.
    started: float = 0.0
    ended: float = 0.0
    #: The span this one was opened inside, if any.
    parent: object = None
    #: How many spans this one was opened inside. Recorded when it opens
    #: rather than worked out afterwards from the numbers: the first version
    #: guessed nesting from duration, so of two phases side by side the
    #: quicker one was read as part of the slower and vanished from the
    #: breakdown. Which one vanished depended on the day.
    depth: int = 0

    @property
    def working(self) -> float:
        """Time this process was busy rather than waiting. Never negative."""
        return max(0.0, self.ms - self.waiting)

    @property
    def overlapped(self) -> bool:
        """Requests ran at the same time, so the waits add to more than the
        stretch they happened in. Not a fault -- the point of a pool."""
        return self.waiting > self.ms + 1

    @property
    def share_waiting(self) -> float:
        """Never above one: overlapping waits would otherwise read as 240%."""
        if self.ms <= 0:
            return 0.0
        return min(1.0, self.waiting / self.ms)


class Ledger:
    """
    Every call and every span of one read.

    One per read rather than one global, so two reads cannot add up into a
    number that describes neither.
    """

    def __init__(self) -> None:
        self.calls: List[Call] = []
        self.spans: List[Span] = []
        self._open: List[Span] = []
        self.dropped = 0
        #: Spans let go past `KEEP_SPANS`, oldest first.
        self.dropped_spans = 0
        #: This thread's most recent call, so rows land on the right one.
        self._local = threading.local()
        #: Calls are recorded from the pool as well as the main thread, and
        #: `one.waiting += call.ms` is a read and a write.
        self._lock = threading.Lock()

    # -- recording ---------------------------------------------------------

    @contextmanager
    def span(self, name: str, root: bool = False):
        """
        A named stretch of the read.

        Nested spans are allowed and a call inside one counts towards every
        span it is inside, so "the whole read" and "the records part of it"
        can both be true at once.
        """
        parent = _CURRENT.get()
        one = Span(name, root=root, parent=parent,
                   depth=0 if parent is None else parent.depth + 1)
        one.started = perf_counter()
        token = _CURRENT.set(one)
        try:
            yield one
        finally:
            _CURRENT.reset(token)
            one.ended = perf_counter()
            one.ms = (one.ended - one.started) * 1000.0
            with self._lock:
                self.spans.append(one)
                if len(self.spans) > KEEP_SPANS:
                    self._let_go_of_a_span()

    def _let_go_of_a_span(self) -> None:
        """The oldest span that is not the whole read. Called under the lock."""
        for at, held in enumerate(self.spans):
            if not held.root:
                del self.spans[at]
                self.dropped_spans += 1
                return

    def record(self, call: Call) -> None:
        """One finished request, against every span it happened inside."""
        with self._lock:
            self._record(call)

    def _record(self, call: Call) -> None:
        # Only kept. What each span is owed is worked out from when the calls
        # happened, not from which spans were open when they finished --
        # three reads now run at once, and crediting every open span would
        # have given each of them all three's requests.
        if len(self.calls) < KEEP:
            self.calls.append(call)
        else:
            self.dropped += 1

    def note_rows(self, many: int) -> None:
        """
        How many rows the last call brought back.

        Said separately because it is not known when the call finishes: the
        body still has to be unwrapped, and which key holds the list differs
        by endpoint. Recording it only against the call left every phase in
        the breakdown reporting nought rows -- the table looked like it was
        measuring nothing, and the one number that says whether a phase is
        slow because of volume was missing.
        """
        call = getattr(self._local, 'last', None)
        if call is not None:
            call.rows = many

    @contextmanager
    def measure(self, what: str, page: int = 1):
        """
        One request, timed whether or not it works.

        The call is handed back so the caller can fill in what it learned --
        how many rows came back, how big the body was -- once it knows.
        """
        started = perf_counter()
        call = Call(what, page, at=started, span=_CURRENT.get())
        # This thread's most recent call, for `note_rows`. Taking the last
        # one appended would hand a thread's rows to whichever other thread
        # happened to finish a request first.
        self._local.last = call
        try:
            yield call
        except Exception:
            call.ok = False
            raise
        finally:
            call.ms = (perf_counter() - started) * 1000.0
            self.record(call)

    # -- reading it back ---------------------------------------------------

    @property
    def waiting(self) -> float:
        return sum(one.ms for one in self.calls)

    @property
    def rows(self) -> int:
        return sum(one.rows for one in self.calls)

    @property
    def size(self) -> int:
        return sum(one.size for one in self.calls)

    def by_endpoint(self) -> Dict[str, Span]:
        """Every call grouped by what was asked, slowest first."""
        found: Dict[str, Span] = {}
        for call in self.calls:
            one = found.setdefault(call.what, Span(call.what))
            one.ms += call.ms
            one.waiting += call.ms
            one.calls += 1
            one.rows += call.rows
            one.size += call.size
        return dict(sorted(found.items(), key=lambda pair: -pair[1].ms))

    def filled(self, span: Span) -> Span:
        """
        A span with the calls that happened inside it counted against it.

        Worked out from the clock rather than from what was open, which is
        the only reading that survives three reads running at once. A span
        built by hand -- in a test, or by a caller that knows its own numbers
        -- has no window and is returned as it is.
        """
        if not span.ended:
            return span
        found = Span(span.name, ms=span.ms, root=span.root, depth=span.depth,
                     started=span.started, ended=span.ended,
                     parent=span.parent)
        for call in self.calls:
            if _within(call.span, span):
                found.waiting += call.ms
                found.calls += 1
                found.rows += call.rows
                found.size += call.size
        return found

    def _root(self) -> Optional[Span]:
        """The span the caller said was the whole read, if it opened one."""
        return next((one for one in self.spans if one.root), None)

    def phases(self) -> List[Span]:
        """
        The named stretches of the read, one level in from the whole.

        Adding a part to the whole it is part of double counts, which is the
        one thing a breakdown must never do -- so only one level is taken.
        """
        root = self._root()
        return [self.filled(one) for one in self.spans
                if not one.root and (one.parent is root
                                     or (root is None and one.parent is None
                                         and one.ended)
                                     or (not one.ended
                                         and one.depth == (0 if root is None
                                                           else 1)))]

    def whole(self) -> Optional[Span]:
        """
        The read.

        The span around everything where the caller opened one. Only where
        there is no such span are the top-level stretches added up -- and
        adding them is wrong the moment any two of them run at once, which
        they now do: four fetches at a time, finishing in the time the
        slowest takes rather than in the sum of all four.
        """
        root = self._root()
        if root is not None:
            return self.filled(root)
        phases = self.phases()
        if not phases:
            return None
        whole = Span('The read')
        for one in phases:
            whole.ms += one.ms
            whole.waiting += one.waiting
            whole.calls += one.calls
            whole.rows += one.rows
            whole.size += one.size
        return whole

    def slowest(self, many: int = 5) -> List[Call]:
        return sorted(self.calls, key=lambda one: -one.ms)[:many]

    def report(self) -> str:
        """The whole thing as text, for a log, a file or a screen."""
        if not self.calls and not self.spans:
            return 'Nothing was measured.'

        lines: List[str] = []
        whole = self.whole()
        if whole is not None:
            lines.append(
                f'{whole.name}: {_secs(whole.ms)} '
                f'({_secs(whole.waiting)} waiting on Merit, '
                f'{_secs(whole.working)} working here)')
            if whole.overlapped:
                # Otherwise the table reads as broken: 14.76s of waiting
                # inside a 2.57s read is requests overlapping, which is the
                # point of asking several at once.
                lines.append(
                    f'  waiting adds to more than the read because requests '
                    f'overlapped · {_secs(whole.waiting - whole.ms)} of it '
                    f'happened alongside other requests')
            lines.append('')

        phases = self.phases()
        if phases:
            wide = max([len(one.name) for one in phases] + [5]) + 2
            alongside = sum(one.ms for one in phases) - whole.ms > 1                 if whole is not None else False
            if alongside:
                lines.append('  phases ran alongside each other, so these add '
                             'to more than the read above')
            lines.append(f'{"phase":<{wide}}{"total":>9}{"waiting":>10}'
                         f'{"working":>10}{"calls":>7}{"rows":>9}')
            for one in sorted(phases, key=lambda s: -s.ms):
                lines.append(
                    f'{one.name:<{wide}}{_secs(one.ms):>9}'
                    f'{_secs(one.waiting):>10}{_secs(one.working):>10}'
                    f'{one.calls:>7}{one.rows:>9,}')
            lines.append('')

        endpoints = self.by_endpoint()
        if endpoints:
            # Wide enough for the longest name there is. Cut to 25 it
            # read "searchRisers (assessments" and "searchRisers (inspections"
            # -- the two calls the whole exercise was trying to tell apart,
            # truncated to the same string.
            wide = max([len(name) for name in endpoints] + [8]) + 2
            lines.append(f'{"endpoint":<{wide}}{"waiting":>9}{"calls":>7}'
                         f'{"rows":>9}{"KB":>9}{"ms/call":>9}')
            for name, one in endpoints.items():
                lines.append(
                    f'{name:<{wide}}{_secs(one.ms):>9}{one.calls:>7}'
                    f'{one.rows:>9,}{one.size / 1024:>9,.0f}'
                    f'{one.ms / max(1, one.calls):>9,.0f}')
            lines.append('')

        slow = self.slowest()
        if slow:
            lines.append('slowest calls')
            for call in slow:
                lines.append(
                    f'  {call.what} page {call.page}: {_secs(call.ms)}'
                    f' · {call.rows:,} rows · {call.kb:,.0f} KB'
                    + ('' if call.ok else ' · FAILED'))

        if self.dropped:
            lines.append(f'({self.dropped} further calls not kept)')
        if self.dropped_spans:
            lines.append(f'({self.dropped_spans} older stretches not kept)')
        return '\n'.join(lines)

    def verdict(self) -> str:
        """
        One line on where the time went, because a table is not an answer.

        Deliberately blunt. The point of measuring was to stop guessing which
        half to work on, so this says which half.
        """
        whole = self.whole()
        if whole is None or whole.ms <= 0:
            return ''
        share = whole.share_waiting
        if whole.overlapped:
            worst = next(iter(self.by_endpoint().values()), None)
            return (f'This read was almost entirely waiting on Merit, with '
                    f'requests overlapping: {_secs(whole.waiting)} of waiting '
                    f'inside {_secs(whole.ms)}.'
                    + (f' Most of it is {worst.name}.' if worst else '')
                    + ' Asking for less is what would help now, not asking '
                      'for it faster.')
        endpoints = self.by_endpoint()
        worst = next(iter(endpoints.values()), None)
        where = (f' Most of the waiting is {worst.name} '
                 f'({worst.calls} call{"" if worst.calls == 1 else "s"}, '
                 f'{_secs(worst.ms)}).' if worst else '')
        if share >= 0.75:
            return (f'{share:.0%} of this read was waiting on Merit.'
                    f'{where} Fewer or smaller requests are what would help.')
        if share <= 0.35:
            return (f'Only {share:.0%} of this read was waiting on Merit; '
                    f'the rest was work done here. Fewer requests would '
                    f'not have helped much.')
        return (f'{share:.0%} waiting on Merit, {1 - share:.0%} working '
                f'here.{where} Neither half is the whole answer.')


def _within(made_in, span: Span) -> bool:
    """Whether a call made in one span happened inside another."""
    seen = 0
    while made_in is not None and seen < 32:
        if made_in is span:
            return True
        made_in = getattr(made_in, 'parent', None)
        seen += 1
    return False


def _secs(ms: float) -> str:
    if ms >= 1000:
        return f'{ms / 1000:,.2f}s'
    return f'{ms:,.0f}ms'
