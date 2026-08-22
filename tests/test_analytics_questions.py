"""
What the dashboard counts, and what it refuses to trust.

Merit was asked directly what it can answer. It carries certificateIssueDate
and certificateExpirationDate on every riser, so one request per rig brings
back everything -- but its expired, overdue and valid filters are ignored, each
returning the whole rig. A dashboard built on those would have reported every
joint on every rig as expired, which reads as a fleet emergency and is a bug.

So everything here is worked out from the dates, and these tests are the proof
that the arithmetic is right without a network anywhere near them.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import questions as q
from features.analytics.questions import Joint, RigStanding

NOW = datetime(2026, 8, 22)


def joint(expires_in_days=None, issued_days_ago=365, number='A-1', **kw):
    expires = None if expires_in_days is None else NOW + timedelta(days=expires_in_days)
    return Joint(riser_id=kw.get('riser_id', number),
                 joint_number=number,
                 serial=kw.get('serial', '11053607-001'),
                 issued=NOW - timedelta(days=issued_days_ago),
                 expires=expires)


def rig(name='Deepwater Aquila', joints=(), **kw):
    return RigStanding(site_id=kw.get('site_id', 's-1'), name=name,
                       account=kw.get('account', 'Transocean'),
                       joints=list(joints))


# -- where one joint stands ------------------------------------------------

@pytest.mark.parametrize('days, expected', [
    (-15, 'expired'),      # the real one Merit returned: lapsed a fortnight ago
    (-1, 'expired'),
    (0, 'expiring'),
    (30, 'expiring'),
    (60, 'expiring'),
    (61, 'valid'),
    (300, 'valid'),
])
def test_a_certificate_is_read_from_its_expiry(days, expected):
    assert joint(days).state(NOW) == expected


def test_a_joint_with_no_expiry_is_not_called_valid():
    """
    Unknown is its own answer. Counted as valid it would hide a joint nobody
    has certified; counted as expired it would invent an emergency.
    """
    assert joint(None).state(NOW) == 'unknown'


def test_days_left_is_reported_for_planning():
    assert joint(45).days_left(NOW) == 45
    assert joint(-15).days_left(NOW) == -15
    assert joint(None).days_left(NOW) is None


def test_a_joint_is_named_by_its_joint_number():
    assert joint(30, number='LGS-045').label == 'LGS-045'


# -- reading Merit's rows --------------------------------------------------

class FakeApi:
    def __init__(self, risers, counter):
        self.risers, self.counter = risers, counter

    def search_risers(self, site_ids, count=500, **filters):
        self.counter.append((tuple(site_ids), filters))
        return list(self.risers)


@pytest.fixture
def merit(monkeypatch):
    calls = []
    rows = [
        {'id': 'r-1', 'jointNumber': 'A-1', 'serialNumber': '11053607-001',
         'certificateIssueDate': 1749618000,
         'certificateExpirationDate': 1786078800},
        {'id': 'r-2', 'jointNumber': 'A-2', 'serialNumber': '11053607-002',
         'certificateIssueDate': None, 'certificateExpirationDate': None},
    ]
    monkeypatch.setattr(q, 'MeritAPIClient',
                        lambda auth: FakeApi(rows, calls))
    return calls


def test_a_rig_is_one_request(merit):
    q.read_rigs(None, [{'id': 's-1', 'name': 'Aquila'}])
    assert len(merit) == 1


def test_the_fleet_is_one_request_per_rig(merit):
    sites = [{'id': f's-{n}', 'name': f'Rig {n}'} for n in range(52)]
    q.read_rigs(None, sites)
    assert len(merit) == 52
    assert q.requests_for(sites) == 52


def test_merits_own_expired_filter_is_never_asked_for(merit):
    """
    Asked directly, it returned 113 of 113 joints. A dashboard built on it
    would have called every joint on every rig expired.
    """
    q.read_rigs(None, [{'id': 's-1', 'name': 'Aquila'}])
    for _sites, filters in merit:
        assert not filters.get('expired')
        assert not filters.get('overdue')
        assert not filters.get('valid')


def test_the_dates_merit_sent_are_read(merit):
    rigs = q.read_rigs(None, [{'id': 's-1', 'name': 'Aquila'}])
    first = rigs[0].joints[0]
    assert first.issued == datetime.fromtimestamp(1749618000)
    assert first.expires == datetime.fromtimestamp(1786078800)


def test_a_riser_without_dates_is_carried_with_none(merit):
    rigs = q.read_rigs(None, [{'id': 's-1', 'name': 'Aquila'}])
    assert rigs[0].joints[1].expires is None


def test_a_rig_that_cannot_be_read_is_kept_and_says_why(monkeypatch):
    """A rig missing from a dashboard reads as a rig with nothing wrong."""
    class Broken:
        def search_risers(self, *a, **k):
            raise RuntimeError('Merit said no')

    monkeypatch.setattr(q, 'MeritAPIClient', lambda auth: Broken())
    rigs = q.read_rigs(None, [{'id': 's-1', 'name': 'Aquila'}])
    assert len(rigs) == 1
    assert 'Merit said no' in rigs[0].error
    assert rigs[0].total == 0


# -- what a rig adds up to -------------------------------------------------

def test_a_rig_counts_each_state():
    one = rig(joints=[joint(-10, number='A'), joint(30, number='B'),
                      joint(200, number='C'), joint(None, number='D')])
    assert one.counts(NOW) == {'expired': 1, 'expiring': 1, 'valid': 1,
                               'unknown': 1}


def test_what_needs_attention_is_worst_first():
    one = rig(joints=[joint(50, number='soon'), joint(-30, number='long gone'),
                      joint(-1, number='just went'), joint(300, number='fine')])
    assert [j.label for j in one.needing_attention(NOW)] == \
        ['long gone', 'just went', 'soon']


def test_a_valid_joint_needs_no_attention():
    assert rig(joints=[joint(300)]).needing_attention(NOW) == []


# -- the wall --------------------------------------------------------------

def test_a_rig_certified_in_one_campaign_shows_as_a_spike():
    """
    Which is what the real fleet does: 112 of 113 joints expiring inside sixty
    days, because the whole string was done at once. The spike is the month
    somebody has to plan for.
    """
    campaign = rig(joints=[joint(75, number=f'J-{n}') for n in range(40)])
    wall = q.expiry_wall([campaign], months=12, now=NOW)
    counts = wall.rows['Deepwater Aquila']
    assert max(counts) == 40
    assert sum(counts) == 40


def test_the_busiest_month_is_named():
    campaign = rig(joints=[joint(75, number=f'J-{n}') for n in range(40)])
    wall = q.expiry_wall([campaign], months=12, now=NOW)
    assert wall.busiest == 'Nov 26'


def test_an_already_expired_joint_is_not_put_into_a_future_month():
    """A rig with thirty lapsed certificates must not put thirty into August."""
    one = rig(joints=[joint(-40, number=f'J-{n}') for n in range(30)]
                     + [joint(45, number='later')])
    wall = q.expiry_wall([one], months=12, now=NOW)
    assert wall.already['Deepwater Aquila'] == 30
    assert sum(wall.rows['Deepwater Aquila']) == 1
    assert wall.expired_total == 30


def test_a_joint_expiring_past_the_window_is_in_no_month():
    one = rig(joints=[joint(900)])
    wall = q.expiry_wall([one], months=12, now=NOW)
    assert sum(wall.rows['Deepwater Aquila']) == 0


def test_a_joint_with_no_expiry_is_in_no_month_and_not_expired():
    one = rig(joints=[joint(None)])
    wall = q.expiry_wall([one], months=12, now=NOW)
    assert sum(wall.rows['Deepwater Aquila']) == 0
    assert wall.already['Deepwater Aquila'] == 0


def test_two_rigs_are_counted_into_the_same_month():
    """22 August plus forty days is October, which is where all three land."""
    wall = q.expiry_wall([rig('Aquila', [joint(40)]),
                          rig('Voyager', [joint(40), joint(40)])],
                         months=12, now=NOW)
    assert wall.total_in('Oct 26') == 3
    assert len(wall.rows) == 2


# -- across the fleet ------------------------------------------------------

def test_the_fleet_tally_adds_the_rigs_up():
    fleet = [rig('Aquila', [joint(-5), joint(300)]),
             rig('Voyager', [joint(-5), joint(30)])]
    assert q.fleet_counts(fleet, NOW) == {'expired': 2, 'expiring': 1,
                                          'valid': 1, 'unknown': 0}


def test_the_attention_list_crosses_rigs_worst_first():
    fleet = [rig('Aquila', [joint(50, number='A-soon')]),
             rig('Voyager', [joint(-30, number='V-gone')])]
    listed = q.attention_list(fleet, NOW)
    assert [j.label for _r, j in listed] == ['V-gone', 'A-soon']
    assert listed[0][0].name == 'Voyager'


def test_the_attention_list_can_be_cut_short():
    fleet = [rig(joints=[joint(-n, number=f'J-{n}') for n in range(1, 30)])]
    assert len(q.attention_list(fleet, NOW, limit=10)) == 10


# -- how long a certificate lasts ------------------------------------------

def test_the_certificate_life_is_reported_rather_than_assumed():
    """
    The COS generator writes an expiry exactly a year after the inspection.
    The first real riser read from Merit carried 422 days, so the two do not
    agree and it is worth being able to see which.
    """
    one = rig(joints=[Joint('r', 'A-1', 's', datetime(2025, 6, 11),
                            datetime(2026, 8, 7))])
    assert q.certificate_life([one]) == 422


def test_no_dated_certificates_gives_nothing_rather_than_zero():
    assert q.certificate_life([rig(joints=[joint(None)])]) is None
