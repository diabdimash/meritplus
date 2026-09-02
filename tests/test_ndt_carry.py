"""
The bytes on their way from the browser to Merit.

The module's whole economy is that it reads names, not files: a campaign is
up to seventy gigabytes. So what matters here is that a run holds names and
never bytes, that it accepts only what it asked for, and that one nobody
finishes cannot accumulate.
"""

import time

from features.ndt import carry


def test_a_run_holds_names_and_never_bytes():
    """
    The whole design. An earlier version kept a joint's files until it had
    them all, which at seventy gigabytes across two hundred joints is a third
    of a gigabyte in memory per joint, per person filing.
    """
    run = carry.Run('t', 'AMS-001', 'i-1', ['a/one.scn'])
    run.took('a/one.scn', 'stored-1.scn', 41_000_000)
    assert run.stored == {'a/one.scn': 'stored-1.scn'}
    assert run.sizes == {'a/one.scn': 41_000_000}
    # Nothing anywhere on it is bytes.
    assert not any(isinstance(v, (bytes, bytearray))
                   for v in vars(run).values())


def test_only_the_files_it_asked_for():
    """
    The route is reachable by whatever a signed-in page can be made to do. A
    run that accepted anything it was offered would be a way to push files
    into Merit from a page.
    """
    run = carry.Run('t', 'AMS-001', 'i-1', ['a/one.scn'])
    assert run.wants('a/one.scn')
    assert not run.wants('somewhere/else.scn')


def test_a_file_already_through_is_not_wanted_again():
    """A browser retrying one that got there should carry on, not resend."""
    run = carry.Run('t', 'AMS-001', 'i-1', ['a'])
    run.took('a', 'stored', 1)
    assert not run.wants('a')
    assert run.done


def test_a_run_knows_what_it_is_still_waiting_for():
    run = carry.Run('t', 'AMS-001', 'i-1', ['a', 'b'])
    assert run.missing == ['a', 'b'] and not run.done
    run.took('a', 'stored-a', 1)
    assert run.missing == ['b'] and run.sent == 1 and not run.done
    run.took('b', 'stored-b', 1)
    assert run.done


def test_a_run_that_failed_is_not_done_even_with_everything_through():
    run = carry.Run('t', 'AMS-001', 'i-1', ['a'])
    run.took('a', 'stored-a', 1)
    run.failed = 'Merit would not take the file'
    assert not run.done


def test_each_run_gets_its_own_token():
    carrier = carry.Carrier()
    one = carrier.open('AMS-001', 'i-1', ['a'])
    two = carrier.open('AMS-002', 'i-1', ['a'])
    assert one.token != two.token
    assert carrier.get(one.token) is one
    assert carrier.get('nothing like it') is None


def test_closing_a_run_forgets_it():
    carrier = carry.Carrier()
    run = carrier.open('AMS-001', 'i-1', ['a'])
    carrier.close(run.token)
    assert carrier.get(run.token) is None


def test_a_run_nobody_finished_loses_its_room(monkeypatch):
    """
    The room is taken by the next run that needs it rather than by a timer,
    because a timer is one more thing to run and to get wrong.
    """
    carrier = carry.Carrier()
    stale = carrier.open('AMS-001', 'i-1', ['a'])
    stale.opened = time.time() - carry.KEEP_SECONDS - 1
    carrier.open('AMS-002', 'i-1', ['b'])
    assert carrier.get(stale.token) is None


def test_a_run_still_in_time_is_left_alone():
    carrier = carry.Carrier()
    fresh = carrier.open('AMS-001', 'i-1', ['a'])
    carrier.open('AMS-002', 'i-1', ['b'])
    assert carrier.get(fresh.token) is fresh


def test_sending_a_file_keeps_a_slow_run_alive():
    """
    A joint of very large scans on a poor connection is a run that takes a
    long time and is not abandoned. Each file through resets the clock.
    """
    run = carry.Run('t', 'AMS-001', 'i-1', ['a'])
    run.opened = time.time() - carry.KEEP_SECONDS - 1
    run.took('a', 'stored', 1)
    assert run.opened > time.time() - 5


def test_runs_do_not_pile_up_for_ever(monkeypatch):
    monkeypatch.setattr(carry, 'MOST_RUNS', 3)
    carrier = carry.Carrier()
    first = carrier.open('AMS-001', 'i-1', ['a'])
    for n in range(2, 6):
        carrier.open(f'AMS-00{n}', 'i-1', ['a'])
    assert carrier.get(first.token) is None
    assert carrier.count <= 3
