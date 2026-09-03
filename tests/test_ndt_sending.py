"""
Running a joint's scans up to Merit.

The failures worth testing here are the quiet ones: a save that goes ahead
after an upload failed, a run that reports itself done when a step did not,
and the second sign-in turning out to be the first person again.
"""

import pytest

from features.ndt import carry, filing, gather, sending


class FakeApi:
    """Merit, as much of it as sending.py touches."""

    def __init__(self, save=(True, ''), status=(True, ''), after=filing.DRAFT):
        self.save_answer = save
        self.status_answer = status
        #: What Merit is holding the inspection at once the save is done.
        self.after = after
        self.saved = []
        self.statuses = []

    def get_inspection_detail(self, ident):
        return {'inspection': {'id': ident, 'status': {'id': self.after}}}

    def save_inspection(self, payload):
        self.saved.append(payload)
        return self.save_answer

    def change_inspection_status(self, ident, status, notify='-1'):
        self.statuses.append((ident, status))
        return self.status_answer


INSPECTION = {'inspection': {'id': 'i-1', 'components': {}}}


def ready(names, ident='i-1'):
    joint = gather.gather(names).joints[0]
    return filing.to_file(joint, ident)


def run_for(ready, short=0):
    """
    A carrier run as it stands once the browser has posted its files.

    `short` leaves that many of them unsent, which is what a run that broke
    part way through looks like from here.
    """
    run = carry.carrier.open(ready.joint_id, ready.inspection_id,
                             [p for p, _n in ready.files])
    for n, (path, _name) in enumerate(ready.files):
        if n >= len(ready.files) - short:
            break
        run.took(path, f'stored-{n + 1}', 4096)
    return run


# -- the happy path, and what it leaves behind -----------------------------

def test_a_joint_is_written_and_stops_at_pending():
    """
    Confirming is somebody else's to do. A tool that does both halves has not
    recorded a second opinion; it has recorded one person pressing a button
    twice.
    """
    api = FakeApi()
    want = ready(['AMS-001-MW.scn', 'AMS-001-MW.csv'])
    out = sending.finish(api, INSPECTION, run_for(want), want)
    assert out.ok
    assert api.statuses == [('i-1', filing.PENDING)]
    assert [s.what for s in out.steps] == [
        'uploaded 2 files', 'saved the inspection', 'saved as a draft',
        'submitted for confirming']


def test_what_was_saved_carries_the_names_merit_gave():
    """
    The bytes went browser to Merit without stopping here. What this module
    ever had of them is the name each was stored under.
    """
    api = FakeApi()
    want = ready(['AMS-001-MW.scn'])
    sending.finish(api, INSPECTION, run_for(want), want)
    ndt = api.saved[0]['components']['mainTube']['subComponents']['zndt']
    assert [a['generatedFilename'] for a in ndt['attachments']] == ['stored-1']
    assert [a['originalFilename'] for a in ndt['attachments']]         == ['AMS-001-MW.scn']


def test_the_size_read_at_the_drop_is_preferred():
    """
    The drop measured the file; the upload counted what happened to arrive.
    If the two disagree the drop is the honest one, and Merit shows this.
    """
    api = FakeApi()
    want = ready(['AMS-001-MW.scn'])
    sending.finish(api, INSPECTION, run_for(want), want,
                   sizes={'AMS-001-MW.scn': 1460714})
    ndt = api.saved[0]['components']['mainTube']['subComponents']['zndt']
    assert ndt['attachments'][0]['sizeInBytes'] == 1460714


# -- nothing is written on a half-finished upload --------------------------

def test_a_file_that_never_arrived_stops_the_write():
    """
    A half-filed inspection that reports itself as filed is the failure that
    costs a return trip offshore. Better to leave a few unreferenced uploads
    on Merit than to record a joint as done when half its evidence is missing.
    """
    api = FakeApi()
    want = ready(['AMS-001-MW.scn', 'AMS-001-MW.csv'])
    out = sending.finish(api, INSPECTION, run_for(want, short=1), want)
    assert not out.ok
    assert api.saved == [], 'nothing should have been written'
    assert api.statuses == []
    assert 'AMS-001-MW.csv' in out.failed_at.said


def test_which_files_are_missing_is_said_not_just_how_many():
    api = FakeApi()
    want = ready([f'AMS-001-{w}.scn' for w in ('MW', 'BR', 'CK', 'KL')])
    out = sending.finish(api, INSPECTION, run_for(want, short=4), want)
    assert '4 did not get there' in out.failed_at.said
    assert 'and others' in out.failed_at.said


def test_a_joint_with_no_files_is_not_a_silent_success():
    api = FakeApi()
    bare = filing.Ready(joint_id='AMS-001', inspection_id='i-1')
    out = sending.finish(api, INSPECTION, run_for(bare), bare)
    assert not out.ok
    assert api.saved == []


def test_a_refused_save_is_not_submitted():
    api = FakeApi(save=(False, 'no permission'))
    want = ready(['AMS-001-MW.scn'])
    out = sending.finish(api, INSPECTION, run_for(want), want)
    assert not out.ok
    assert api.statuses == [], 'it must not submit what was not saved'
    assert out.failed_at.said == 'no permission'


def test_a_refused_submit_is_reported_but_the_save_stands():
    api = FakeApi(status=(False, 'not yours'))
    want = ready(['AMS-001-MW.scn'])
    out = sending.finish(api, INSPECTION, run_for(want), want)
    assert not out.ok
    assert api.saved, 'the files are on the inspection either way'
    assert out.failed_at.what == 'submitted for confirming'


# -- the second person -----------------------------------------------------

def test_the_person_who_filed_them_cannot_confirm_them():
    """
    The whole purpose of the step is one person's word confirmed by another.
    Letting the same sign-in through would leave a record saying two people
    agreed when one did, which is worse than having no second step at all.
    """
    with pytest.raises(sending.NotASecondPerson) as raised:
        sending.confirm_as(['i-1'], 'sam@example.com', 'pw',
                           filed_by='Sam@Example.com ')
    assert 'different person' in str(raised.value)


def test_an_empty_sign_in_is_refused_before_anything_is_tried():
    for who, secret in (('', 'pw'), ('sam@example.com', '')):
        with pytest.raises(sending.NotASecondPerson):
            sending.confirm_as(['i-1'], who, secret)


def test_a_refused_sign_in_says_so_and_confirms_nothing(monkeypatch):
    tried = []

    class NoLogin:
        def login(self, *_a, **_k):
            tried.append('login')
            return False

        def logout(self):
            tried.append('logout')

    monkeypatch.setattr(sending, 'AuthManager', NoLogin)
    with pytest.raises(sending.NotASecondPerson):
        sending.confirm_as(['i-1'], 'ann@example.com', 'pw',
                           filed_by='sam@example.com')
    # The session is closed even on the way out through an exception.
    assert tried == ['login', 'logout']


def test_each_inspection_is_answered_for_on_its_own(monkeypatch):
    """
    A run of twenty can fail on the third, and somebody has to know which.
    """
    class Ok:
        def login(self, *_a, **_k):
            return True

        def logout(self):
            pass

    answers = {'i-1': (True, ''), 'i-2': (False, 'already confirmed')}

    class Api:
        def __init__(self, _auth):
            pass

        def change_inspection_status(self, ident, _status, notify='-1'):
            return answers[ident]

    monkeypatch.setattr(sending, 'AuthManager', Ok)
    import core.api_client as client
    monkeypatch.setattr(client, 'MeritAPIClient', Api)
    got = sending.confirm_as(['i-1', 'i-2'], 'ann@example.com', 'pw',
                             filed_by='sam@example.com')
    assert got == [('i-1', True, ''), ('i-2', False, 'already confirmed')]


def test_the_password_is_not_kept_anywhere_afterwards(monkeypatch):
    """
    It reaches AuthManager and goes no further. Nothing below that line holds
    it, and the only thing said out loud about the sign-in is the address.
    """
    seen = {}

    class Ok:
        def login(self, email, password, remember=False):
            seen['email'] = email
            seen['password'] = password
            return True

        def logout(self):
            seen['closed'] = True

    class Api:
        def __init__(self, _auth):
            pass

        def change_inspection_status(self, ident, _s, notify='-1'):
            return True, ''

    monkeypatch.setattr(sending, 'AuthManager', Ok)
    import core.api_client as client
    monkeypatch.setattr(client, 'MeritAPIClient', Api)
    out = sending.confirm_as(['i-1'], 'ann@example.com', 'hunter2',
                             filed_by='sam@example.com')
    assert seen['closed'] is True
    # Whatever comes back describes inspections, not the person who signed in.
    assert 'hunter2' not in repr(out)


# -- the transition is read off the record, not decided in advance ---------

def test_where_merit_left_it_is_read_rather_than_assumed():
    """
    The first live run failed here with three 500s and no reason. The
    transition was decided in advance instead of read off the record, and an
    inspection that is not a draft cannot be moved to pending: asking anyway
    is a refusal that explains nothing.
    """
    api = FakeApi(after=filing.PENDING)
    want = ready(['AMS-001-MW.scn'])
    out = sending.finish(api, INSPECTION, run_for(want), want)
    assert out.ok
    assert api.statuses == [], 'it must not ask for a move it cannot make'
    assert 'already waiting to be confirmed' in [s.what for s in out.steps]


def test_an_inspection_merit_left_confirmed_is_left_alone():
    api = FakeApi(after=filing.CONFIRMED)
    want = ready(['AMS-001-MW.scn'])
    out = sending.finish(api, INSPECTION, run_for(want), want)
    assert out.ok
    assert api.statuses == []
    assert any('confirmed' in s.what for s in out.steps)


def test_a_draft_is_submitted():
    api = FakeApi(after=filing.DRAFT)
    want = ready(['AMS-001-MW.scn'])
    sending.finish(api, INSPECTION, run_for(want), want)
    assert api.statuses == [('i-1', filing.PENDING)]


def test_a_status_that_cannot_be_read_is_still_tried():
    """
    Merit not answering the read is no reason to leave a saved inspection as
    a draft nobody will look at. It is tried, and the refusal is reported.
    """
    class Quiet(FakeApi):
        def get_inspection_detail(self, ident):
            return None

    api = Quiet()
    want = ready(['AMS-001-MW.scn'])
    sending.finish(api, INSPECTION, run_for(want), want)
    assert api.statuses == [('i-1', filing.PENDING)]


def test_confirming_under_this_sign_in_answers_for_each_one():
    """
    The second-person rule is about the record, not about who is at the
    machine. When the approver is the person already here, saying so is
    better than sending them to Merit to do the same thing by hand.
    """
    api = FakeApi()
    got = sending.confirm_now(api, ['i-1', 'i-2'])
    assert api.statuses == [('i-1', filing.CONFIRMED),
                            ('i-2', filing.CONFIRMED)]
    assert got == [('i-1', True, ''), ('i-2', True, '')]


def test_a_refusal_is_reported_per_inspection():
    api = FakeApi(status=(False, 'not yours to confirm'))
    got = sending.confirm_now(api, ['i-1'])
    assert got == [('i-1', False, 'not yours to confirm')]
