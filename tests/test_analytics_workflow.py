"""
Where work is stuck, rather than where it is due.

Inspections and assessments share a state machine and two people, so one model
serves both. The rows were captured from Merit; the workflow states other than
CONFIRMED are built here rather than in the fixture, because every row in the
real capture happened to be confirmed and a fixture must stay what Merit sent.

The limit that decides the wording: neither row says when a record entered its
current state. An inspection carries dateCreated and an assessment assessedDate,
so age is measured from when the record was made and the page says "started N
days ago and not confirmed" rather than "N days in this state".
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from features.analytics import workflow as w
from features.analytics.workflow import ASSESSMENTS, INSPECTIONS, Record

FIXTURES = Path(__file__).parent / 'fixtures'
NOW = datetime(2026, 8, 24)


def load(name):
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


def record(state='DRAFT', days_ago=30, kind=INSPECTIONS, who='Devin Kline',
           joint='BVS-016'):
    return Record(kind=kind, record_id=f'{joint}-{state}', state=state,
                  started=NOW - timedelta(days=days_ago), joint=joint,
                  serial='10656566-003-56189', rig='Constellation Brava Star',
                  account='HMH', type_name='Annual', raised_by=who,
                  finished_by='David Alatorre')


# -- reading the real rows -------------------------------------------------

def test_an_inspection_row_becomes_a_record():
    row = load('search_inspections')['data']['inspections'][0]
    one = w.inspection_record(row)
    assert one.kind == INSPECTIONS
    assert one.state == 'CONFIRMED'
    assert one.joint == 'BVS-016'
    assert one.rig == 'Constellation Brava Star'
    assert one.account == 'HMH'
    assert one.type_name == 'Ad Hoc'
    assert one.raised_by == 'Devin Kline'
    assert one.finished_by == 'David Alatorre'


def test_an_inspection_is_dated_from_when_the_record_was_made():
    """
    There is no inspection date on the row. Only dateCreated, which is why the
    page says "started" rather than "inspected".
    """
    row = load('search_inspections')['data']['inspections'][0]
    assert w.inspection_record(row).started == datetime.fromtimestamp(1785992400)
    assert 'date' not in row


def test_an_assessment_row_becomes_the_same_shape_of_record():
    row = load('search_assessments')['assessments'][0]
    one = w.assessment_record(row)
    assert one.kind == ASSESSMENTS
    assert one.state == 'CONFIRMED'
    assert one.joint == '90'
    assert one.rig == 'Deepwater Aquila'
    assert one.raised_by == 'Peter Ma'
    assert one.finished_by == 'Dinmukhammed Abdimash'
    assert one.type_name == 'Annual'


def test_a_row_with_no_id_is_not_a_record():
    assert w.inspection_record({'status': {'name': 'DRAFT'}}) is None
    assert w.assessment_record({'status': {'name': 'DRAFT'}}) is None


def test_a_row_with_no_status_is_not_guessed_at():
    one = w.inspection_record({'id': 'x'})
    assert one.state == 'UNKNOWN'


# -- how long something has been going -------------------------------------

def test_age_is_counted_from_when_it_was_started():
    assert record(days_ago=40).age(NOW) == 40


def test_a_record_with_no_date_has_no_age():
    assert Record(INSPECTIONS, 'x', 'DRAFT', None).age(NOW) is None


@pytest.mark.parametrize('state, days, stale', [
    ('DRAFT', 40, True),
    ('PENDING', 40, True),
    ('REJECTED', 40, True),
    ('CONFIRMED', 400, False),      # finished, however old
    ('DRAFT', 3, False),            # young
    ('DRAFT', 14, True),            # Merit's own threshold
])
def test_only_unfinished_and_old_work_is_stale(state, days, stale):
    assert record(state=state, days_ago=days).stale(NOW) is stale


def test_a_confirmed_record_is_never_waiting_on_anybody():
    """However long ago it was made. Merit's red tile does not distinguish."""
    assert record(state='CONFIRMED', days_ago=900).stale(NOW) is False


# -- what it adds up to ----------------------------------------------------

def test_the_flow_is_counted_at_every_step():
    """
    NEW is named even at nought. It is in the workflow diagrams and not in
    Merit's catalogue, and a step missing from the count reads as a step that
    does not exist rather than one nothing is sitting at.
    """
    records = [record('DRAFT'), record('DRAFT'), record('PENDING'),
               record('CONFIRMED'), record('REJECTED')]
    assert w.by_state(records) == {'NEW': 0, 'DRAFT': 2, 'PENDING': 1,
                                   'CONFIRMED': 1, 'REJECTED': 1}


def test_a_record_in_a_state_merit_has_not_told_us_about_is_still_counted():
    """Anything not confirmed is unfinished, so nothing falls between."""
    assert w.by_state([record('NEW')])['NEW'] == 1
    assert w.stuck([record('NEW', 40)], NOW)


def test_the_two_kinds_can_be_counted_apart():
    records = [record('DRAFT', kind=INSPECTIONS),
               record('DRAFT', kind=ASSESSMENTS),
               record('DRAFT', kind=ASSESSMENTS)]
    assert w.by_state(records, INSPECTIONS)['DRAFT'] == 1
    assert w.by_state(records, ASSESSMENTS)['DRAFT'] == 2


def test_the_ages_are_a_distribution_not_a_threshold():
    """
    One thing from last week and one from last March is not the same as two
    from Tuesday, and a red light says the same about both.
    """
    records = [record('PENDING', 3), record('PENDING', 60), record('PENDING', 9)]
    assert w.ages(records, NOW)['PENDING'] == [3, 9, 60]


def test_finished_work_is_in_no_age_distribution():
    assert w.ages([record('CONFIRMED', 40)], NOW)['DRAFT'] == []


def test_what_is_stuck_is_oldest_first_and_named():
    records = [record('DRAFT', 20, joint='newer'),
               record('PENDING', 90, joint='oldest'),
               record('CONFIRMED', 200, joint='done'),
               record('DRAFT', 2, joint='fresh')]
    assert [r.label for r in w.stuck(records, NOW)] == ['oldest', 'newer']


def test_the_threshold_can_be_moved():
    records = [record('DRAFT', 20)]
    assert w.stuck(records, NOW, days=30) == []
    assert len(w.stuck(records, NOW, days=10)) == 1


# -- whose work it is ------------------------------------------------------

def test_unfinished_work_is_attributed_to_whoever_raised_it():
    """Merit charts nobody. Both rows name two people."""
    records = [record('DRAFT', 30, who='Devin Kline'),
               record('PENDING', 40, who='Devin Kline'),
               record('DRAFT', 30, who='Peter Ma'),
               record('CONFIRMED', 30, who='Peter Ma')]
    assert w.waiting_on(records, NOW) == {'Devin Kline': 2, 'Peter Ma': 1}


def test_work_with_nobody_named_is_still_counted():
    assert w.waiting_on([record('DRAFT', 30, who='')], NOW) \
        == {'Unattributed': 1}


def test_nothing_stuck_means_nobody_is_waited_on():
    assert w.waiting_on([record('CONFIRMED', 30)], NOW) == {}


# -- what got finished -----------------------------------------------------

def test_confirmed_work_is_counted_by_month():
    records = [record('CONFIRMED', 20), record('CONFIRMED', 20),
               record('CONFIRMED', 50, kind=ASSESSMENTS)]
    through = w.throughput(records, NOW, months=6)
    assert len(through['months']) == 6
    assert sum(through[INSPECTIONS]) == 2
    assert sum(through[ASSESSMENTS]) == 1


def test_unfinished_work_is_not_throughput():
    through = w.throughput([record('DRAFT', 20), record('PENDING', 20)],
                           NOW, months=6)
    assert sum(through[INSPECTIONS]) == 0


# -- reading it from Merit -------------------------------------------------

class FakeApi:
    def __init__(self, calls):
        self.calls = calls

    def inspection_rows(self, site_ids, **kw):
        self.calls.append(('inspections', tuple(site_ids)))
        return load('search_inspections')['data']['inspections']

    def search_assessments(self, site_ids, **kw):
        self.calls.append(('assessments', tuple(site_ids)))
        return load('search_assessments')['assessments']


def test_a_rig_costs_two_requests(monkeypatch):
    calls = []
    monkeypatch.setattr(w, 'MeritAPIClient', lambda auth: FakeApi(calls))
    found = w.read(None, [{'id': 's-1', 'name': 'Brava'}])
    assert [kind for kind, _ in calls] == ['inspections', 'assessments']
    assert w.requests_for([{'id': 's-1'}]) == 2
    assert len(found) == 6          # 3 inspections + 3 assessments


def test_both_kinds_come_back_together(monkeypatch):
    monkeypatch.setattr(w, 'MeritAPIClient', lambda auth: FakeApi([]))
    found = w.read(None, [{'id': 's-1', 'name': 'Brava'}])
    assert {r.kind for r in found} == {INSPECTIONS, ASSESSMENTS}


def test_one_endpoint_failing_leaves_the_other_s_records_usable(monkeypatch):
    """
    Both searches used to sit inside one try, so an inspection failure took
    that rig's assessments with it. They are separate requests and separate
    failures.
    """
    class Broken(FakeApi):
        def inspection_rows(self, site_ids, **kw):
            raise RuntimeError('Merit said no')

    monkeypatch.setattr(w, 'MeritAPIClient', lambda auth: Broken([]))
    found = w.read(None, [{'id': 's-1', 'name': 'Brava'}])
    assert {r.kind for r in found} == {ASSESSMENTS}


def test_every_rig_goes_in_one_request_not_one_each(monkeypatch):
    """
    Both endpoints take a list of site ids, and both rows say which rig they
    are on, so ten rigs need not be twenty round trips.
    """
    calls = []
    monkeypatch.setattr(w, 'MeritAPIClient', lambda auth: FakeApi(calls))
    sites = [{'id': f's-{n}', 'name': f'Rig {n}'} for n in range(1, 11)]
    w.read(None, sites)
    assert len(calls) == 2, calls
    for _kind, asked in calls:
        assert len(asked) == 10, 'a request left some rigs out'
    assert w.requests_for(sites) == 2
