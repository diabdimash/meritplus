"""
A certificate cannot be filed against a joint Merit has taken out of service.

Merit keeps a lifecycle state on every riser:

    0 Unknown   1 Preserved   2 In Repair   3 Active   4 Scrapped
    5 Not in Program

and its own roster, which `search_risers` asks for by default, returns
states 3, 1, 2 and 0 -- everything bar scrapped and not in programme. Filing
looks the joint up in that roster, so a scrapped joint has never been
fileable. That part was already right.

What was wrong was what it said. Both "this serial is on another rig" and
"this joint is scrapped" came back as

    No riser 10630165-001-76101 on that site. Check the site is the one
    this joint belongs to.

which sends somebody to check the site, find it correct, and stop. The two
answers want different things done about them, so they are two sentences
now.

Preserved and In Repair stay fileable, which is deliberate and is Merit's
own position: a joint can hold a valid certificate while preserved or being
repaired. See COUNTED_STATES in features/analytics/merit.py.
"""
from datetime import datetime
from pathlib import Path

import pytest

from core.api_client import MeritAPIClient
from features.cos import filing

ACTIVE, PRESERVED, IN_REPAIR, UNKNOWN, SCRAPPED, NOT_IN_PROGRAM = \
    '3', '1', '2', '0', '4', '5'

#: What Merit's default roster answers with, and what it leaves out.
WORKING = {ACTIVE, PRESERVED, IN_REPAIR, UNKNOWN}


class MeritWithStates:
    """
    Merit, honouring the state filter the way the real one does.

    The roster is the whole site; what comes back depends on which states
    were asked for, which is the behaviour the whole question turns on.
    """

    def __init__(self, fleet):
        #: serial -> (joint number, lifecycle state)
        self.fleet = fleet
        self.filed = []
        self.rosters_asked = []

    def risers_on_site(self, site_id, *, every_state=False):
        self.rosters_asked.append(every_state)
        return [{'id': f'r-{serial}', 'serialNumber': serial,
                 'jointNumber': joint}
                for serial, (joint, state) in self.fleet.items()
                if every_state or state in WORKING]

    # The two real methods, running against the roster above.
    find_riser_by_serial = MeritAPIClient.find_riser_by_serial
    why_no_riser = MeritAPIClient.why_no_riser

    def file_library_document(self, file_path, **fields):
        self.filed.append(fields)
        return True, ''


def an_item(serial='S-1'):
    return filing.ToFile(
        name='COS Letter_A.pdf', document=Path('/tmp/a.pdf'), serial=serial,
        certificate_number='1002-TID-003-1063016500176101-26-1',
        issue_date=datetime(2026, 7, 7), expiry_date=datetime(2027, 7, 7))


CHOICES = {'number_source': 'certNum', 'issued_by': 'D', 'is_current': True}


def run(fleet, serial='S-1'):
    merit = MeritWithStates(fleet)
    done = filing.file_all(merit, [an_item(serial)], site_id='site-1',
                           choices=CHOICES)
    return merit, done


# -- what Merit's default roster lets through ----------------------------

@pytest.mark.parametrize('state, name', [
    (ACTIVE, 'Active'),
    (PRESERVED, 'Preserved'),
    (IN_REPAIR, 'In Repair'),
    (UNKNOWN, 'Unknown'),
])
def test_a_joint_in_service_is_filed(state, name):
    """
    Preserved and In Repair included on purpose: Merit counts them, and a
    joint can hold a valid certificate while preserved or being repaired.
    """
    merit, done = run({'S-1': ('TID-003', state)})
    assert done.filed == 1, f'{name} should be fileable'
    assert len(merit.filed) == 1


@pytest.mark.parametrize('state, name', [
    (SCRAPPED, 'Scrapped'),
    (NOT_IN_PROGRAM, 'Not in Program'),
])
def test_a_joint_out_of_service_files_nothing(state, name):
    """The part that was already right, and is what matters most here."""
    merit, done = run({'S-1': ('TID-003', state)})
    assert done.filed == 0
    assert merit.filed == [], f'{name} must reach Merit as no document at all'


# -- and what it says about it -------------------------------------------

def test_a_scrapped_joint_is_named_as_scrapped():
    merit, done = run({'S-1': ('TID-003', SCRAPPED)})
    said = done.outcomes[0].said
    assert 'TID-003' in said
    assert 'scrapped or out of the programme' in said
    assert 'Check the site' not in said, 'the site is not the problem'


def test_a_serial_on_no_rig_still_says_so():
    merit, done = run({'S-9': ('TID-009', ACTIVE)}, serial='S-404')
    said = done.outcomes[0].said
    assert 'No riser S-404 on that site' in said
    assert 'scrapped' not in said


def test_the_two_reasons_are_different_sentences():
    """
    They were one sentence, and the two want opposite things done about
    them: one is the wrong rig, the other is a joint nobody can certify.
    """
    _, scrapped = run({'S-1': ('TID-003', SCRAPPED)})
    _, missing = run({'S-9': ('TID-009', ACTIVE)}, serial='S-404')
    assert scrapped.outcomes[0].said != missing.outcomes[0].said


# -- and what it costs ---------------------------------------------------

def test_the_whole_roster_is_only_fetched_when_something_is_wrong():
    """
    A clean run must not pay for a second roster. Asked once per site, and
    only after a serial has already failed to match.
    """
    merit, done = run({'S-1': ('TID-003', ACTIVE)})
    assert done.filed == 1
    assert True not in merit.rosters_asked, 'no second roster on a clean run'

    merit, done = run({'S-1': ('TID-003', SCRAPPED)})
    assert merit.rosters_asked.count(True) == 1


def test_filing_still_works_against_a_client_that_cannot_explain():
    """
    The reason is an improvement on the message, not a requirement. A stand
    in without it files exactly as before.
    """
    class Older:
        def find_riser_by_serial(self, site_id, serial):
            return None

    done = filing.file_all(Older(), [an_item()], site_id='s', choices=CHOICES)
    assert done.refused == 1
    assert 'No riser S-1 on that site' in done.outcomes[0].said
