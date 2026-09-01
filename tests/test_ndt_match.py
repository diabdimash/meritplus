"""
Placing gathered files on the joints Merit actually holds.

The case worth reading first is the rig misspelling. The old tool corrected
DSS to DDS with a hardcoded rule; here nothing is corrected, and both spellings
land on the same joint because the joint number is the identifier and the rest
of the id is context typed by hand.
"""

from features.ndt import gather, match


def roster(*pairs):
    """Merit rows: (id, jointNumber, serialNumber)."""
    return [{'id': i, 'jointNumber': n, 'serialNumber': s} for i, n, s in pairs]


RIG = roster(('r-5', '005', '11053607-001-76192'),
             ('r-6', '006', '11053607-001-76193'),
             ('r-7', '007', '11053607-001-76194'))


def files(joint):
    return [f'{joint}-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]


def placed(joint_id, rows=RIG):
    got = gather.gather(files(joint_id))
    return match.resolve(got.joints, rows)[0]


# -- the point of the module ----------------------------------------------

def test_a_rig_misspelling_lands_on_the_right_joint_anyway():
    """No DSS -> DDS rule anywhere. The joint number does the work."""
    assert placed('TO-DDS3-005').riser.id == 'r-5'
    assert placed('TO-DSS3-005').riser.id == 'r-5'


def test_and_so_does_a_typed_zero():
    assert placed('TO-DDS3-OO5').riser.id == 'r-5'


def test_a_wholly_different_client_prefix_still_matches():
    """The prefix is context, not an identifier."""
    assert placed('XX-WHATEVER-005').riser.id == 'r-5'


# -- how a number is written ----------------------------------------------

def test_leading_zeros_do_not_matter():
    assert placed('TO-DDS3-5', roster(('r-5', '005', 'x'))).riser.id == 'r-5'
    assert placed('TO-DDS3-005', roster(('r-5', '5', 'x'))).riser.id == 'r-5'


def test_a_joint_number_with_a_prefix_on_merits_side():
    assert placed('TO-DDS3-005', roster(('r-5', 'LGS-005', 'x'))).riser.id == 'r-5'


def test_a_campaign_that_names_files_by_serial():
    got = gather.gather(files('TO-DDS3-11053607-001-76192'))
    found = match.resolve(got.joints, RIG)[0]
    assert found.placed and found.riser.id == 'r-5'


def test_the_tail_of_a_serial_is_enough():
    assert placed('TO-DDS3-76193').riser.id == 'r-6'


# -- when it should not guess ---------------------------------------------

def test_a_number_no_joint_has_is_not_placed():
    found = placed('TO-DDS3-999')
    assert not found.placed and not found.ambiguous
    assert found.state == 'unplaced'
    assert '999' in found.how


def test_two_joints_sharing_a_number_ask_rather_than_pick():
    two = roster(('r-a', '005', 'aaa'), ('r-b', '005', 'bbb'))
    found = placed('TO-DDS3-005', two)
    assert not found.placed
    assert found.ambiguous and len(found.candidates) == 2
    assert found.state == 'ambiguous'


def test_an_empty_roster_places_nothing_and_does_not_raise():
    found = placed('TO-DDS3-005', [])
    assert found.state == 'unplaced'


def test_rows_missing_fields_do_not_raise():
    found = placed('TO-DDS3-005', [{'id': 'r-1'}, {}])
    assert found.state == 'unplaced'


# -- what it says at the end ----------------------------------------------

def test_the_summary_counts_each_outcome():
    got = gather.gather(files('TO-DDS3-005') + files('TO-DDS3-999'))
    found = match.resolve(got.joints, RIG)
    assert match.summary(found) == '1 matched · 1 not on this rig'


def test_the_summary_mentions_a_choice_when_there_is_one():
    two = roster(('r-a', '005', 'aaa'), ('r-b', '005', 'bbb'))
    got = gather.gather(files('TO-DDS3-005'))
    assert 'need a choice' in match.summary(match.resolve(got.joints, two))


def test_how_says_what_matched_it():
    assert placed('TO-DDS3-005').how == 'joint number'


# -- the payoff: piles that turn out to be one joint ----------------------

def test_two_spellings_of_a_rig_become_one_joint():
    """
    The whole reason for matching against the roster instead of correcting
    names. Nothing about the strings DDS3 and DSS3 says they are the same rig;
    joint 005 existing says it.
    """
    got = gather.gather(files('TO-DDS3-005') + files('TO-DSS3-005'))
    assert len(got.joints) == 2, 'gathering cannot know they are one'
    merged = match.merge(match.resolve(got.joints, RIG))
    assert len(merged) == 1
    assert merged[0].riser.id == 'r-5'


def test_and_the_merged_joint_is_counted_right():
    """
    Half the files under each spelling. Apart, each half looks unfinished and
    somebody is sent offshore to rescan a joint that was finished.
    """
    half = ['TO-DDS3-005-MW.scn', 'TO-DDS3-005-MW.csv',
            'TO-DDS3-005-BR.scn', 'TO-DDS3-005-BR.csv']
    rest = ['TO-DSS3-005-CK.scn', 'TO-DSS3-005-CK.csv',
            'TO-DSS3-005-KL.scn', 'TO-DSS3-005-KL.csv']
    got = gather.gather(half + rest)
    assert not any(j.complete for j in got.joints)
    merged = match.merge(match.resolve(got.joints, RIG))
    assert len(merged) == 1
    assert merged[0].joint.complete


def test_merging_keeps_every_spelling():
    got = gather.gather(files('TO-DDS3-005') + files('TO-DSS3-005'))
    merged = match.merge(match.resolve(got.joints, RIG))
    assert merged[0].joint.spellings == {'TO-DDS3-005', 'TO-DSS3-005'}


def test_merging_loses_no_files():
    both = files('TO-DDS3-005') + files('TO-DSS3-005')
    got = gather.gather(both)
    merged = match.merge(match.resolve(got.joints, RIG))
    assert sum(m.joint.files for m in merged) == len(both)


def test_unplaced_joints_are_never_merged_together():
    """Two joints nobody could place are not thereby the same joint."""
    got = gather.gather(files('TO-DDS3-998') + files('TO-DDS3-999'))
    merged = match.merge(match.resolve(got.joints, RIG))
    assert len(merged) == 2


def test_merging_is_harmless_when_there_is_nothing_to_merge():
    got = gather.gather(files('TO-DDS3-005') + files('TO-DDS3-006'))
    found = match.resolve(got.joints, RIG)
    assert len(match.merge(found)) == 2


def test_merging_says_that_it_happened():
    got = gather.gather(files('TO-DDS3-005') + files('TO-DSS3-005'))
    merged = match.merge(match.resolve(got.joints, RIG))
    assert 'another way' in merged[0].how


def test_merging_keeps_the_file_accounting_honest():
    """
    absorb moves files by reference. A joint that kept its copy would be
    counted twice and the accounting would report more files out than went in.
    It did, once, which is why this test exists.
    """
    both = files('TO-DDS3-005') + files('TO-DSS3-005') + ['readme.txt']
    got = gather.gather(both)
    match.merge(match.resolve(got.joints, RIG))
    ok, out = got.accounted
    assert ok, f'{out} out of {got.seen} in'


def test_an_absorbed_joint_says_what_it_became():
    got = gather.gather(files('TO-DDS3-005') + files('TO-DSS3-005'))
    match.merge(match.resolve(got.joints, RIG))
    gone = [j for j in got.joints if j.absorbed]
    assert len(gone) == 1
    assert gone[0].absorbed == 'TO-DDS3-005'
    assert gone[0].files == 0


# -- Merit's number is the end of the id, not the last piece of it ---------
#
# A real campaign: files named 01022026-AMS-053-MW.scn, where 01022026 is the
# day the crew scanned and AMS-053 is what Merit calls the joint. Taking only
# the last piece gives 053, which Merit does not hold, so the match used to
# fall through to bare digits and find whichever joint came to 53.

AMS = [{'id': f'r{n}', 'jointNumber': f'AMS-{n:03d}',
        'serialNumber': f'1105-{70000 + n}'} for n in range(1, 100)]


def dated(date, joint='AMS-053'):
    return [f'{date}-{joint}-{w}.{e}'
            for w in gather.OWED for e in ('scn', 'csv')]


def test_a_date_prefixed_id_finds_merits_joint():
    got = gather.gather(dated('01022026'))
    found = match.resolve(got.joints, AMS)[0]
    assert found.placed and found.riser.number == 'AMS-053'
    assert found.how == 'joint number'


def test_the_same_joint_scanned_on_several_days_is_one_joint():
    """
    Seven date prefixes on the page, all the same joint. Left apart each day
    is a quarter of a joint and the campaign reads as ten percent finished.
    """
    files = dated('01022026')[:4] + dated('01292026')[4:]
    got = gather.gather(files)
    assert len(got.joints) == 2 and not any(j.complete for j in got.joints)

    merged = match.merge(match.resolve(got.joints, AMS))
    assert len(merged) == 1
    assert merged[0].joint.complete


def test_the_longest_ending_that_merit_knows_wins():
    """Not the shortest: 053 alone must not beat AMS-053."""
    got = gather.gather(dated('01022026'))
    found = match.resolve(got.joints, AMS)[0]
    assert found.riser.number == 'AMS-053'


def test_a_bare_number_still_matches_a_bare_number():
    plain = [{'id': 'r-5', 'jointNumber': '005', 'serialNumber': 'x'}]
    got = gather.gather(files('TO-DDS3-005'))
    assert match.resolve(got.joints, plain)[0].riser.id == 'r-5'


def test_the_failure_says_what_it_looked_for():
    got = gather.gather(dated('01022026', 'AMS-999'))
    found = match.resolve(got.joints, AMS)[0]
    assert not found.placed
    assert 'AMS-999' in found.how


# -- the number can be anywhere inside what the campaign wrote --------------

def test_settings_written_after_the_joint_still_find_it():
    """
    AMS-008-6MM-TRANS-SPEED-250 is joint AMS-008 with the transducer size,
    the speed and the gain written after it. Only endings were tried, so this
    looked for 250 and 6MM-TRANS-SPEED-250 and never for AMS-008, and the file
    landed on no joint at all.
    """
    rig = [{'id': 'r8', 'jointNumber': 'AMS-008', 'serialNumber': 'x'}]
    for name in ('AMS-008-6MM-TRANS-SPEED-250-CK.scn',
                 'AMS-008-9TRANSDUCER-SPEED-125-2SCAN-WET-KL.scn'):
        got = gather.gather([name])
        found = match.resolve(got.joints, rig)[0]
        assert found.placed and found.riser.number == 'AMS-008', name


def test_a_date_in_front_and_settings_behind_at_once():
    rig = [{'id': 'r8', 'jointNumber': 'AMS-008', 'serialNumber': 'x'}]
    got = gather.gather(['01022026-AMS-008-6MM-SPEED-250-MW.scn'])
    assert match.resolve(got.joints, rig)[0].riser.number == 'AMS-008'


def test_the_longest_run_merit_knows_still_wins():
    """A two-piece run is only reached once nothing longer has matched."""
    rig = [{'id': 'a', 'jointNumber': 'AMS-008-B', 'serialNumber': 'x'},
           {'id': 'b', 'jointNumber': 'AMS-008', 'serialNumber': 'y'}]
    got = gather.gather(['AMS-008-B-MW.scn'])
    assert match.resolve(got.joints, rig)[0].riser.number == 'AMS-008-B'


# -- a mistyped prefix is not the same as a different family ---------------
#
# AMA-026 in the files, and the rig holding both AMS-026 and LGS-026. On the
# digits alone those are equally good answers and the page asked. They are not
# equally good: AMA and AMS agree for two characters and AMA and LGS agree for
# none, so one is a mistyped letter and the other is a different joint.

FAMILIES = [{'id': 'a', 'jointNumber': 'AMS-026', 'serialNumber': 'x'},
            {'id': 'b', 'jointNumber': 'LGS-026', 'serialNumber': 'y'}]


def placed_on(joint_id, rig=FAMILIES):
    got = gather.gather([f'{joint_id}-MW.scn'])
    return match.resolve(got.joints, rig)[0]


def test_a_mistyped_letter_lands_on_the_joint_it_resembles():
    found = placed_on('AMA-026')
    assert found.placed and found.riser.number == 'AMS-026'
    assert 'first 2 characters agree' in found.how


def test_a_date_in_front_does_not_hide_the_resemblance():
    found = placed_on('01022026-AMA-026')
    assert found.placed and found.riser.number == 'AMS-026'


def test_an_exact_number_is_never_second_guessed():
    assert placed_on('AMS-026').riser.number == 'AMS-026'
    assert placed_on('LGS-026').riser.number == 'LGS-026'
    assert placed_on('AMS-026').how == 'joint number'


def test_resembling_nothing_still_asks():
    found = placed_on('XXX-026')
    assert found.ambiguous
    assert 'none of them starts the way this one does' in found.how


def test_resembling_two_things_equally_still_asks():
    """AMA shares AM with both AMS and AMT. A tie is not an answer."""
    rig = FAMILIES + [{'id': 'c', 'jointNumber': 'AMT-026',
                       'serialNumber': 'z'}]
    found = placed_on('AMA-026', rig)
    assert found.ambiguous
    assert 'several of them start the way this one does' in found.how


def test_one_shared_letter_is_not_enough():
    """A single letter in common is a coincidence, not a family."""
    rig = [{'id': 'a', 'jointNumber': 'ABC-026', 'serialNumber': 'x'},
           {'id': 'b', 'jointNumber': 'LGS-026', 'serialNumber': 'y'}]
    assert placed_on('AXX-026', rig).ambiguous


# -- several rigs at once ---------------------------------------------------
#
# A crew goes out with a boat, does three rigs in a fortnight and comes back
# with one folder. Made to pick one rig at a time, somebody either runs the
# tool three times and reconciles by hand, or picks the rig most of the files
# are on and lets the rest report as not on this rig.

def on_rigs(*rigs):
    """Rows across several rigs: (rig, number) pairs."""
    return [{'id': f'{rig}-{num}', 'jointNumber': num,
             'serialNumber': f'1105-{rig}-{num}', 'rig': {'name': rig}}
            for rig, num in rigs]


def test_joints_from_two_rigs_are_both_placed():
    rows = on_rigs(('Aquila', 'AMS-008'), ('Corcovado', 'LGS-014'))
    got = gather.gather(['AMS-008-MW.scn', 'LGS-014-MW.scn'])
    found = match.resolve(got.joints, rows)
    assert all(m.placed for m in found)
    assert {m.riser.rig for m in found} == {'Aquila', 'Corcovado'}


def test_a_riser_carries_the_rig_it_is_on():
    rows = on_rigs(('Aquila', 'AMS-008'))
    got = gather.gather(['AMS-008-MW.scn'])
    assert match.resolve(got.joints, rows)[0].riser.rig == 'Aquila'


def test_the_same_number_on_two_rigs_asks_rather_than_picks():
    """
    The case that only exists once more than one rig is read, and the one that
    would file a scan against the wrong rig if it were guessed at.
    """
    rows = on_rigs(('Aquila', 'AMS-026'), ('Corcovado', 'AMS-026'))
    got = gather.gather(['AMS-026-MW.scn'])
    found = match.resolve(got.joints, rows)[0]
    assert found.ambiguous and len(found.candidates) == 2
    assert 'across 2 rigs' in found.how


def test_a_rig_missing_from_a_row_does_not_raise():
    got = gather.gather(['AMS-008-MW.scn'])
    rows = [{'id': 'a', 'jointNumber': 'AMS-008', 'serialNumber': 'x'}]
    assert match.resolve(got.joints, rows)[0].riser.rig == ''


def test_files_for_a_rig_nobody_chose_are_still_unplaced():
    rows = on_rigs(('Aquila', 'AMS-008'))
    got = gather.gather(['AMS-008-MW.scn', 'ZZZ-999-MW.scn'])
    found = match.resolve(got.joints, rows)
    assert sum(m.placed for m in found) == 1
