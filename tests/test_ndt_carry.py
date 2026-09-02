"""
The bytes on their way from the browser to Merit.

The module's whole economy is that it reads names, not files. This is the one
place bytes exist, so what matters is that they exist briefly, only for what
was asked for, and never in a quantity that could fill the machine.
"""

import time

from features.ndt import carry


def test_only_the_files_that_were_asked_for_are_kept():
    """
    The route is reachable by anything the signed-in browser can be made to
    do. A batch that accepted whatever it was sent would be a way to fill
    this machine's memory from a page.
    """
    batch = carry.Batch('t', ['a/one.scn', 'a/two.csv'])
    assert batch.take('a/one.scn', b'12345')
    assert not batch.take('somewhere/else.scn', b'x' * 1000)
    assert list(batch.held) == ['a/one.scn']
    assert batch.total == 5


def test_a_batch_knows_what_it_is_still_waiting_for():
    batch = carry.Batch('t', ['a', 'b'])
    assert batch.missing == ['a', 'b'] and not batch.done
    batch.take('a', b'x')
    assert batch.missing == ['b'] and not batch.done
    batch.take('b', b'y')
    assert batch.done


def test_the_same_file_twice_is_counted_once():
    """A retried post must not make the batch look twice its size."""
    batch = carry.Batch('t', ['a'])
    batch.take('a', b'12345')
    batch.take('a', b'12345')
    assert batch.total == 5


def test_a_batch_cannot_grow_past_what_it_is_allowed(monkeypatch):
    monkeypatch.setattr(carry, 'MOST_BYTES', 10)
    batch = carry.Batch('t', ['a', 'b'])
    assert batch.take('a', b'12345')
    assert not batch.take('b', b'123456'), 'that would be eleven bytes'
    assert batch.total == 5


def test_each_batch_gets_its_own_token():
    carrier = carry.Carrier()
    one = carrier.open(['a'])
    two = carrier.open(['a'])
    assert one.token != two.token
    assert carrier.get(one.token) is one
    assert carrier.get('nothing like it') is None


def test_closing_a_batch_drops_the_bytes_it_held():
    carrier = carry.Carrier()
    batch = carrier.open(['a'])
    batch.take('a', b'x' * 100)
    assert carrier.holding == 100
    carrier.close(batch.token)
    assert carrier.get(batch.token) is None
    assert carrier.holding == 0


def test_a_batch_nobody_finished_loses_its_room(monkeypatch):
    """
    An abandoned tab must not leave a gigabyte behind. The room is taken by
    the next run that needs it rather than by a timer, because a timer is one
    more thing to run and to get wrong.
    """
    carrier = carry.Carrier()
    stale = carrier.open(['a'])
    stale.take('a', b'x' * 1000)
    stale.opened = time.time() - carry.KEEP_SECONDS - 1
    carrier.open(['b'])
    assert carrier.get(stale.token) is None
    assert carrier.holding == 0


def test_a_batch_still_in_time_is_left_alone():
    carrier = carry.Carrier()
    fresh = carrier.open(['a'])
    fresh.take('a', b'x')
    carrier.open(['b'])
    assert carrier.get(fresh.token) is fresh
