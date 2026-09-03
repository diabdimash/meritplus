"""
Reading an NDT filename.

The cases here are the ones the folders actually contain: typed by different
inspectors, on different days, with the scan number in a different place each
time. Every one of them is a shape that was seen rather than one that was
imagined, which is why some of them look unreasonable.
"""

from features.ndt import naming


def test_a_plain_line_scan():
    got = naming.read('TO-DDS3-005-MW.scn')
    assert got.understood
    assert got.joint == 'TO-DDS3-005'
    assert got.what == 'MW'
    assert got.kind == 'scan'
    assert got.scan == 'S1'
    assert not got.calibration


def test_the_data_export_beside_it():
    got = naming.read('TO-DDS3-005-MW.csv')
    assert got.understood and got.kind == 'data' and got.what == 'MW'


def test_each_type_is_a_tube_of_the_joint():
    """Which is why there are four of them and not four hundred."""
    assert naming.read('TO-DDS3-005-BR.scn').part == 'Mud Boost'
    assert naming.read('TO-DDS3-005-CK.scn').part == 'Choke Line'
    assert naming.read('TO-DDS3-005-KL.scn').part == 'Kill Line'
    assert naming.read('TO-DDS3-005-MW.scn').part == 'Main Tube'


def test_a_weld_says_where_it_was_taken():
    got = naming.read('TO-DDS3-005-BOX-GW.scn')
    assert got.what == 'GW' and got.where == 'BOX'
    assert got.component == 'box'
    assert got.part == 'Girth weld, box end'


def test_the_three_places_are_merits_own_components():
    assert naming.read('TO-DDS3-005-BOX-GW.scn').component == 'box'
    assert naming.read('TO-DDS3-005-MID-GW.scn').component == 'mainTube'
    assert naming.read('TO-DDS3-005-PIN-GW.scn').component == 'pin'


def test_a_scan_number_wherever_it_was_put():
    for name in ('TO-DDS3-005-MW-S2.scn', 'TO-DDS3-005-S2-MW.scn',
                 'TO-DDS3-005-MW-S2-EXTRA.scn'):
        assert naming.read(name).scan == 'S2', name


def test_scan_numbers_are_written_several_ways():
    assert naming.read('TO-DDS3-005-MW-SC2.scn').scan == 'SC2'
    assert naming.read('TO-DDS3-005-MW-SN2.scn').scan == 'SN2'
    assert naming.read('TO-DDS3-005-MW-S10.scn').scan == 'S10'


def test_no_scan_number_is_the_first_scan():
    assert naming.read('TO-DDS3-005-MW.scn').scan == 'S1'


# -- the trick that stops phantom joints ----------------------------------

def test_the_joint_ends_at_the_first_marker_not_the_last():
    """
    Read from the right, this hands the joint 'TO-DDS3-005-BOX-S2' and invents
    a joint no other file belongs to. Read from the left, BOX ends it.
    """
    got = naming.read('TO-DDS3-005-BOX-S2-GW.scn')
    assert got.joint == 'TO-DDS3-005'
    assert got.what == 'GW' and got.where == 'BOX' and got.scan == 'S2'


def test_a_place_with_no_type_is_still_a_weld():
    got = naming.read('TO-DDS3-005-BOX-S2.scn')
    assert got.understood and got.what == 'GW' and got.where == 'BOX'


# -- what must never be counted -------------------------------------------

def test_calibration_is_kept_but_never_counted():
    for name in ('TO-DDS3-005-CAL-GW.scn', 'TO-DDS3-005-CALOUT-TOFD-GW.scn',
                 'TO-DDS3-005-CAL5-MW.scn', 'TO-DDS3-005-CAL-IN-MW.scn'):
        got = naming.read(name)
        assert got.calibration, name
        assert got.understood, name          # kept, and shown
        assert not got.counts, name          # but proves nothing about a joint


def test_practice_files_are_set_aside():
    for name in ('TO-DDS3-005-TEST-MW.scn', 'TO-DDS3-TESTNOB-005-MW.scn',
                 'TO-DDS3-005-ELEM-MW.scn'):
        got = naming.read(name)
        assert not got.understood, name
        assert 'practice' in got.trouble, name


def test_a_glued_practice_word_is_still_caught():
    """TESTNOB is real, which is why this matches a substring."""
    assert not naming.read('TO-DDS3-TESTNOB-005-MW.scn').understood


def test_the_cost_of_that_is_admitted():
    """A joint genuinely called LATEST would be set aside. Known, and shown."""
    got = naming.read('TO-LATEST-005-MW.scn')
    assert not got.understood and 'TEST' in got.trouble


# -- names that cannot be read come back saying why ------------------------

def test_no_type_at_all():
    got = naming.read('TO-DDS3-005-SOMETHING.scn')
    assert not got.understood and 'no scan type' in got.trouble


def test_a_short_joint_id_is_believed_now():
    """
    It was not: three pieces were required, inherited from a script with no
    roster to check against. A campaign naming its files AMS-008-MW.scn has
    two, and rejecting those made the reader fall back to the folder and
    produce AMS-008-AMS-008. Merit's roster is the check now.
    """
    got = naming.read('AMS-008-MW.scn')
    assert got.understood and got.joint == 'AMS-008' and got.what == 'MW'


def test_even_one_piece_is_believed():
    got = naming.read('DDS3-MW.scn')
    assert got.understood and got.joint == 'DDS3'


def test_a_scan_number_is_lifted_out_of_a_short_id_too():
    """
    The minimum used to block this: taking SCN2 out of AMS-008-SCN2 would have
    left two pieces, so it was left in and the joint was split in half, one
    half holding the scan and the other its export.
    """
    got = naming.read('AMS-008-SCN2-CK.scn')
    assert got.joint == 'AMS-008' and got.what == 'CK' and got.scan == 'SCN2'
    assert naming.read('AMS-024-SCAN2-MW.scn').joint == 'AMS-024'
    assert naming.read('AMA-026-SN2-MW.scn').joint == 'AMA-026'


def test_a_name_with_no_joint_at_all_still_fails():
    got = naming.read('MW.scn')
    assert not got.understood


def test_a_file_that_is_neither_a_scan_nor_an_export():
    got = naming.read('notes.txt')
    assert not got.understood and 'not a scan' in got.trouble


def test_nothing_ever_raises():
    for name in ('', '.', '-', '.scn', 'x.scn', '---.csv', 'a-b-c-.scn'):
        got = naming.read(name)
        assert isinstance(got, naming.Name), name


# -- separators typed twice or typed wrong ---------------------------------

def test_doubled_and_wrong_separators_collapse():
    for name in ('TO--DDS3-005-MW.scn', 'TO-DDS3_005-MW.scn',
                 'TO-DDS3 005-MW.scn'):
        assert naming.read(name).joint.replace('_', '-') == 'TO-DDS3-005', name


def test_case_does_not_matter():
    assert naming.read('to-dds3-005-mw.scn').what == 'MW'


# -- tidying, and what it deliberately does not do -------------------------

def test_letter_o_in_a_number_is_a_zero():
    assert naming.tidy('TO-DDS3-OO5') == 'TO-DDS3-005'


def test_a_real_alphanumeric_token_is_left_alone():
    assert naming.tidy('TO-DDS3-10FT') == 'TO-DDS3-10FT'
    assert naming.tidy('TO-DDS3-1OMHZ') == 'TO-DDS3-1OMHZ'


def test_a_rig_misspelling_is_not_guessed_at():
    """
    DSS3 is left as it is. A hardcoded DSS -> DDS rule cannot tell a typo from
    a rig that really is called DSS; Merit's roster can, and that is where the
    question is settled.
    """
    assert naming.tidy('TO-DSS3-005') == 'TO-DSS3-005'


def test_the_number_is_separable_from_the_rig():
    assert naming.number_of('TO-DDS3-OO5') == ('TO-DDS3', '005')


# -- a zero typed for the letter O, in a word ------------------------------
#
# Found in a real campaign: RHI-DODI-53731-B0X-GW.scn. B0X is B, zero, X. The
# number pad is where the hand already is. Unread, BOX never anchored the name
# and the zero ended up inside the joint id, so the file described a joint
# called B0X that no rig has.

def test_a_zero_typed_for_a_letter_still_reads_as_the_place():
    got = naming.read('RHI-DODI-53731-B0X-GW.scn')
    assert got.understood
    assert got.joint == 'RHI-DODI-53731'
    assert got.where == 'BOX' and got.component == 'box'


def test_a_scan_number_glued_to_its_marker():
    """RHI-DODI-48128-MID2-GW.scn: the inspector meant MID and S2."""
    got = naming.read('RHI-DODI-48128-MID2-GW.scn')
    assert got.joint == 'RHI-DODI-48128'
    assert got.where == 'MID' and got.scan == 'S2'


def test_both_mistakes_at_once():
    got = naming.read('RHI-DODI-53731-B0X2-GW.scn')
    assert got.joint == 'RHI-DODI-53731'
    assert got.where == 'BOX' and got.scan == 'S2'


def test_a_glued_scan_on_a_line_too():
    got = naming.read('TO-DDS3-005-MW2.scn')
    assert got.joint == 'TO-DDS3-005'
    assert got.what == 'MW' and got.scan == 'S2'


def test_calibration_survives_the_same_typo():
    assert naming.read('TO-DDS3-005-CAL0UT-MW.scn').calibration


def test_a_joint_number_is_not_mistaken_for_a_marker():
    """48128 must not be read as 4812 with a scan number 8 glued on."""
    got = naming.read('RHI-DODI-48128-GW.scn')
    assert got.joint == 'RHI-DODI-48128' and got.scan == 'S1'


# -- when the folder carries the joint -------------------------------------
#
# A campaign is laid out one folder per joint as often as it is laid out by
# type and day. Then the files inside are called MW.scn, and the joint id is
# on the folder because it would be repetitive in the name.
#
# The filename stays authoritative. The folder is read only for a joint id the
# name could not supply, so a file that landed in the wrong folder is still
# read by its own name -- which is the premise the whole module rests on.

def test_the_joint_can_come_from_the_folder():
    got = naming.read('PROJECT/RHI-DODI-53731/MW.scn')
    assert got.understood
    assert got.joint == 'RHI-DODI-53731' and got.what == 'MW'
    assert got.from_folder == 'RHI-DODI-53731'


def test_the_joint_folder_is_found_however_deep():
    got = naming.read('PROJECT/DAY1/BATCH2/RHI-DODI-53731/MW.csv')
    assert got.joint == 'RHI-DODI-53731'


def test_the_name_alone_is_enough_when_it_has_anything_at_all():
    """
    This used to borrow RHI-DODI from the folder, because 53731 on its own
    was too short to believe. It is not too short any more, and the filename
    winning is the rule everywhere else in here.
    """
    got = naming.read('PROJECT/RHI-DODI/53731-MW.scn')
    assert got.joint == '53731' and got.from_folder == ''


def test_a_type_folder_is_not_a_joint():
    """GW/ and MT/ say what is inside, not which joint."""
    got = naming.read('PROJECT/GW/RHI-DODI-53731-BOX-GW.scn')
    assert got.joint == 'RHI-DODI-53731' and got.from_folder == ''


def test_a_label_folder_is_not_a_joint():
    got = naming.read('PROJECT/SCANS/MW.scn')
    assert not got.understood


def test_the_filename_still_wins_over_the_folder():
    """
    The premise of the module. A file that landed in the wrong folder is read
    by its name, and reading the folder first would undo that.
    """
    got = naming.read('PROJECT/RHI-DODI-53731/RHI-DODI-99999-MW.scn')
    assert got.joint == 'RHI-DODI-99999' and got.from_folder == ''


def test_a_bare_name_with_no_folder_still_fails():
    assert not naming.read('MW.scn').understood


def test_the_path_is_the_identity_and_the_name_is_what_is_shown():
    got = naming.read('PROJECT/RHI-DODI-53731/MW.scn')
    assert got.filename == 'PROJECT/RHI-DODI-53731/MW.scn'
    assert got.shown == 'MW.scn'


def test_backslashes_are_a_separator_too():
    got = naming.read(r'PROJECT\RHI-DODI-53731\MW.scn')
    assert got.joint == 'RHI-DODI-53731' and got.shown == 'MW.scn'


# -- the weld scanner writes .wld ------------------------------------------

def test_a_wld_is_a_scan_like_a_scn():
    got = naming.read('AMS-008-BOX-GW.wld')
    assert got.understood and got.kind == 'scan'
    assert got.what == 'GW' and got.where == 'BOX'


def test_case_does_not_matter_on_the_extension_either():
    assert naming.read('AMS-008-MW.WLD').kind == 'scan'
    assert naming.read('AMS-008-MW.CSV').kind == 'data'


def test_a_line_scan_can_be_a_wld_too():
    """Nothing here decides which machine may write which kind of file."""
    got = naming.read('AMS-008-MW.wld')
    assert got.understood and got.what == 'MW' and got.kind == 'scan'


def test_the_refusal_says_what_it_would_have_taken():
    got = naming.read('notes.txt')
    assert not got.understood
    for ext in ('.scn', '.wld', '.csv'):
        assert ext in got.trouble
