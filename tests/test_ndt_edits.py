"""
The corrections a person makes to what the parser decided.

The parser is right about most of eight hundred files and wrong about a few.
The few are the ones that cost money: a joint called unfinished because one
name could not be read is a return trip offshore.
"""

from features.ndt import edits as ed
from features.ndt import gather, match


def four(joint='TO-DDS3-005'):
    return [f'{joint}-{w}.{ext}'
            for w in gather.OWED for ext in ('scn', 'csv')]


# -- rescuing a file the parser could not read ----------------------------

def test_a_file_placed_by_hand_completes_its_joint():
    """The whole reason the edit layer exists."""
    files = four()[:-1] + ['mystery-file.csv']       # KL export unreadable
    assert not gather.gather(files).joints[0].complete

    fix = ed.Edits(joint={'mystery-file.csv': 'TO-DDS3-005'},
                   what={'mystery-file.csv': 'KL'})
    got = gather.gather(files, fix)
    assert got.joints[0].complete


def test_a_practice_word_in_a_real_name_can_be_kept():
    files = ['TO-DDS3-LATEST-005-MW.scn']
    assert gather.gather(files).review
    fix = ed.Edits(kept={'TO-DDS3-LATEST-005-MW.scn'})
    got = gather.gather(files, fix)
    assert not got.review and got.joints


def test_a_scan_named_cal_by_mistake_can_be_rescued():
    """Placed by hand it is evidence, not a calibration run."""
    files = ['TO-DDS3-005-CAL-MW.scn']
    assert gather.gather(files).calibrations
    fix = ed.Edits(joint={'TO-DDS3-005-CAL-MW.scn': 'TO-DDS3-005'},
                   what={'TO-DDS3-005-CAL-MW.scn': 'MW'})
    got = gather.gather(files, fix)
    assert not got.calibrations
    assert got.joints[0].pieces['MW'].scan == 'TO-DDS3-005-CAL-MW.scn'


def test_a_file_can_be_moved_to_another_joint():
    files = four('TO-DDS3-005')
    fix = ed.Edits(joint={'TO-DDS3-005-KL.scn': 'TO-DDS3-006'})
    got = gather.gather(files, fix)
    assert {j.id for j in got.joints} == {'TO-DDS3-005', 'TO-DDS3-006'}


def test_a_file_can_be_retyped():
    fix = ed.Edits(what={'TO-DDS3-005-MW.scn': 'BR'})
    got = gather.gather(['TO-DDS3-005-MW.scn'], fix)
    assert 'BR' in got.joints[0].pieces and 'MW' not in got.joints[0].pieces


def test_a_weld_can_be_placed():
    fix = ed.Edits(what={'TO-DDS3-005-GW.scn': 'GW'},
                   where={'TO-DDS3-005-GW.scn': 'PIN'})
    got = gather.gather(['TO-DDS3-005-GW.scn'], fix)
    assert got.joints[0].welds[0].component == 'pin'


# -- leaving a file out on purpose ----------------------------------------

def test_a_dropped_file_is_counted_nowhere():
    files = four() + ['rubbish.scn']
    fix = ed.Edits(dropped={'rubbish.scn'})
    got = gather.gather(files, fix)
    assert not got.review
    assert got.joints[0].complete


def test_dropping_on_purpose_is_not_a_file_lost():
    """
    The accounting must still balance. A file left out because somebody said
    to is a different thing from a file that went missing, and the difference
    has to survive in the numbers or the guarantee is worthless.
    """
    files = four() + ['rubbish.scn']
    got = gather.gather(files, ed.Edits(dropped={'rubbish.scn'}))
    ok, out = got.accounted
    assert ok, f'{out} out of {got.seen}'
    assert got.dropped == 1


def test_half_a_correction_asks_for_the_other_half():
    """Told which joint but not which tube: shown, not quietly miscounted."""
    fix = ed.Edits(joint={'mystery.scn': 'TO-DDS3-005'})
    got = gather.gather(['mystery.scn'], fix)
    assert got.review and 'needs a joint and a type' in got.review[0].why


# -- corrections are decisions, not mutations -----------------------------

def test_corrections_survive_the_same_folder_being_read_again():
    files = four()[:-1] + ['mystery-file.csv']
    fix = ed.Edits(joint={'mystery-file.csv': 'TO-DDS3-005'},
                   what={'mystery-file.csv': 'KL'})
    first = gather.gather(files, fix)
    second = gather.gather(list(reversed(files)), fix)
    assert first.joints[0].complete and second.joints[0].complete


def test_a_correction_can_be_undone():
    files = four()[:-1] + ['mystery-file.csv']
    fix = ed.Edits(joint={'mystery-file.csv': 'TO-DDS3-005'},
                   what={'mystery-file.csv': 'KL'})
    assert gather.gather(files, fix).joints[0].complete
    fix.clear('mystery-file.csv')
    assert not gather.gather(files, fix).joints[0].complete


def test_no_edits_changes_nothing():
    files = four()
    assert (gather.gather(files).summary()
            == gather.gather(files, ed.Edits()).summary())


def test_edits_know_how_many_they_are():
    fix = ed.Edits(joint={'a.scn': 'X'}, what={'a.scn': 'MW'},
                   dropped={'b.scn'}, riser={'X': 'r-1'})
    assert fix.count == 3            # two files touched, one riser chosen
    assert bool(fix)
    assert not bool(ed.Edits())


# -- choosing the joint on the rig ----------------------------------------

def test_a_person_can_settle_an_ambiguous_match():
    two = [{'id': 'r-a', 'jointNumber': '005', 'serialNumber': 'aaa'},
           {'id': 'r-b', 'jointNumber': '005', 'serialNumber': 'bbb'}]
    got = gather.gather(four())
    found = match.resolve(got.joints, two)
    assert found[0].ambiguous

    settled = match.resolve(got.joints, two, ed.Edits(riser={'TO-DDS3-005': 'r-b'}))
    assert settled[0].placed and settled[0].riser.id == 'r-b'
    assert 'chosen' in settled[0].how


def test_a_person_can_place_a_joint_the_roster_missed():
    rig = [{'id': 'r-9', 'jointNumber': '009', 'serialNumber': 'xxx'}]
    got = gather.gather(four('TO-DDS3-999'))
    assert not match.resolve(got.joints, rig)[0].placed
    settled = match.resolve(got.joints, rig, ed.Edits(riser={'TO-DDS3-999': 'r-9'}))
    assert settled[0].placed and settled[0].riser.id == 'r-9'


# -- saying a thing is not a joint ----------------------------------------

def test_a_joint_that_is_not_a_joint_can_be_disowned():
    """
    A name read wrongly can invent one. B0X was read as a joint number until a
    zero typed for a letter O was understood, and somebody looking at the page
    could see it was not a joint long before anybody could see why.
    """
    files = four('TO-DDS3-005') + ['TO-DDS3-999-B0Z-MW.scn']
    got = gather.gather(files)
    assert len(got.joints) == 2

    fix = ed.Edits(not_a_joint={'TO-DDS3-999-B0Z'})
    after = gather.gather(files, fix)
    assert [j.id for j in after.joints] == ['TO-DDS3-005']


def test_its_files_are_shown_rather_than_lost():
    files = four('TO-DDS3-005') + ['TO-DDS3-999-B0Z-MW.scn']
    fix = ed.Edits(not_a_joint={'TO-DDS3-999-B0Z'})
    after = gather.gather(files, fix)
    assert len(after.review) == 1
    assert 'is not a joint' in after.review[0].why
    ok, out = after.accounted
    assert ok, f'{out} out of {after.seen}'


def test_disowning_is_counted_as_a_correction():
    fix = ed.Edits(not_a_joint={'X'})
    assert bool(fix) and fix.count == 1


# -- surviving a reload ---------------------------------------------------

def test_a_session_can_hold_the_work_across_a_page_being_rebuilt():
    """
    A NiceGUI page's state lives in the closure that built it, so a reconnect
    builds a new one. Eight hundred filenames and an afternoon of corrections
    are not something to lose to one dropped socket.
    """
    from core.session import UserSession
    held = UserSession('a-browser')
    held.notes['ndt'] = {'filenames': ['TO-DDS3-005-MW.scn'],
                         'edits': ed.Edits(kept={'x.scn'})}

    # what create_ndt_page does on the way back in
    again = held.notes.get('ndt')
    assert again['filenames'] == ['TO-DDS3-005-MW.scn']
    assert again['edits'].kept == {'x.scn'}


def test_notes_start_empty_and_are_per_session():
    from core.session import UserSession
    assert UserSession('one').notes == {}
    assert UserSession('one').notes is not UserSession('two').notes
