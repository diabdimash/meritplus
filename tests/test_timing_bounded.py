"""
A ledger kept for the life of a page does not grow for the life of the page.

Calls were capped at KEEP and spans were not, and analytics keeps one client
-- and so one ledger -- for as long as the page is open, opening a span per
joint somebody looks at.
"""
from core import timing
from core.timing import Ledger


def test_spans_are_capped_and_the_whole_read_is_never_dropped(monkeypatch):
    monkeypatch.setattr(timing, 'KEEP_SPANS', 50)
    ledger = Ledger()
    with ledger.span('The read', root=True):
        with ledger.span('Joints'):
            pass
    for n in range(500):
        with ledger.span(f'One joint {n}'):
            pass
    assert len(ledger.spans) == 50
    assert ledger.dropped_spans == 452
    assert ledger.whole() is not None and ledger.whole().name == 'The read'
    # The newest are what is kept.
    assert ledger.spans[-1].name == 'One joint 499'
    assert 'older stretches not kept' in ledger.report()


def test_a_ledger_under_the_cap_keeps_everything():
    ledger = Ledger()
    for n in range(10):
        with ledger.span(f's{n}'):
            pass
    assert len(ledger.spans) == 10 and ledger.dropped_spans == 0
    assert 'not kept' not in ledger.report()
