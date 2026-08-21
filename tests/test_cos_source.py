"""
Reading a rig from Merit, without reading all of it.

The roster and the inspection dates are one request each however many joints a
rig has. The buoyancy is one request per joint, and that is the whole cost of
filling a sheet: every joint on the rig was read that way, so filling four rows
on a rig of two hundred made two hundred requests and used four of them.
"""

import datetime

import pytest

from features.cos import source
from features.cos.source import Roster

RISERS = [
    {'id': 'r-1', 'serialNumber': '20091483-10450', 'jointNumber': 'LGS-045'},
    {'id': 'r-2', 'serialNumber': '20091484-10471', 'jointNumber': 'LGS-066'},
    {'id': 'r-3', 'serialNumber': '20091484-10478', 'jointNumber': 'LGS-073'},
    {'id': 'r-4', 'serialNumber': '20091483-10463', 'jointNumber': 'LGS-097'},
]
# A rig of two hundred, which is the case this is about.
RISERS += [{'id': f'r-{n}', 'serialNumber': f'9000{n:04d}-00000',
            'jointNumber': f'X-{n}'} for n in range(10, 206)]


class FakeApi:
    """Counts what Merit was actually asked for."""

    def __init__(self):
        self.detail_calls = []

    def search_risers(self, site_ids, count=500):
        return list(RISERS)

    def search_inspections(self, site_ids, count=300):
        return {'data': {'inspections': [
            {'riser': {'id': 'r-1'}, 'dateCreated': 1786000000},
        ]}}

    def get_riser_info(self, riser_id):
        self.detail_calls.append(riser_id)
        return {'buoyancy': 1, 'waterDepth': 4000}


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    monkeypatch.setattr(source, 'MeritAPIClient', lambda auth: fake)
    return fake


def test_only_the_joints_asked_about_are_read(api):
    """Four serials, four detail requests, not two hundred."""
    source.gather(None, 'site-1', wanted=['20091483-10450', '20091484-10471'])
    assert sorted(api.detail_calls) == ['r-1', 'r-2']


def test_a_joint_number_asks_for_the_same_joint(api):
    source.gather(None, 'site-1', wanted=['LGS-073'])
    assert api.detail_calls == ['r-3']


def test_punctuation_does_not_change_what_is_asked_for(api):
    """A serial out of a certificate number has lost its dashes."""
    source.gather(None, 'site-1', wanted=['2009148310450'])
    assert api.detail_calls == ['r-1']


def test_asking_for_nothing_reads_nothing(api):
    source.gather(None, 'site-1', wanted=[])
    assert api.detail_calls == []


def test_asking_for_a_joint_that_is_not_there_reads_nothing(api):
    source.gather(None, 'site-1', wanted=['NOT-ON-THIS-RIG'])
    assert api.detail_calls == []


def test_leaving_it_out_still_reads_the_whole_rig(api):
    """What a caller wanting everything gets, and what this used to always do."""
    source.gather(None, 'site-1')
    assert len(api.detail_calls) == len(RISERS)


# -- what is indexed is not what is read -----------------------------------

def test_every_joint_is_still_findable(api):
    """
    Indexing costs nothing: the roster came back in one request either way.
    A sheet naming a joint this was not told about still finds it.
    """
    roster = source.gather(None, 'site-1', wanted=['20091483-10450'])
    assert roster.find(serial='20091484-10478') is not None


def test_a_joint_that_was_read_carries_its_buoyancy(api):
    roster = source.gather(None, 'site-1', wanted=['20091483-10450'])
    facts = roster.find(serial='20091483-10450')
    assert facts.has_buoyancy is True
    assert facts.water_depth == 4000


def test_a_joint_that_was_not_read_carries_none(api):
    """
    Which is why the fill asks for the joints it is about. Left blank, the
    rating column stays empty and the row says so rather than inventing one.
    """
    roster = source.gather(None, 'site-1', wanted=['20091483-10450'])
    facts = roster.find(serial='20091484-10478')
    assert facts.has_buoyancy is None


def test_the_inspection_date_comes_from_the_one_request_that_covers_the_rig(api):
    roster = source.gather(None, 'site-1', wanted=['20091483-10450'])
    assert isinstance(roster.find(serial='20091483-10450').last_inspection,
                      datetime.datetime)


# -- progress --------------------------------------------------------------

def test_progress_counts_what_is_being_read_not_the_whole_rig(api):
    """
    "Reading joint 1 of 200" while reading four is a lie about how long this
    is going to take.
    """
    seen = []
    source.gather(None, 'site-1', wanted=['20091483-10450', 'LGS-066'],
                  progress=lambda done, total, message: seen.append((done, total)))
    assert seen == [(1, 2), (2, 2)]


def test_a_rig_with_no_risers_is_not_an_error(monkeypatch):
    class Empty(FakeApi):
        def search_risers(self, site_ids, count=500):
            return []

    monkeypatch.setattr(source, 'MeritAPIClient', lambda auth: Empty())
    roster = source.gather(None, 'site-1', wanted=['anything'])
    assert len(roster) == 0
