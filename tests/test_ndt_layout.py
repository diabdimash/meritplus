"""
Reading the shape of a drop before reading anything in it.

A dropped folder is not always one campaign. It is a shared drive with three
projects in it, or one project with a folder somebody kept for their own
reasons. Reading all of it against one rig gives a page that is correct and
useless.
"""

from features.ndt import gather, layout


def campaign(root='PROJECT', joints=('AMS-001', 'AMS-002'), days=('DAY1',)):
    return [f'{root}/{day}/{j}/{w}.{e}'
            for day in days for j in joints
            for w in gather.OWED for e in ('scn', 'csv')]


# -- what is in the drop ---------------------------------------------------

def test_the_top_level_folders_are_counted():
    paths = campaign('PROJECT-A') + campaign('PROJECT-B', ('AMS-003',))
    found = layout.survey(paths)
    assert set(found.roots) == {'PROJECT-A', 'PROJECT-B'}
    assert found.roots['PROJECT-A'] == 16
    assert found.roots['PROJECT-B'] == 8
    assert found.files == 24


def test_loose_files_are_their_own_root():
    found = layout.survey(['AMS-001-MW.scn', 'PROJECT/DAY1/AMS-001-MW.scn'])
    assert found.roots[''] == 1
    assert found.roots['PROJECT'] == 1


def test_each_depth_is_described():
    found = layout.survey(campaign(days=('DAY1', 'DAY2')))
    assert [lv.depth for lv in found.levels] == [0, 1, 2]
    assert found.levels[0].names == ['PROJECT']
    assert found.levels[1].names == ['DAY1', 'DAY2']
    assert sorted(found.levels[2].names) == ['AMS-001', 'AMS-002']


def test_a_level_says_what_it_looks_like():
    found = layout.survey(campaign(joints=tuple(f'AMS-{n:03d}'
                                                for n in range(1, 30))))
    assert found.levels[2].joint_like
    assert not found.levels[1].joint_like        # one day, not joints
    assert found.joint_depth == 2


def test_a_handful_of_folders_is_not_a_joint_level():
    """
    Four folders at a depth is a type level whatever they are called. The
    count is what carries this, not the names.
    """
    paths = [f'PROJECT/{t}/AMS-001-{t}.scn' for t in ('MW1', 'BR1', 'CK1', 'KL1')]
    found = layout.survey(paths)
    assert not found.levels[1].joint_like
    assert found.joint_depth is None


def test_a_marker_folder_is_never_a_joint_level():
    paths = [f'PROJECT/{t}/AMS-{n:03d}-{t}.scn'
             for t in ('MW', 'BR', 'CK', 'KL', 'GW') for n in range(1, 20)]
    found = layout.survey(paths)
    assert found.levels[1].marker_like
    assert not found.levels[1].joint_like


def test_a_level_can_be_sampled_for_showing():
    found = layout.survey(campaign(joints=('AMS-001', 'AMS-002', 'AMS-003',
                                           'AMS-004')))
    assert 'and 1 more' in found.levels[2].sample


# -- choosing what to read -------------------------------------------------

def test_a_root_can_be_left_out():
    paths = campaign('PROJECT-A') + campaign('REGATED-FILES', ('AMS-009',))
    plan = layout.Plan(skip={'REGATED-FILES'})
    assert len(layout.keep(paths, plan)) == 16


def test_no_plan_reads_everything():
    paths = campaign()
    assert layout.keep(paths, None) == paths
    assert len(layout.keep(paths, layout.Plan())) == len(paths)


def test_a_skipped_folder_never_reaches_the_counts():
    """
    Left out before anything is read, so it is not counted and then taken
    away again. The accounting has to agree with what was actually read.
    """
    paths = campaign('PROJECT-A') + campaign('REGATED-FILES', ('AMS-009',))
    got = gather.gather(paths, plan=layout.Plan(skip={'REGATED-FILES'}))
    assert got.seen == 16
    ok, out = got.accounted
    assert ok and out == 16
    assert {j.id for j in got.joints} == {'AMS-001', 'AMS-002'}


# -- where the joint is named ----------------------------------------------

def test_the_joint_depth_can_be_told_rather_than_guessed():
    paths = ['PROJECT/DAY1/AMS-053/MW.scn']
    assert gather.gather(paths, plan=layout.Plan(joint_depth=2)) \
        .joints[0].id == 'AMS-053'


def test_the_wrong_depth_gives_the_wrong_joint_which_is_the_point():
    """It does what it is told, and the roster then refuses it."""
    paths = ['PROJECT/DAY1/AMS-053/MW.scn']
    got = gather.gather(paths, plan=layout.Plan(joint_depth=1))
    assert got.joints[0].id == 'DAY1'


def test_minus_one_means_never_read_a_folder():
    paths = ['PROJECT/DAY1/AMS-053/MW.scn']
    got = gather.gather(paths, plan=layout.Plan(joint_depth=-1))
    assert not got.joints and got.review


def test_the_filename_still_wins_whatever_the_depth_says():
    paths = ['PROJECT/DAY1/AMS-053/RHI-DODI-99999-MW.scn']
    got = gather.gather(paths, plan=layout.Plan(joint_depth=2))
    assert got.joints[0].id == 'RHI-DODI-99999'


def test_a_plan_knows_whether_it_says_anything():
    assert not layout.Plan()
    assert layout.Plan(skip={'X'})
    assert layout.Plan(joint_depth=0)


def test_an_empty_drop_does_not_raise():
    found = layout.survey([])
    assert found.files == 0 and found.levels == [] and found.joint_depth is None
