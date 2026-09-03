"""
The measurement, measured.

An instrument that is wrong is worse than none: it sends the next day's work
at whichever half it mistakenly blamed.
"""
from time import sleep

import pytest

from core.timing import KEEP, Call, Ledger, Span


def test_a_span_separates_waiting_from_working():
    """
    The whole point. Fewer requests help one of these and not the other, and
    the read has twice been made faster without knowing which it was.
    """
    one = Span('Records', ms=1000.0, waiting=250.0)
    assert one.working == 750.0
    assert one.share_waiting == pytest.approx(0.25)


def test_working_is_never_negative():
    """
    Calls inside a span can outlast it -- a retry finishing after the span
    closed -- and a phase that reports minus four hundred milliseconds of
    work is an instrument nobody will believe again.
    """
    assert Span('odd', ms=10.0, waiting=99.0).working == 0.0


def test_a_call_counts_towards_every_span_it_is_inside():
    ledger = Ledger()
    with ledger.span('The read'):
        with ledger.span('Records'):
            with ledger.measure('searchInspections') as call:
                call.rows = 40
        with ledger.measure('searchLibrary') as call:
            call.rows = 9

    whole = ledger.whole()
    assert whole.name == 'The read'
    assert whole.calls == 2 and whole.rows == 49
    records = ledger.filled(
        next(one for one in ledger.spans if one.name == 'Records'))
    assert records.calls == 1 and records.rows == 40


def test_two_phases_side_by_side_both_survive_the_breakdown():
    """
    Nesting was worked out from duration, so of two phases beside each other
    the quicker was read as part of the slower and dropped out. Which one
    dropped out depended on which happened to be slower that day.
    """
    ledger = Ledger()
    for name, rows, nap in (('Joints', 200, 0.02), ('Records', 90, 0.001)):
        with ledger.span(name):
            with ledger.measure('searchRisers') as call:
                call.rows = rows
                sleep(nap)

    assert {one.name for one in ledger.phases()} == {'Joints', 'Records'}
    assert ledger.whole().rows == 290, 'the read is its phases added up'


def test_a_failed_call_is_still_timed_and_marked():
    """
    A request that took four seconds to fail took four seconds. Dropping it
    would make the read look faster than it was, which is the wrong way for
    a measurement to be wrong.
    """
    ledger = Ledger()
    with pytest.raises(RuntimeError):
        with ledger.span('The read'):
            with ledger.measure('searchRisers'):
                raise RuntimeError('Merit said no')

    assert len(ledger.calls) == 1
    assert not ledger.calls[0].ok
    assert ledger.calls[0].ms >= 0
    assert ledger.whole().calls == 1


def test_calls_are_grouped_by_endpoint_slowest_first():
    ledger = Ledger()
    for what, ms in (('searchRisers', 30.0), ('searchLibrary', 500.0),
                     ('searchRisers', 20.0)):
        ledger.record(Call(what, ms=ms, rows=10))
    grouped = ledger.by_endpoint()
    assert list(grouped) == ['searchLibrary', 'searchRisers']
    assert grouped['searchRisers'].calls == 2
    assert grouped['searchRisers'].ms == 50.0


def test_the_ledger_does_not_grow_without_end():
    """A runaway loop is not better diagnosed by ten thousand rows of it."""
    ledger = Ledger()
    for n in range(KEEP + 25):
        ledger.record(Call('searchRisers', page=n))
    assert len(ledger.calls) == KEEP
    assert ledger.dropped == 25
    assert '25 further calls not kept' in ledger.report()


def made(waiting_ms, total_ms, what='searchRisers'):
    """A ledger reading as though one phase took that long."""
    ledger = Ledger()
    ledger.spans.append(Span('Fetching', ms=total_ms, waiting=waiting_ms,
                             calls=1))
    ledger.record(Call(what, ms=waiting_ms))
    return ledger


def test_the_verdict_says_which_half_to_work_on():
    assert 'Fewer or smaller requests' in made(900.0, 1000.0).verdict()
    assert 'would not have helped' in made(100.0, 1000.0).verdict()
    assert 'Neither half' in made(500.0, 1000.0).verdict()


def test_a_verdict_names_the_endpoint_worth_looking_at():
    ledger = made(800.0, 1000.0, what='searchLibrary')
    ledger.record(Call('searchRisers', ms=90.0))
    assert 'searchLibrary' in ledger.verdict()


def test_nothing_measured_says_so_rather_than_showing_a_blank_table():
    assert Ledger().report() == 'Nothing was measured.'
    assert Ledger().verdict() == ''


def test_the_report_holds_the_numbers_somebody_would_ask_for():
    ledger = Ledger()
    with ledger.span('Joints'):
        with ledger.measure('searchRisers', page=2) as call:
            call.rows = 1270
            call.size = 4_600_000
            sleep(0.002)
    said = ledger.report()
    for wanted in ('The read', 'Joints', 'searchRisers', '1,270', 'page 2'):
        assert wanted in said, wanted


def test_measuring_costs_the_read_nothing_it_would_notice():
    """
    An instrument heavy enough to change what it measures is not one.
    """
    ledger = Ledger()
    from time import perf_counter
    started = perf_counter()
    for _ in range(10_000):
        ledger.record(Call('searchRisers'))
    spent = (perf_counter() - started) * 1000
    assert spent < 250, f'{spent:.0f}ms to record 10,000 calls'


def test_a_phase_reports_the_rows_that_went_through_it():
    """
    Rows are not known when a call finishes -- the body still has to be
    unwrapped -- so recording them only against the call left every phase
    reporting nought, and the one number that says whether a phase is slow
    because of volume was missing from the table.
    """
    ledger = Ledger()
    with ledger.span('Records'):
        with ledger.measure('searchInspections'):
            pass
        ledger.note_rows(1400)
        with ledger.measure('searchAssessments'):
            pass
        ledger.note_rows(3100)

    records = ledger.phases()[0]
    assert records.rows == 4500
    assert ledger.calls[0].rows == 1400 and ledger.calls[1].rows == 3100
    assert '4,500' in ledger.report()


def test_noting_rows_before_any_call_is_harmless():
    ledger = Ledger()
    ledger.note_rows(90)
    assert ledger.calls == []


def test_an_endpoint_name_is_never_cut_to_where_two_look_alike():
    """
    Cut to 25 characters the table read "searchRisers (assessments" and
    "searchRisers (inspections" -- the two calls the whole exercise was
    trying to tell apart, truncated to the same string.
    """
    ledger = Ledger()
    ledger.record(Call('searchRisers (assessments_due)', ms=3980.0))
    ledger.record(Call('searchRisers (inspections_due)', ms=431.0))
    said = ledger.report()
    assert 'searchRisers (assessments_due)' in said
    assert 'searchRisers (inspections_due)' in said


def test_the_ask_label_does_not_leak_between_threads():
    """
    Held on the client, the label leaked the moment reads fanned out: six
    dashboard chunks and fifty-two library calls all came back labelled
    searchStatusDashboard, so the instrument that says where the time goes
    was pointing at the wrong endpoint.
    """
    import threading
    from types import SimpleNamespace
    from core.api_client import MeritAPIClient, all_at_once

    api = MeritAPIClient(SimpleNamespace())
    seen = {}

    def under(name):
        with api.asking(name):
            # Long enough that the threads genuinely overlap.
            for _ in range(20_000):
                pass
            seen[name] = getattr(api._local, 'asking', None)
        return seen[name]

    got = all_at_once([lambda n=n: under(f'ask-{n}') for n in range(6)])
    assert got == [f'ask-{n}' for n in range(6)], got
    assert getattr(api._local, 'asking', None) is None


def test_overlapping_waits_do_not_read_as_more_than_all_of_the_time():
    """
    Six requests at once wait six times the elapsed stretch. That is the
    point of a pool, not a fault -- but "240% of this read was waiting"
    would read as a broken instrument.
    """
    one = Span('Documents', ms=1000.0, waiting=5200.0)
    assert one.overlapped
    assert one.share_waiting == 1.0
    assert one.working == 0.0


def test_a_read_that_overlapped_says_so_rather_than_looking_broken():
    ledger = Ledger()
    ledger.spans.append(Span('Documents', ms=2570.0, waiting=14760.0, calls=52))
    ledger.record(Call('searchLibrary', ms=14760.0))
    said = ledger.report()
    assert 'overlapped' in said
    assert 'overlapping' in ledger.verdict()
    assert 'Asking for less' in ledger.verdict()


def test_phases_that_ran_at_once_do_not_add_up_to_the_read():
    """
    Four fetches at a time finish in the time the slowest takes, not the sum
    of all four. Adding the phases would report a ten second read as
    seventeen, which is a breakdown describing something that did not happen.
    """
    ledger = Ledger()
    with ledger.span('The read', root=True) as whole:
        for name, ms in (('Records', 4100.0), ('Documents', 1380.0)):
            ledger.spans.append(Span(name, ms=ms, depth=1))
        whole_ms = 4200.0
    whole.ms = whole_ms

    assert ledger.whole().name == 'The read'
    assert ledger.whole().ms == 4200.0, 'the read is its own span, not a sum'
    assert {one.name for one in ledger.phases()} == {'Records', 'Documents'}
    assert 'ran alongside each other' in ledger.report()


def test_one_top_level_span_is_still_a_phase_not_a_read():
    """
    Guessing the root from the shape emptied the breakdown whenever a read
    had a single phase.
    """
    ledger = Ledger()
    with ledger.span('Joints'):
        ledger.record(Call('searchRisers', ms=10.0, rows=5))
    assert [one.name for one in ledger.phases()] == ['Joints']
    assert ledger.whole().name == 'The read'


def test_two_phases_at_once_are_not_each_credited_with_the_others_calls():
    """
    Spans were credited from whichever were open when a call finished. Once
    three reads ran at the same time that gave each of them all three's
    requests -- Joints reporting 13,000 rows it never asked for.
    """
    import threading
    from core.api_client import all_at_once

    ledger = Ledger()

    def phase(name, rows):
        with ledger.span(name):
            with ledger.measure(f'search{name}'):
                sleep(0.02)
            ledger.note_rows(rows)

    with ledger.span('The read', root=True):
        all_at_once([lambda: phase('Joints', 1973),
                     lambda: phase('Records', 27726),
                     lambda: phase('Documents', 6505)])

    by_name = {one.name: one for one in ledger.phases()}
    assert set(by_name) == {'Joints', 'Records', 'Documents'}
    assert by_name['Joints'].calls == 1, by_name['Joints'].calls
    assert by_name['Joints'].rows == 1973
    assert by_name['Records'].rows == 27726
    assert ledger.whole().calls == 3, 'the read still sees all three'
