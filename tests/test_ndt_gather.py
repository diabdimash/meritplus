"""
Turning a pile of NDT files into joints with work owed against them.

The property that matters most is the last one asserted here: every file put
in comes out exactly once. A joint reported complete means nothing if a file
could go missing on the way to saying so.
"""

from features.ndt import gather


def four(joint='TO-DDS3-005'):
    """A complete joint: four tubes, each with its scan and its export."""
    return [f'{joint}-{what}.{ext}'
            for what in gather.OWED for ext in ('scn', 'csv')]


def test_a_complete_joint():
    got = gather.gather(four())
    assert len(got.joints) == 1
    joint = got.joints[0]
    assert joint.id == 'TO-DDS3-005'
    assert joint.complete and not joint.owed
    assert joint.words() == 'complete'


def test_a_scan_without_its_export_does_not_count():
    """A scan nobody can read is not evidence."""
    got = gather.gather(['TO-DDS3-005-MW.scn'])
    piece = got.joints[0].pieces['MW']
    assert not piece.complete
    assert piece.missing == 'the data export'
    assert got.joints[0].owed == ['MW', 'BR', 'CK', 'KL']


def test_an_export_without_its_scan_is_the_same_problem():
    got = gather.gather(['TO-DDS3-005-MW.csv'])
    assert got.joints[0].pieces['MW'].missing == 'the scan'


def test_what_is_owed_is_said_in_words():
    got = gather.gather(['TO-DDS3-005-MW.scn', 'TO-DDS3-005-MW.csv'])
    assert got.joints[0].words() == 'no mud boost, choke line, kill line'


def test_a_joint_with_nothing_usable_says_so():
    got = gather.gather(['TO-DDS3-005-MW.scn'])
    assert got.joints[0].words() == 'nothing usable yet'


def test_started_but_not_finished_is_its_own_state():
    got = gather.gather(['TO-DDS3-005-MW.scn', 'TO-DDS3-005-MW.csv'])
    assert got.joints[0].done and not got.joints[0].complete


# -- the same joint, typed three ways -------------------------------------

def test_spellings_of_one_joint_collapse():
    got = gather.gather(four('TO-DDS3-005') + four('TO-DDS3-OO5'))
    assert len(got.joints) == 1, [j.id for j in got.joints]
    assert got.joints[0].id == 'TO-DDS3-005'


def test_and_the_spellings_are_kept():
    got = gather.gather(four('TO-DDS3-005') + four('TO-DDS3-OO5'))
    assert got.joints[0].spellings == {'TO-DDS3-005', 'TO-DDS3-OO5'}


def test_a_rig_misspelling_stays_a_separate_joint_here():
    """
    Deliberately. Merit's roster decides whether DSS3 is DDS3 mistyped, and
    that happens in match.py where there is evidence for it.
    """
    got = gather.gather(four('TO-DDS3-005') + four('TO-DSS3-005'))
    assert len(got.joints) == 2


# -- files spread across folders, and scanned twice ------------------------

def test_order_does_not_matter():
    files = four()
    assert gather.gather(files).joints[0].complete
    assert gather.gather(list(reversed(files))).joints[0].complete


def test_a_second_scan_of_a_tube_is_the_same_tube():
    got = gather.gather(['TO-DDS3-005-MW.scn', 'TO-DDS3-005-MW.csv',
                         'TO-DDS3-005-MW-S2.scn', 'TO-DDS3-005-MW-S2.csv'])
    assert len(got.joints) == 1
    piece = got.joints[0].pieces['MW']
    assert piece.complete
    assert piece.scan_no == 'S2'
    assert len(piece.spares) == 2       # the first attempt, kept


# -- welds ----------------------------------------------------------------

def test_welds_are_gathered_and_placed():
    got = gather.gather(['TO-DDS3-005-BOX-GW.scn', 'TO-DDS3-005-BOX-GW.csv'])
    weld = got.joints[0].welds[0]
    assert weld.complete and weld.component == 'box'
    assert weld.part == 'Girth weld, box end'


def test_welds_at_different_places_are_different_welds():
    got = gather.gather(['TO-DDS3-005-BOX-GW.scn', 'TO-DDS3-005-PIN-GW.scn'])
    assert len(got.joints[0].welds) == 2


def test_a_missing_weld_is_never_a_missing_file():
    """How many welds a joint needs is not knowable from a filename."""
    got = gather.gather(four())
    assert got.joints[0].complete and not got.joints[0].welds


# -- what is kept but never counted ---------------------------------------

def test_calibration_is_set_aside_with_its_joint():
    got = gather.gather(four() + ['TO-DDS3-005-CAL-MW.scn'])
    assert got.joints[0].complete
    assert len(got.calibrations) == 1
    assert got.calibrations[0].joint == 'TO-DDS3-005'
    assert 'MW' in got.joints[0].pieces
    assert got.joints[0].pieces['MW'].scan == 'TO-DDS3-005-MW.scn'


def test_unreadable_files_are_listed_with_a_reason():
    got = gather.gather(['notes.txt', 'TO-DDS3-005-TEST-MW.scn'])
    assert len(got.review) == 2
    assert all(a.why for a in got.review)


# -- the guarantee --------------------------------------------------------

def test_every_file_comes_out_exactly_once():
    files = (four('TO-DDS3-005') + four('TO-DDS3-006')
             + ['TO-DDS3-005-CAL-MW.scn', 'TO-DDS3-005-BOX-GW.scn',
                'TO-DDS3-005-BOX-GW.csv', 'notes.txt',
                'TO-DDS3-007-TEST-MW.scn', 'TO-DDS3-005-MW-S2.scn'])
    got = gather.gather(files)
    ok, out = got.accounted
    assert ok, f'{out} out of {got.seen} in'


def test_the_guarantee_holds_for_an_empty_pile():
    got = gather.gather([])
    assert got.accounted == (True, 0)
    assert got.summary() == '0 joints · 0 complete · 0 unfinished'


def test_nothing_raises_on_rubbish():
    got = gather.gather(['', '-', '.scn', 'a.b.c.csv', 'TO--005-MW.scn'])
    ok, _ = got.accounted
    assert ok


def test_the_summary_counts_what_it_says():
    got = gather.gather(four('TO-DDS3-005') + ['TO-DDS3-006-MW.scn',
                                               'TO-DDS3-006-MW.csv'])
    assert got.summary() == '2 joints · 1 complete · 1 unfinished'


# -- one folder per joint --------------------------------------------------

def test_a_campaign_laid_out_one_folder_per_joint():
    files = [f'PROJECT/RHI-DODI-{n}/{w}.{e}'
             for n in ('53731', '48128')
             for w in gather.OWED for e in ('scn', 'csv')]
    got = gather.gather(files)
    assert len(got.joints) == 2
    assert all(j.complete for j in got.joints)


def test_same_named_files_in_different_folders_are_different_files():
    """
    By name alone MW.scn in sixty joint folders is one file, and fifty-nine
    joints vanish. The path is the identity for exactly this reason.
    """
    files = [f'PROJECT/RHI-DODI-{n}/MW.scn' for n in ('53731', '48128')]
    got = gather.gather(files)
    assert len(got.joints) == 2
    ok, out = got.accounted
    assert ok and out == 2


# -- a weld keeps its spares too ------------------------------------------

def test_a_second_file_for_one_weld_is_not_dropped():
    """
    It was, silently. Seventy-six files out of three and a half thousand went
    missing on a campaign whose folders repeat a joint across several days,
    and only the accounting knew.
    """
    files = ['TO-AMS-053-BOX-GW.scn', 'TO-AMS-053-BOX-GW-COPY.scn']
    got = gather.gather(files)
    ok, out = got.accounted
    assert ok, f'{out} out of {got.seen}'
    assert len(got.joints[0].welds[0].spares) == 1


def test_however_many_land_in_one_weld():
    files = [f'TO-AMS-053-BOX-GW-{n}.scn' for n in range(6)]
    got = gather.gather(files)
    ok, out = got.accounted
    assert ok and out == 6


def test_a_weld_off_the_weld_scanner_counts_the_same():
    got = gather.gather(['TO-AMS-008-BOX-GW.wld', 'TO-AMS-008-MID-GW.scn'])
    welds = got.joints[0].welds
    assert len(welds) == 2 and all(w.complete for w in welds)
    ok, out = got.accounted
    assert ok and out == 2


def test_a_wld_and_a_scn_for_one_weld_keep_both():
    got = gather.gather(['TO-AMS-008-BOX-GW.scn', 'TO-AMS-008-BOX-GW.wld'])
    weld = got.joints[0].welds[0]
    assert weld.complete and len(weld.spares) == 1
    ok, out = got.accounted
    assert ok and out == 2


def test_a_wld_completes_a_tube_with_its_export():
    got = gather.gather(['TO-AMS-008-MW.wld', 'TO-AMS-008-MW.csv'])
    assert got.joints[0].pieces['MW'].complete


# -- sizes, and that nothing in the folder goes unmentioned ----------------

def test_every_file_in_the_folder_is_listed_whatever_it_is():
    """
    The question was whether a folder's odds and ends reach the page at all.
    They do: a .txt, a photograph and a report are read, refused, and shown
    with the reason, and the accounting proves none was dropped on the way.
    """
    files = ['a/notes.txt', 'a/photo.JPG', 'a/report.pdf', 'a/AMS-1-MW.scn']
    got = gather.gather(files)
    ok, out = got.accounted
    assert ok and out == 4
    assert {r.shown for r in got.review} == {'notes.txt', 'photo.JPG',
                                            'report.pdf'}
    for aside in got.review:
        assert 'not a scan or a data export' in aside.why


# -- the campaign's girth weld report --------------------------------------

def test_the_weld_report_is_kept_apart_from_the_unreadable():
    """
    It used to land in `review`, which is drawn as "set aside": the list of
    files nothing could read. Somebody looking there for the report would
    reasonably conclude it had been thrown out, when in fact it is the most
    filed file in the drop.
    """
    found = gather.gather(['AMS-001-MW.scn', 'AMS-001-MW.csv',
                           'HMH-Girth Weld Report REV4.xls',
                           'holiday snaps.jpg'])
    assert [a.shown for a in found.weld_reports] == [
        'HMH-Girth Weld Report REV4.xls']
    assert [a.shown for a in found.review] == ['holiday snaps.jpg']


def test_the_accounting_still_balances_with_one():
    """
    The guarantee the whole tool rests on. Moving a file between piles is
    exactly the change that can lose it out of the count.
    """
    found = gather.gather(['AMS-001-MW.scn', 'GW Report.pdf', 'notes.txt'])
    ok, out = found.accounted
    assert ok and out == found.seen == 3


def test_it_still_says_what_the_report_is_for():
    found = gather.gather(['Girth Weld Report.xls'])
    assert 'every joint that has a weld' in found.weld_reports[0].why
