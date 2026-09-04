"""
Taking NDT files back off an inspection.

The undo for a campaign filed onto the wrong joints. Two scopes, and the
tests hold them apart, because they are different in kind: removing what this
tool put there is reversible work, and emptying the section can take away a
scan somebody uploaded years ago.

What every test here is really watching is the blast radius. `saveInspection`
takes a whole record and erases what is missing from it, so a removal that is
careless about the rest of the record does far more damage than the file it
was asked to take off.
"""

import copy
import pathlib

import pytest

from datetime import datetime, timedelta
from types import SimpleNamespace

from features.ndt import filing, gather, match, sending, tofile


HELD = {
    'data': {
        'inspection': {
            'id': '5001',
            'inspectionTypeId': '3',
            'notes': 'Diver reported scoring at the box end',
            'components': {
                'mainTube': {
                    'name': 'Main Tube',
                    'condition': {'id': '2'},
                    'notes': 'Light pitting',
                    'subComponents': {
                        'zndt': {
                            'name': 'NDT',
                            'condition': {'id': '3'},
                            'notes': 'Wall loss at 4 o clock',
                            # The shape Merit really answers with, taken
                            # off a live saveInspection: an id of its own,
                            # which is the handle a deletion is asked by.
                            'attachments': [
                                {'originalFilename': 'LAST-YEAR.scn',
                                 'generatedFilename': 'old-1.scn',
                                 'generatedThumbnailFilename': None,
                                 'id': 'id-old-1', 'sizeInBytes': 900},
                                {'originalFilename': 'AMS-001-MW.scn',
                                 'generatedFilename': 'mine-1.scn',
                                 'generatedThumbnailFilename': None,
                                 'id': 'id-mine-1', 'sizeInBytes': 1200},
                                {'originalFilename': 'AMS-001-MW.CSV',
                                 'generatedFilename': 'mine-2.csv',
                                 'generatedThumbnailFilename': None,
                                 'id': 'id-mine-2', 'sizeInBytes': 300},
                            ],
                        },
                        'buoyancy': {'name': 'Buoyancy', 'notes': 'Intact'},
                    },
                },
                'box': {
                    'name': 'Box End',
                    'subComponents': {
                        'zndt': {
                            'name': 'NDT',
                            'attachments': [
                                {'originalFilename': 'BOX-END.scn',
                                 'generatedFilename': 'box-1.scn',
                                 'id': 'id-box-1'},
                            ],
                        },
                    },
                },
            },
        },
    },
}

MINE = ['mine-1.scn', 'mine-2.csv']


@pytest.fixture
def held():
    return copy.deepcopy(HELD)


def ndt_of(record, part='mainTube'):
    return record['components'][part]['subComponents']['zndt']


# --------------------------------------------------------- what would go

def test_names_what_this_tool_filed(held):
    """The screen has to say which files, not how many."""
    going = filing.would_go(held, MINE)
    assert [a['originalFilename'] for a in going] == ['AMS-001-MW.scn',
                                                      'AMS-001-MW.CSV']


def test_names_everything_when_asked_for_everything(held):
    going = filing.would_go(held, None)
    assert [a['originalFilename'] for a in going] == ['LAST-YEAR.scn',
                                                      'AMS-001-MW.scn',
                                                      'AMS-001-MW.CSV']


def test_names_nothing_when_the_files_are_not_there(held):
    assert filing.would_go(held, ['never-uploaded.scn']) == []


def test_asking_does_not_change_the_record(held):
    before = copy.deepcopy(held)
    filing.would_go(held, MINE)
    filing.would_go(held, None)
    assert held == before


# ------------------------------------------------------ the removal itself

def test_takes_off_only_what_was_named(held):
    out = filing.without_attachments(held, MINE)
    left = ndt_of(out)['attachments']
    assert [a['originalFilename'] for a in left] == ['LAST-YEAR.scn']


def test_empties_the_section_when_nothing_is_named(held):
    out = filing.without_attachments(held, None)
    assert ndt_of(out)['attachments'] == []


def test_leaves_the_other_ends_alone(held):
    """
    A scan under the box end was put there by somebody working differently.
    This tool only ever writes to the main tube, so that is the only place it
    is entitled to take anything away from.
    """
    for scope in (MINE, None):
        out = filing.without_attachments(held, scope)
        assert [a['originalFilename'] for a in ndt_of(out, 'box')['attachments']
                ] == ['BOX-END.scn']


def test_keeps_the_rest_of_the_record(held):
    """
    saveInspection erases what is missing, so everything the inspection said
    has to go back with it.
    """
    out = filing.without_attachments(held, MINE)
    assert out['notes'] == 'Diver reported scoring at the box end'
    assert out['components']['mainTube']['condition'] == {'id': '2'}
    assert out['components']['mainTube']['notes'] == 'Light pitting'
    assert (out['components']['mainTube']['subComponents']['buoyancy']
            == {'name': 'Buoyancy', 'notes': 'Intact'})


def test_keeps_what_the_ndt_section_itself_said(held):
    """The condition and the reading are not attachments and do not go."""
    out = filing.without_attachments(held, None)
    assert ndt_of(out)['condition'] == {'id': '3'}
    assert ndt_of(out)['notes'] == 'Wall loss at 4 o clock'


def test_asks_nothing_to_be_uploaded(held):
    """`filesToSave` is what Merit takes as new. A removal adds nothing."""
    assert ndt_of(filing.without_attachments(held, MINE))['filesToSave'] == []


def test_says_it_is_an_update(held):
    assert filing.without_attachments(held, MINE)['action'] == 'update'


def test_does_not_touch_what_merit_gave_us(held):
    """
    The copy is deep. A removal that edited the held record in place would
    quietly change what every other screen thinks is on the inspection.
    """
    before = copy.deepcopy(held)
    filing.without_attachments(held, None)
    assert held == before


def test_survives_an_inspection_with_no_ndt_section():
    bare = {'data': {'inspection': {'id': '9', 'components': {'mainTube': {}}}}}
    out = filing.without_attachments(bare, None)
    assert out['action'] == 'update'


# ------------------------------------------------------------- the sending

class Merit:
    """Enough of Merit to watch what a removal sends it."""

    def __init__(self, save=(True, ''), status=filing.DRAFT, submit=(True, '')):
        self.save, self.status, self.submit = save, status, submit
        self.saved, self.moved = [], []

    def save_inspection(self, payload):
        self.saved.append(payload)
        return self.save

    def get_inspection_detail(self, ident):
        return {'data': {'inspection': {'status': {'id': str(self.status)}}}}

    def change_inspection_status(self, ident, to):
        self.moved.append((ident, to))
        return self.submit


def test_saves_then_submits_for_somebody_else_to_confirm(held):
    """
    A removal is a change to the record like any other and gets the same
    second pair of eyes.
    """
    api = Merit()
    out = sending.take_off(api, held, '5001', MINE)
    assert out.ok
    assert len(api.saved) == 1
    assert api.moved == [('5001', filing.PENDING)]


def test_sends_the_record_with_the_files_gone(held):
    api = Merit()
    sending.take_off(api, held, '5001', MINE)
    sent = ndt_of(api.saved[0])
    assert [a['generatedFilename'] for a in sent['attachments']] == ['old-1.scn']


def test_says_how_many_went(held):
    out = sending.take_off(api := Merit(), held, '5001', MINE)
    assert api.saved
    assert 'took off 2 files' in [s.what for s in out.steps][0]


def test_does_not_submit_an_inspection_merit_refused_to_save(held):
    api = Merit(save=(False, 'Inspection is locked'))
    out = sending.take_off(api, held, '5001', MINE)
    assert not out.ok
    assert out.failed_at.said == 'Inspection is locked'
    assert api.moved == []


def test_leaves_an_already_confirmed_inspection_where_it_is(held):
    """Submitting a confirmed inspection is an invalid transition."""
    api = Merit(status=filing.CONFIRMED)
    out = sending.take_off(api, held, '5001', MINE)
    assert out.ok
    assert api.moved == []


def test_refuses_when_there_is_nothing_to_take_off(held):
    """
    Better a refusal than a save that rewrites the whole record to no
    purpose.
    """
    api = Merit()
    out = sending.take_off(api, held, '5001', ['not-here.scn'])
    assert not out.ok
    assert api.saved == []
    assert 'nothing' in out.failed_at.said


# ------------------------------------------- which joints have anything to
#                                              take off, and whose files

WHOLE = [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]


def placed(names, number='026'):
    joint = gather.gather(names).joints[0]
    return SimpleNamespace(
        joint=joint, placed=True,
        riser=match.Riser(id='r-1', number=number, serial='s', rig='Rig'))


def summary(ident='i-1'):
    return {'id': ident, 'type': {'id': filing.ADHOC}, 'riser': {'id': 'r-1'},
            'dateCreated': (datetime.now() - timedelta(days=1)).timestamp(),
            'status': {'name': 'CONFIRMED'}}


def a_state(**more):
    state = {'shown': [placed(WHOLE)], 'inspections': [summary()],
             'detail': {'i-1': copy.deepcopy(HELD)}}
    state.update(more)
    return state


def test_offers_only_what_this_session_filed():
    """
    The undo somebody asked for: the campaign that went to the wrong joints,
    not the scan that was already on the inspection.
    """
    done = filing.Outcome('AMS-001', 'i-1', stored=list(MINE))
    done.steps.append(filing.Step('filed', True))
    jobs = tofile.to_remove(a_state(filed={'AMS-001': done}), mine_only=True)
    assert [j['names'] for j in jobs] == [['AMS-001-MW.scn', 'AMS-001-MW.CSV']]
    assert jobs[0]['stored'] == MINE


def test_offers_the_whole_section_when_asked():
    """
    What was literally asked for, and a larger thing: it can take away a scan
    somebody uploaded years ago. Offered second, and named file by file.
    """
    jobs = tofile.to_remove(a_state(), mine_only=False)
    assert jobs[0]['names'] == ['LAST-YEAR.scn', 'AMS-001-MW.scn',
                                'AMS-001-MW.CSV']
    assert jobs[0]['stored'] is None


def test_the_narrow_scope_offers_nothing_when_this_session_filed_nothing():
    """Opening the dialog after a fresh start is not an invitation to clear."""
    assert tofile.to_remove(a_state(), mine_only=True) == []


def test_a_run_that_failed_is_not_treated_as_filed():
    """Its files did not land, so there is nothing of ours to take back."""
    bad = filing.Outcome('AMS-001', 'i-1', stored=list(MINE))
    bad.steps.append(filing.Step('filed', False, 'Merit refused'))
    assert tofile.to_remove(a_state(filed={'AMS-001': bad}),
                            mine_only=True) == []


def test_says_nothing_about_an_inspection_that_was_never_read():
    """
    Without the record there is no telling what is on it, and a removal is
    not something to guess at.
    """
    state = a_state()
    state['detail'] = {}
    assert tofile.to_remove(state, mine_only=False) == []


def test_says_nothing_about_an_empty_ndt_section():
    state = a_state()
    (state['detail']['i-1']['data']['inspection']['components']['mainTube']
     ['subComponents']['zndt']['attachments']) = []
    assert tofile.to_remove(state, mine_only=False) == []


# ------------------------------------------------------------ what it says

def test_the_two_empty_scopes_do_not_say_the_same_thing():
    """
    An empty narrow scope means this session has filed nothing here. An empty
    wide one means the inspections are bare. The same words for both would
    leave somebody thinking the wide scope had already been looked at.
    """
    from features.ndt import page
    narrow = page._remove_words([], 0, wide=False)
    whole = page._remove_words([], 0, wide=True)
    assert narrow != whole
    assert 'this session put there' in narrow
    assert 'anything in its NDT section' in whole


def test_says_how_many_and_warns_it_is_one_way():
    from features.ndt import page
    said = page._remove_words([{'names': ['a', 'b']}, {'names': ['c']}], 3,
                              wide=False)
    assert '3 files' in said and '2 inspections' in said
    assert 'cannot be undone' in said


def test_the_scope_is_in_the_same_sentence_as_the_number():
    """
    It used to sit in a line of its own underneath, where it read as a
    heading for the list rather than as a warning about the 264, and somebody
    had to ask whether the wide scope really meant everybody's files.
    """
    from features.ndt import page
    wide = page._remove_words([{'names': ['a']}] * 18, 264, wide=True)
    at = wide.index('264 files')
    assert 'this session did not put there' in wide[at:wide.index('.', at)]
    assert 'all 264 files' in wide

    narrow = page._remove_words([{'names': ['a']}] * 3, 12, wide=False)
    assert 'this session filed, and nothing else' in narrow
    assert 'all ' not in narrow


def test_it_says_what_happens_after_and_where():
    """
    A removal leaves eighteen inspections waiting on somebody. Saying so
    beforehand is the difference between a job half done and a job somebody
    knows to finish.
    """
    from features.ndt import page
    said = page._remove_words([{'names': ['a']}], 1, wide=False)
    assert 'second person has to confirm' in said
    assert 'confirming buttons on this panel' in said


def test_names_every_file_under_its_joint():
    """A count is not enough: these are somebody's files, by name."""
    from features.ndt import page
    out = page._remove_list([{'joint': 'AMS-001', 'inspection': 'i-1',
                              'stored': None,
                              'names': ['A.scn', 'B <2>.csv']}])
    assert 'AMS-001' in out
    assert '<li>A.scn</li>' in out
    assert '&lt;2&gt;' in out          # and escaped on the way in


def test_every_button_the_dialog_draws_is_listened_for():
    """
    A button wired at one end only is a button that does nothing, and this is
    not the screen to find that out on.
    """
    import re
    from features.ndt import page, report
    drawn = set(re.findall(r'data-ndt-(takeoff|widen|narrow|doremove)',
                           pathlib.Path(page.__file__).read_text('utf-8')))
    assert drawn == {'takeoff', 'widen', 'narrow', 'doremove'}
    for name in drawn:
        assert f"ndt_{name}'" in pathlib.Path(
            page.__file__).read_text('utf-8')
        assert f"'{name}'" in report.WIRING


# ------------------------------------------- and somebody has to confirm it

def a_removal(ident='i-1', ok=True):
    done = filing.Outcome('AMS-001', ident)
    done.steps.append(filing.Step('took off 3 files', ok,
                                  '' if ok else 'Merit refused'))
    return done


def test_a_removal_is_offered_for_confirming_like_a_filing():
    """
    It leaves the inspection submitted and waiting exactly as a filing does.
    Dropping it out of the filed pile alone left eighteen inspections sitting
    at "waiting to be confirmed" with nothing on the page offering to confirm
    them, which is worse than not removing at all: the files are gone and the
    record is not signed off.
    """
    assert tofile.awaiting({'removed': {'i-1': a_removal()}}) == ['i-1']


def test_a_removal_merit_refused_is_not_offered():
    assert tofile.awaiting({'removed': {'i-1': a_removal(ok=False)}}) == []


def test_filings_and_removals_are_offered_together_and_once():
    """One inspection filed and then emptied is still one thing to confirm."""
    filed = filing.Outcome('AMS-002', 'i-2')
    filed.steps.append(filing.Step('saved the inspection', True))
    state = {'filed': {'AMS-002': filed},
             'removed': {'i-1': a_removal(), 'i-2': a_removal('i-2')}}
    assert sorted(tofile.awaiting(state)) == ['i-1', 'i-2']


def test_a_confirmed_removal_stops_being_offered():
    """
    Asking Merit to confirm an already confirmed inspection is an invalid
    transition, and it was the filing side's bug before it could be this
    side's.
    """
    done = a_removal()
    state = {'removed': {'i-1': done}}
    done.steps.append(filing.Step('confirmed', True))
    assert tofile.awaiting(state) == []
    assert tofile.confirmed(state) == ['i-1']


def test_the_removal_run_leaves_the_inspection_where_confirming_finds_it():
    """
    The wiring, not just the reading: `remove_from` is what has to put the
    outcome somewhere `awaiting` looks.
    """
    import asyncio

    class Api:
        def __init__(self, auth): pass
        def get_inspection_detail(self, ident): return copy.deepcopy(HELD)

    state = {'filed': {'AMS-001': filing.Outcome('AMS-001', 'i-1')},
             'detail': {'i-1': copy.deepcopy(HELD)}}
    was_api, was_auth = tofile.MeritAPIClient, tofile.session.get_auth
    was_off = sending.take_off
    tofile.MeritAPIClient = Api
    tofile.session.get_auth = lambda: None
    sending.take_off = lambda api, held, ident, stored: a_removal(ident)
    try:
        got = asyncio.run(tofile.remove_from(
            state, [{'joint': 'AMS-001', 'inspection': 'i-1',
                     'stored': MINE, 'names': ['a', 'b', 'c']}]))
    finally:
        tofile.MeritAPIClient, tofile.session.get_auth = was_api, was_auth
        sending.take_off = was_off

    assert [d.ok for d in got] == [True]
    assert 'AMS-001' not in state['filed'], 'it can be sent again'
    assert tofile.awaiting(state) == ['i-1'], 'and it wants confirming'
    assert 'i-1' not in state['detail'], 'what was on it is stale now'


# ------------------------------------- and Merit is asked to delete them

def test_the_files_are_asked_to_be_deleted_by_id(held):
    """
    Merit's own screen says two things when somebody removes an attachment:
    it drops the entry out of the component's list, and it puts the
    attachment's id in `attachmentsToDelete` at the top of the record. Only
    the second one deletes anything. Doing the first alone leaves the file in
    Merit with nothing pointing at it, which is not what "remove" means.
    """
    out = filing.without_attachments(held, MINE)
    assert out['attachmentsToDelete'] == ['id-mine-1', 'id-mine-2']


def test_clearing_the_section_asks_for_all_of_them(held):
    out = filing.without_attachments(held, None)
    assert out['attachmentsToDelete'] == ['id-old-1', 'id-mine-1',
                                          'id-mine-2']


def test_it_never_asks_to_delete_what_it_is_keeping(held):
    """
    The one that stays has to stay. An id swept in here would delete a file
    the inspection still lists, which is the worst outcome available.
    """
    out = filing.without_attachments(held, MINE)
    assert 'id-old-1' not in out['attachmentsToDelete']
    assert 'id-box-1' not in out['attachmentsToDelete'], 'nor the box end'


def test_a_deletion_somebody_else_asked_for_is_left_alone(held):
    """
    It would have come off the record we were handed. Dropping it would
    quietly undo their work on the way past.
    """
    held['data']['inspection']['attachmentsToDelete'] = ['id-theirs']
    out = filing.without_attachments(held, MINE)
    assert out['attachmentsToDelete'] == ['id-theirs', 'id-mine-1',
                                          'id-mine-2']


def test_an_attachment_with_no_id_still_comes_off_the_list(held):
    """
    It cannot be asked for by id, so it is not claimed to be deleted. It does
    stop being shown, which is the part that can be done.
    """
    ndt_of(held['data']['inspection'])['attachments'].append(
        {'originalFilename': 'ODD.scn', 'generatedFilename': 'odd-1.scn'})
    out = filing.without_attachments(held, ['odd-1.scn'])
    assert 'odd-1.scn' not in [a['generatedFilename']
                               for a in ndt_of(out)['attachments']]
    assert out.get('attachmentsToDelete') is None


def test_nothing_is_asked_for_when_nothing_goes(held):
    """A record that gains an empty delete list is a record that changed."""
    out = filing.without_attachments(held, ['not-here.scn'])
    assert 'attachmentsToDelete' not in out


def test_filing_does_not_ask_for_any_deletion(held):
    """Adding a file is not the moment to be deleting one."""
    added = filing.with_attachments(held, [filing.attachment(
        'AMS-001-BR.scn', 'fresh-1.scn', 40)])
    assert 'attachmentsToDelete' not in added


# ------------------------------------------------ and it can be aimed

def a_campaign(**more):
    """Three joints, each on an inspection that holds NDT files."""
    from datetime import datetime, timedelta
    from features.ndt import gather, match
    shown, inspections, detail = [], [], {}
    for n, ident in (('001', 'i-1'), ('002', 'i-2'), ('003', 'i-3')):
        names = [f'AMS-{n}-{w}.{e}'
                 for w in gather.OWED for e in ('scn', 'csv')]
        joint = gather.gather(names).joints[0]
        shown.append(SimpleNamespace(
            joint=joint, placed=True,
            riser=match.Riser(id=f'r-{n}', number=n, serial='s', rig='Rig')))
        inspections.append({
            'id': ident, 'type': {'id': filing.ADHOC},
            'riser': {'id': f'r-{n}'},
            'dateCreated': (datetime.now() - timedelta(days=1)).timestamp(),
            'status': {'name': 'CONFIRMED'}})
        detail[ident] = copy.deepcopy(HELD)
    state = {'shown': shown, 'inspections': inspections, 'detail': detail}
    state.update(more)
    return state


def test_a_removal_is_aimed_at_the_ticked_joints():
    """
    The whole point of a first live run: take the files off one joint and
    look at what happened before trusting it with eighteen.
    """
    jobs = tofile.to_remove(a_campaign(ticked={'AMS-002'}), mine_only=False)
    assert [one['joint'] for one in jobs] == ['AMS-002']


def test_several_ticked_joints_are_all_covered():
    jobs = tofile.to_remove(a_campaign(ticked={'AMS-001', 'AMS-003'}),
                            mine_only=False)
    assert [one['joint'] for one in jobs] == ['AMS-001', 'AMS-003']


def test_nothing_ticked_still_covers_the_campaign():
    """The clear-out case, which is what the wide scope is for."""
    jobs = tofile.to_remove(a_campaign(), mine_only=False)
    assert [one['joint'] for one in jobs] == ['AMS-001', 'AMS-002', 'AMS-003']


def test_the_dialog_says_which_of_the_two_it_is():
    """
    Eighteen joints and one joint look much the same at a glance when the
    list scrolls, so it is said above the list rather than left to be worked
    out from it.
    """
    from features.ndt import page
    assert '1 joint you have ticked' in page._remove_aim(1)
    assert '3 joints you have ticked' in page._remove_aim(3)
    assert 'every joint here' in page._remove_aim(0)


# ------------------------------- what is on an inspection after a filing

def test_a_filed_inspection_is_read_again_rather_than_remembered_wrong():
    """
    The row said "NDT empty" about an inspection a file had just gone onto,
    and the removal tool reading the same stale copy could not see the files
    it had itself just put there -- so the undo did not offer the joint it
    was written for.

    Both were one cache: what was read before the filing, kept after it.
    """
    import asyncio
    from features.ndt import carry, sending as sending_mod

    run = carry.Run('tok', 'AMS-001', 'i-1', ['a.scn'])
    run.stored = {'a.scn': 'stored-1.scn'}

    class Api:
        def __init__(self, auth): pass
        def get_inspection_detail(self, ident): return copy.deepcopy(HELD)

    state = {'detail': {'i-1': copy.deepcopy(HELD)},
             'ready': {'AMS-001': SimpleNamespace(
                 joint_id='AMS-001', inspection_id='i-1',
                 files=[('a.scn', 'AMS-001-MW.scn')])},
             'sizes': {'a.scn': 10}}

    was_get, was_api = carry.carrier.get, tofile.MeritAPIClient
    was_close, was_auth = carry.carrier.close, tofile.session.get_auth
    was_finish = sending_mod.finish
    good = filing.Outcome('AMS-001', 'i-1', stored=['stored-1.scn'])
    good.steps.append(filing.Step('saved the inspection', True))
    carry.carrier.get = lambda t: run
    carry.carrier.close = lambda t: None
    tofile.MeritAPIClient = Api
    tofile.session.get_auth = lambda: None
    sending_mod.finish = lambda api, held, r, ready, sizes: good
    try:
        out = asyncio.run(tofile.write_record(state, 'tok'))
    finally:
        carry.carrier.get, carry.carrier.close = was_get, was_close
        tofile.MeritAPIClient, tofile.session.get_auth = was_api, was_auth
        sending_mod.finish = was_finish

    assert out.ok
    assert 'i-1' not in state['detail'], 'what was on it is stale now'
    assert not tofile.read_yet(state, 'i-1'), 'so the rows look again'


def test_a_filing_merit_refused_keeps_what_was_read():
    """Nothing changed on Merit, so nothing is stale. Re-reading it would be
    one more call for the same answer."""
    import asyncio
    from features.ndt import carry, sending as sending_mod

    run = carry.Run('tok', 'AMS-001', 'i-1', ['a.scn'])
    run.stored = {'a.scn': 'stored-1.scn'}
    state = {'detail': {'i-1': copy.deepcopy(HELD)},
             'ready': {'AMS-001': SimpleNamespace(
                 joint_id='AMS-001', inspection_id='i-1',
                 files=[('a.scn', 'AMS-001-MW.scn')])}}

    bad = filing.Outcome('AMS-001', 'i-1')
    bad.steps.append(filing.Step('saved the inspection', False, 'refused'))
    was = (carry.carrier.get, carry.carrier.close, tofile.MeritAPIClient,
           tofile.session.get_auth, sending_mod.finish)
    carry.carrier.get = lambda t: run
    carry.carrier.close = lambda t: None
    tofile.MeritAPIClient = lambda auth: SimpleNamespace(
        get_inspection_detail=lambda i: copy.deepcopy(HELD))
    tofile.session.get_auth = lambda: None
    sending_mod.finish = lambda *a, **k: bad
    try:
        asyncio.run(tofile.write_record(state, 'tok'))
    finally:
        (carry.carrier.get, carry.carrier.close, tofile.MeritAPIClient,
         tofile.session.get_auth, sending_mod.finish) = was

    assert 'i-1' in state['detail']


# ------------------------------------------ the end of a run waits

def _quiet_page():
    """page with its drawing and reading stubbed, restored by the caller."""
    from features.ndt import page
    was = (page._draw, page._draw_filing, page._read_them)
    drew = []
    page._draw = lambda st: drew.append('draw')
    page._draw_filing = lambda st: drew.append('filing')
    page._read_them = lambda st, **k: drew.append('read')
    return page, was, drew


def test_the_end_of_a_run_waits_for_the_record_being_written():
    """
    The browser says "all done" the instant its last byte lands; the record
    is written here for some seconds after. Drawn at the browser's word, the
    panel said "Nothing was sent" over a joint that was being filed.
    """
    import asyncio
    page, was, drew = _quiet_page()
    try:
        async def run():
            state = {'filed': {}, 'writing': set(), 'running': {'at': 40}}

            async def writing():
                await asyncio.sleep(0.01)
                good = filing.Outcome('AMS-001', 'i-1')
                good.steps.append(filing.Step('saved the inspection', True))
                state['filed']['AMS-001'] = good

            task = asyncio.create_task(writing())
            state['writing'].add(task)
            await page._finish_run(state, {}, stopped=False)
            return state

        state = asyncio.run(run())
    finally:
        page._draw, page._draw_filing, page._read_them = was
    assert state['file_note'].startswith('1 joint filed and submitted')
    assert state['busy'] == '' and state['running'] is None
    assert drew == ['filing', 'draw', 'read'], 'said it was writing, then drew'


def test_the_end_of_a_run_says_it_is_writing_while_it_waits():
    import asyncio
    page, was, drew = _quiet_page()
    lines = []
    try:
        async def run():
            state = {'filed': {}, 'writing': set(), 'running': {'at': 40}}
            gate = asyncio.Event()

            async def writing():
                await gate.wait()

            state['writing'].add(asyncio.create_task(writing()))
            finish = asyncio.create_task(
                page._finish_run(state, {}, stopped=False))
            await asyncio.sleep(0)
            lines.append(dict(state['running'] or {}))
            gate.set()
            await finish

        asyncio.run(run())
    finally:
        page._draw, page._draw_filing, page._read_them = was
    assert lines[0]['said'].startswith('Files are up. Writing the last')
    assert lines[0]['at'] == 100


def test_a_run_with_nothing_left_to_write_ends_at_once():
    import asyncio
    page, was, drew = _quiet_page()
    try:
        state = {'filed': {}, 'writing': set(), 'running': {'at': 100}}
        asyncio.run(page._finish_run(state, {'joints': 2, 'files': 9},
                                     stopped=True))
    finally:
        page._draw, page._draw_filing, page._read_them = was
    assert state['file_note'].startswith('Stopped after 2 joints and 9 files')
    assert drew == ['draw', 'read']


def test_a_record_write_that_failed_does_not_hold_the_run_open():
    """The wait is for the write to end, whichever way it ends."""
    import asyncio
    page, was, drew = _quiet_page()
    try:
        async def run():
            state = {'filed': {}, 'writing': set(), 'running': {}}

            async def breaking():
                raise RuntimeError('Merit hung up')

            state['writing'].add(asyncio.create_task(breaking()))
            await page._finish_run(state, {}, stopped=False)
            return state

        state = asyncio.run(run())
    finally:
        page._draw, page._draw_filing, page._read_them = was
    assert state['busy'] == ''
    assert state['file_note'] == 'Nothing was sent.'


def test_a_row_patch_that_cannot_land_is_said_in_the_log(caplog):
    """
    Swallowed, a patch that never landed looked exactly like a joint that
    was never filed.
    """
    import logging
    from features.ndt import page
    was = page.ui.run_javascript

    def refuse(_js):
        raise RuntimeError('no client')

    page.ui.run_javascript = refuse
    try:
        done = filing.Outcome('AMS-001', 'i-1')
        done.steps.append(filing.Step('saved the inspection', True))
        with caplog.at_level(logging.WARNING, logger='RiserSuite'):
            page._patch_row({}, 'AMS-001', done)
    finally:
        page.ui.run_javascript = was
    assert any('Could not patch the row for AMS-001' in r.getMessage()
               for r in caplog.records)
