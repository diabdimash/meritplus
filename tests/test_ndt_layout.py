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


# -- ignoring comes before describing --------------------------------------
#
# The order is the design. A folder that is not part of the campaign changes
# what the levels below it look like, and the level that looks like the joints
# is the thing being worked out, so it has to go first.

def test_a_folder_is_ignored_wherever_it_appears():
    """
    By name, not by path. CAL or OLD is the same folder wherever in the tree
    it turns up, and ticking it once per branch is the computer's job.
    """
    paths = ['A/DAY1/CAL/x.scn', 'A/DAY2/CAL/y.scn', 'A/DAY1/AMS-001/MW.scn']
    kept = layout.keep(paths, layout.Plan(skip={'CAL'}))
    assert kept == ['A/DAY1/AMS-001/MW.scn']


def test_ignoring_first_changes_what_the_levels_look_like():
    """
    The point of doing it in that order. With the stray folder still in, level
    2 holds a day and a REGATED FILES, and level 3 holds joints plus whatever
    was under it; taken out first, the levels describe the campaign.
    """
    paths = campaign(joints=tuple(f'AMS-{n:03d}' for n in range(1, 30)))
    paths += [f'PROJECT/REGATED-FILES/OLD-{n}.scn' for n in range(1, 40)]

    muddled = layout.survey(paths)
    assert 'REGATED-FILES' in muddled.levels[1].names

    plan = layout.Plan(skip={'REGATED-FILES'})
    clean = layout.survey(layout.keep(paths, plan))
    assert clean.levels[1].names == ['DAY1']
    assert clean.joint_depth == 2


def test_the_long_levels_are_not_offered_one_by_one():
    paths = campaign(joints=tuple(f'AMS-{n:03d}' for n in range(1, 40)))
    found = layout.survey(paths)
    offered = [lv.depth for lv in found.tickable]
    assert 2 not in offered            # 39 joints, not tick boxes
    assert 0 in offered and 1 in offered


# -- saying what the levels are --------------------------------------------

def test_a_level_can_be_named_as_the_joint():
    plan = layout.Plan(roles={2: 'joint'})
    assert plan.joint_at == 2
    got = gather.gather(['PROJECT/DAY1/AMS-053/MW.scn'], plan=plan)
    assert got.joints[0].id == 'AMS-053'


def test_a_level_can_be_named_as_the_scan_type():
    """
    PROJECT/GW/RHI-AMS-001.scn is a girth weld, and only the folder says so.
    """
    plan = layout.Plan(roles={1: 'type'})
    assert plan.type_at == 1
    got = gather.gather(['PROJECT/GW/RHI-AMS-001.scn'], plan=plan)
    assert got.joints[0].welds


def test_the_filename_still_wins_over_a_named_type_level():
    plan = layout.Plan(roles={1: 'type'})
    got = gather.gather(['PROJECT/GW/RHI-AMS-002-KL.scn'], plan=plan)
    assert 'KL' in got.joints[0].pieces and not got.joints[0].welds


def test_roles_that_are_only_labels_change_nothing():
    plain = gather.gather(['PROJECT/DAY1/AMS-053/MW.scn'])
    labelled = gather.gather(['PROJECT/DAY1/AMS-053/MW.scn'],
                             plan=layout.Plan(roles={0: 'project', 1: 'day'}))
    assert plain.summary() == labelled.summary()


def test_a_plan_of_labels_alone_is_not_a_plan():
    assert not layout.Plan(roles={0: 'project', 1: 'day'})
    assert layout.Plan(roles={2: 'joint'})
    assert layout.Plan(roles={1: 'type'})


def test_every_offered_role_is_one_the_code_knows():
    assert set(layout.READ_FROM) <= set(layout.ROLES)
