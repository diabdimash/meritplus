"""
One client, several searches at once.

Analytics runs three reads at once on one client, and one of them fans
fifty-two per-site library searches out again. The search total and the
reason a search failed were held on the client, so each search read
whichever total had arrived last: a 1,200-row site stopped after its first
500 rows, beside a five-row site's total of 5, and was stamped complete --
the one flag a deletion is gated on. In the audit 73 of 200 such reads lost
rows.

The interleaving is forced here rather than hoped for: the big site's first
page is held, just after its total arrives, until a small site's whole search
has finished on another thread.
"""
import email.message
import threading
from types import SimpleNamespace

import pytest
import requests
from requests.cookies import extract_cookies_to_jar

from core import api_client
from core.api_client import MeritAPIClient, all_at_once

BIG, SMALL, PAGE = 1200, 5, 500
WAIT = 10


class Answer:
    status_code = 200

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


def shared_client():
    """A client over a fake Merit: site 'big' has 1,200 risers, others 5."""
    api = MeritAPIClient(SimpleNamespace())

    def request(method, url, json=None, **kw):
        data = json['data']
        site = data['filters']['siteids'][0]
        total = BIG if site == 'big' else SMALL
        start = (data['page'] - 1) * data['count']
        rows = [{'id': f'{site}-{n}'}
                for n in range(start, min(total, start + data['count']))]
        return Answer({'risers': rows, 'total': total})

    api._make_request = request
    return api


def held_between(api):
    """
    Hold the big site's first page just after its total is known, until a
    small site's search has finished.

    `note_rows` is called by `_search` once the total is read and before the
    rows go back to the walk, which is exactly the window the shared total
    was overwritten in.
    """
    big_has_total = threading.Event()
    small_done = threading.Event()
    real = api.timing.note_rows
    first = {'held': False}

    def note_rows(many):
        real(many)
        if threading.current_thread().name == 'big' and not first['held']:
            first['held'] = True
            big_has_total.set()
            assert small_done.wait(WAIT), 'the small search never finished'

    api.timing.note_rows = note_rows
    return big_has_total, small_done


def test_a_search_alongside_another_keeps_its_own_total():
    api = shared_client()
    big_has_total, small_done = held_between(api)
    got = {}

    def big():
        rows = api.search_risers(['big'], count=PAGE)
        got['big'] = (rows, api.last_reading, api.last_total)

    def small():
        assert big_has_total.wait(WAIT), 'the big search never started'
        rows = api.search_risers(['s1'], count=PAGE)
        got['small'] = (rows, api.last_reading, api.last_total)
        small_done.set()

    threads = [threading.Thread(target=big, name='big'),
               threading.Thread(target=small, name='small')]
    for one in threads:
        one.start()
    for one in threads:
        one.join(WAIT)
    assert not any(one.is_alive() for one in threads)

    rows, reading, total = got['big']
    assert len(rows) == BIG, 'the walk stopped on another search\'s total'
    assert reading.complete and reading.total == BIG and len(reading) == BIG
    assert total == BIG

    rows, reading, total = got['small']
    assert len(rows) == SMALL
    assert reading.complete and reading.total == SMALL
    assert total == SMALL
    assert api.shortfalls == []


def test_a_short_read_is_never_stamped_complete_beside_another():
    """The deletion gate: 500 of 1,200 must never read as complete."""
    api = shared_client()
    big_has_total, small_done = held_between(api)
    got = {}

    def big():
        api.search_risers(['big'], count=PAGE)
        got['big'] = api.last_reading

    def small():
        big_has_total.wait(WAIT)
        api.search_risers(['s1'], count=PAGE)
        small_done.set()

    threads = [threading.Thread(target=big, name='big'),
               threading.Thread(target=small, name='small')]
    for one in threads:
        one.start()
    for one in threads:
        one.join(WAIT)

    reading = got['big']
    assert not (reading.complete and len(reading) < BIG)


def test_a_refusal_on_one_thread_is_not_another_thread_s_reason():
    """
    A search that was refused and one that found nothing both give no rows;
    only the failure tells them apart, and it must be this search's own.
    """
    api = MeritAPIClient(SimpleNamespace())
    refused_said = threading.Event()
    quiet_done = threading.Event()

    def request(method, url, json=None, **kw):
        site = json['data']['filters']['siteids'][0]
        if site == 'refused':
            return SimpleNamespace(status_code=403)
        # No total: the reading falls back to its failure, or to "no total".
        return Answer({'risers': []})

    api._make_request = request
    got = {}

    def refused():
        api.search_risers(['refused'])
        refused_said.set()
        quiet_done.wait(WAIT)
        got['refused'] = api.last_reading

    def quiet():
        refused_said.wait(WAIT)
        api.search_risers(['quiet'])
        got['quiet'] = api.last_reading
        quiet_done.set()

    threads = [threading.Thread(target=refused), threading.Thread(target=quiet)]
    for one in threads:
        one.start()
    for one in threads:
        one.join(WAIT)

    assert 'failed' in got['refused'].trouble
    assert 'failed' not in got['quiet'].trouble
    assert 'sent no total' in got['quiet'].trouble


def test_fifty_two_sites_through_the_pool_each_get_their_own_rows():
    """The audit's shape: one big site among fifty-one small ones."""
    api = shared_client()
    sites = ['big'] + [f's{n}' for n in range(51)]
    for _ in range(5):
        out = all_at_once([lambda s=s: (api.search_risers([s], count=PAGE),
                                        api.last_reading)
                           for s in sites])
        assert len(out[0][0]) == BIG and out[0][1].complete
        assert all(len(rows) == SMALL and reading.complete
                   for rows, reading in out[1:])
    assert api.shortfalls == []


def test_a_search_in_a_worker_is_still_the_last_reading_on_the_loop():
    """
    The pages' shape: one client, one search in `to_thread`, and the reading
    asked for back on the event loop, which made no search of its own.
    """
    api = shared_client()
    in_thread(lambda: api.search_risers(['big'], count=PAGE))
    assert api.last_reading is not None and api.last_reading.complete
    assert len(api.last_reading) == BIG and api.last_total == BIG


# -- the shared pool -----------------------------------------------------

def test_answers_come_back_in_the_order_asked():
    assert all_at_once([lambda n=n: n * n for n in range(20)]) == [
        n * n for n in range(20)]


def test_the_first_failure_in_order_is_raised():
    def boom(n):
        raise ValueError(n)

    jobs = [lambda: 1, lambda: boom('second'), lambda: boom('third')]
    with pytest.raises(ValueError, match='second'):
        all_at_once(jobs)


def test_a_fan_out_inside_a_fan_out_finishes_with_the_pool_full():
    """
    Outer jobs that each fan out again, more of them than the pool has
    threads. With a task per job in a bounded pool every thread would be
    waiting on inner jobs queued behind it, for ever.
    """
    many = api_client.POOL_SIZE + 8
    done = {}

    def outer(n):
        return sum(all_at_once([lambda m=m: m for m in range(6)]))

    def run():
        done['answer'] = all_at_once([lambda n=n: outer(n)
                                      for n in range(many)], workers=many)

    runner = threading.Thread(target=run, daemon=True)
    runner.start()
    runner.join(WAIT)
    assert not runner.is_alive(), 'nested fan-out deadlocked'
    assert done['answer'] == [15] * many


def test_the_pool_is_kept_between_calls():
    """Fifty fan-outs, and never more threads than the one pool holds."""
    started = []
    real = threading.Thread.start

    def counting(self, *a, **k):
        started.append(self.name)
        return real(self, *a, **k)

    all_at_once([lambda: None] * 6)
    threading.Thread.start = counting
    try:
        for _ in range(50):
            all_at_once([lambda: None] * 6)
    finally:
        threading.Thread.start = real
    alive = [t for t in threading.enumerate()
             if t.name.startswith('merit-read')]
    assert len(alive) <= api_client.POOL_SIZE
    # A pool per call started five threads per call: 250 here.
    assert len(started) <= api_client.POOL_SIZE


def test_no_more_than_workers_run_at_once_for_one_call():
    lock = threading.Lock()
    now = {'in': 0, 'most': 0}
    gate = threading.Barrier(3, timeout=WAIT)

    def job():
        with lock:
            now['in'] += 1
            now['most'] = max(now['most'], now['in'])
        try:
            gate.wait()
        except threading.BrokenBarrierError:
            pass
        with lock:
            now['in'] -= 1

    all_at_once([job] * 9, workers=3)
    assert now['most'] == 3


# -- sessions ---------------------------------------------------------------

def in_thread(fn):
    box = {}
    worker = threading.Thread(target=lambda: box.setdefault('v', fn()))
    worker.start()
    worker.join(WAIT)
    return box['v']


def test_one_session_per_client_across_threads_and_one_pool_for_all():
    alice = MeritAPIClient(SimpleNamespace())
    bob = MeritAPIClient(SimpleNamespace())
    first = in_thread(alice._session)
    again = in_thread(alice._session)
    assert first is again, 'a new thread should not mean a new session'
    other = in_thread(bob._session)
    assert other is not first, 'two users must not share a cookie jar'
    url = 'https://merit.example/api/searchRisers'
    assert first.get_adapter(url) is other.get_adapter(url) \
        is api_client._ADAPTER


def test_a_cookie_merit_sets_is_not_kept_for_anyone():
    """
    Every request carries its user's cookies explicitly; the session's jar
    must stay empty, so threads reading it can never see it change and no
    response can leave a cookie behind for a later request.
    """
    held = in_thread(MeritAPIClient(SimpleNamespace())._session)
    head = email.message.Message()
    head['Set-Cookie'] = 'session=someone-elses; Path=/'
    response = SimpleNamespace(_original_response=SimpleNamespace(msg=head))
    request = requests.Request('GET', 'https://merit.example/x').prepare()
    extract_cookies_to_jar(held.cookies, request, response)
    assert len(held.cookies) == 0


def test_closing_one_session_does_not_close_the_shared_pool():
    shared = api_client._ADAPTER.poolmanager
    shared.connection_from_url('https://merit.example/')   # no socket yet
    held = in_thread(MeritAPIClient(SimpleNamespace())._session)
    held.close()
    assert len(shared.pools) >= 1, 'one session closed everyone\'s pool'
