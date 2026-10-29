"""
Reading the shape of a drop before reading anything in it.

A dropped folder is not always one campaign. It is a shared drive with three
projects in it, or one project with a folder somebody kept for their own
reasons. Reading all of it against one rig gives a page that is correct and
useless.
"""

from types import SimpleNamespace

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

def test_a_folder_is_ignored_by_path_not_by_name():
    """
    Two folders called 01022026 under two projects are two folders. Ignoring
    by name would take out both, which is not what clicking one of them in a
    tree means.
    """
    paths = ['A/01022026/AMS-001/MW.scn', 'B/01022026/AMS-002/MW.scn']
    kept = layout.keep(paths, layout.Plan(skip={'A/01022026'}))
    assert kept == ['B/01022026/AMS-002/MW.scn']


def test_ignoring_a_folder_takes_everything_under_it():
    paths = ['A/D1/J1/MW.scn', 'A/D1/J2/MW.scn', 'A/D2/J1/MW.scn']
    kept = layout.keep(paths, layout.Plan(skip={'A/D1'}))
    assert kept == ['A/D2/J1/MW.scn']


def test_the_same_name_in_two_places_is_two_clicks():
    """The cost of per-path, said out loud rather than worked around."""
    paths = ['A/CAL/x.scn', 'B/CAL/y.scn', 'A/J1/MW.scn']
    assert len(layout.keep(paths, layout.Plan(skip={'A/CAL'}))) == 2
    assert len(layout.keep(paths, layout.Plan(skip={'A/CAL', 'B/CAL'}))) == 1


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

    plan = layout.Plan(skip={'PROJECT/REGATED-FILES'})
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


# -- the tree the panel is drawn from --------------------------------------

def test_the_tree_nests_the_folders():
    paths = ['A/D1/J1/MW.scn', 'A/D1/J2/MW.scn', 'A/D2/J1/MW.scn', 'B/D1/J9/MW.scn']
    root = layout.tree(paths)
    assert [k.name for k in root.children] == ['A', 'B']
    a = root.kids['A']
    assert [k.name for k in a.children] == ['D1', 'D2']
    assert [k.name for k in a.kids['D1'].children] == ['J1', 'J2']


def test_every_folder_carries_what_leaving_it_out_would_cost():
    paths = ['A/D1/J1/MW.scn', 'A/D1/J2/MW.scn', 'A/D2/J1/MW.scn']
    root = layout.tree(paths)
    assert root.files == 3
    assert root.kids['A'].files == 3
    assert root.kids['A'].kids['D1'].files == 2
    assert root.kids['A'].kids['D2'].files == 1


def test_a_folders_path_is_its_identity():
    root = layout.tree(['A/01022026/x.scn', 'B/01022026/y.scn'])
    assert root.kids['A'].kids['01022026'].path == 'A/01022026'
    assert root.kids['B'].kids['01022026'].path == 'B/01022026'


def test_a_folder_knows_when_something_above_it_is_ignored():
    root = layout.tree(['A/D1/J1/MW.scn'])
    plan = layout.Plan(skip={'A/D1'})
    deep = root.kids['A'].kids['D1'].kids['J1']
    assert plan.off(deep)                       # by its parent
    assert plan.off(root.kids['A'].kids['D1'])  # itself
    assert not plan.off(root.kids['A'])


def test_walking_the_tree_reaches_every_folder():
    root = layout.tree(['A/D1/J1/MW.scn', 'A/D2/J2/MW.scn'])
    paths = {n.path for n in root.walk() if n.path}
    assert paths == {'A', 'A/D1', 'A/D1/J1', 'A/D2', 'A/D2/J2'}


def test_an_empty_drop_makes_an_empty_tree():
    root = layout.tree([])
    assert root.children == [] and root.files == 0


def test_loose_files_add_no_folders():
    root = layout.tree(['MW.scn', 'BR.scn'])
    assert root.files == 2 and root.children == []


# -- saying how the joints are labelled ------------------------------------
#
# The one setting that fixes a whole campaign at once. Every other control is
# a rule about where to look; this says what to look for, and given it the
# rest stops mattering.

def test_a_shape_finds_the_label_anywhere_in_the_path():
    from features.ndt import naming
    shape = naming.as_shape('AMS-###')
    for path, want in [
            ('AMS-008/AMS-008-MW.scn', 'AMS-008'),
            ('AMS-008/MW.scn', 'AMS-008'),                  # only the folder
            ('WHATEVER/01022026-AMS-053-BOX-GW.scn', 'AMS-053'),
            ('DAY1/AMS-024-SCAN2-MW.scn', 'AMS-024')]:
        assert naming.read(path, shape=shape).joint == want, path


def test_a_shape_makes_one_setting_cover_an_inconsistent_campaign():
    """
    A date in front of some, the joint on a folder for others, a scan number
    in the middle of the rest. One shape reads all of them the same way.
    """
    files = ['01022026-AMS-008-MW.scn', 'AMS-008/MW.CSV',
             'DAY2/AMS-008-SCN2-BR.scn', 'AMS-008-BR.CSV']
    got = gather.gather(files, plan=layout.Plan(joint_shape='AMS-###'))
    assert [j.id for j in got.joints] == ['AMS-008']
    ok, out = got.accounted
    assert ok and out == 4


def test_a_file_with_no_such_label_is_set_aside_not_guessed_at():
    got = gather.gather(['RHI-DODI-53731-MW.scn'],
                        plan=layout.Plan(joint_shape='AMS-###'))
    assert not got.joints and got.review
    assert 'joint label' in got.review[0].why


def test_the_shapes_are_counted_out_of_the_drop():
    paths = [f'AMS-{n:03d}/AMS-{n:03d}-MW.scn' for n in range(1, 20)]
    found = dict(layout.shapes(paths))
    assert 'AMS-###' in found


def test_a_rare_shape_is_not_offered():
    paths = [f'AMS-{n:03d}-MW.scn' for n in range(1, 20)] + ['ODD-7-MW.scn']
    assert 'ODD-#' not in dict(layout.shapes(paths))


def test_how_many_files_a_shape_would_find_can_be_counted():
    paths = ['AMS-008-MW.scn', 'AMS-009-MW.scn', 'RHI-DODI-53731-MW.scn']
    assert layout.matching(paths, 'AMS-###') == 2


def test_the_star_wildcard_widens_it():
    paths = ['AMS-008-MW.scn', 'AMA-026-MW.scn']
    assert layout.matching(paths, 'AMS-###') == 1
    assert layout.matching(paths, 'AM*-###') == 2


def test_a_shape_will_not_match_half_a_number():
    """AMS-### must not find AMS-008 inside AMS-0081."""
    from features.ndt import naming
    shape = naming.as_shape('AMS-###')
    assert naming.find_shape('AMS-0081-MW', shape) == 'AMS-0081'


def test_a_nonsense_shape_does_not_raise():
    from features.ndt import naming
    assert naming.as_shape('') is None
    assert layout.matching(['AMS-008-MW.scn'], '') == 0


def test_a_shape_counts_as_a_plan():
    assert layout.Plan(joint_shape='AMS-###')
    assert not layout.Plan(joint_shape='')


# -- what the joint row is headed with -------------------------------------

def test_a_matched_joint_is_headed_with_merits_number():
    """
    It was headed with the first spelling seen, which in the case that most
    needed to read well was the typo: three spellings of AMS-114, two wrong,
    merged into one joint and headed AM-114.
    """
    from features.ndt import grid, match
    rig = [{'id': 'r', 'jointNumber': 'AMS-114', 'serialNumber': 'x'}]
    files = [f'{sp}-MW.{e}' for sp in ('AM-114', 'AMA-114', 'AMS-114')
             for e in ('scn', 'csv')]
    got = gather.gather(files)
    found = match.merge(match.resolve(got.joints, rig))
    html = grid.rows(found, opened={found[0].joint.id})
    assert 'AMS-114' in html
    assert 'AM-114' in html and 'The files called this joint' in html


def test_an_unmatched_joint_keeps_the_name_the_files_gave_it():
    from features.ndt import grid
    got = gather.gather(['ODD-999-MW.scn'])
    nowhere = SimpleNamespace(joint=got.joints[0], placed=False,
                              how='no joint on this rig answers to ODD-999')
    assert 'ODD-999' in grid.rows([nowhere])


# -- a joint appears in both tables or neither -----------------------------

def _shown(joint_ids_with_welds, joint_ids_without):
    from features.ndt import report
    files = []
    for j in joint_ids_with_welds:
        files += [f'{j}-MW.scn', f'{j}-BOX-GW.scn']
    for j in joint_ids_without:
        files.append(f'{j}-MW.scn')
    got = gather.gather(files)
    return got, [SimpleNamespace(joint=j, placed=False, riser=None,
                                 how='no rig chosen') for j in got.joints]


def test_a_joint_with_no_weld_still_shows_its_weld_places():
    """
    Three chips, always, lit where a scan was taken. A joint missing from the
    weld list entirely read as a joint that is not in the campaign, when what
    is true is that nobody has welded it yet.
    """
    from features.ndt import grid
    got, shown = _shown(['AMS-001'], ['AMS-002'])
    html = grid.rows(shown)
    assert html.count('ndt-chip') == 6          # three places, two joints
    assert html.count('ndt-chip on') == 1       # only AMS-001 has a weld


def test_tubes_and_welds_are_in_the_same_row():
    """
    They were two tables behind a toggle, so a joint's tubes and its welds
    could not be seen at once. That is how somebody signs off a joint whose
    weld never arrived.
    """
    from features.ndt import grid
    got, shown = _shown(['AMS-001'], [])
    row = grid.rows(shown)
    assert 'ndt-pair' in row and 'ndt-chip' in row


def test_the_headline_counts_joints_with_a_weld_not_just_welds():
    """
    "332 girth welds" over 225 joints does not say whether that is every joint
    welded once or forty joints welded eight times.
    """
    from features.ndt import report
    got, shown = _shown(['AMS-001', 'AMS-002'], ['AMS-003'])
    tally = report.counts(shown, got)
    assert tally['welded'] == 2
    assert tally['joints'] == 3
    assert tally['welds'] == 2


class _Capture:
    """Stands in for nicegui.ui, keeping the markup instead of drawing it."""

    def __init__(self, out):
        self._out = out

    def html(self, markup):
        self._out.append(markup)

    def label(self, text):
        self._out.append(str(text))
        return self

    def classes(self, *_a, **_k):
        return self


# -- ordering, searching, and sections that stay as they were left ---------

def _rows(joint_ids, unfinished=()):
    files = []
    for j in joint_ids:
        for w in gather.OWED:
            files.append(f'{j}-{w}.scn')
            if not (j in unfinished and w == 'KL'):
                files.append(f'{j}-{w}.csv')
    got = gather.gather(files)
    return [SimpleNamespace(joint=j, placed=False, riser=None,
                            how='no rig chosen') for j in got.joints]


def test_joints_sort_the_way_a_person_counts():
    """AMS-9 before AMS-10, which sorting as text gets backwards."""
    from features.ndt import report
    shown = _rows(['AMS-9', 'AMS-10', 'AMS-2'])
    order = [m.joint.id for m in report.in_order(shown, 'joint', False)]
    assert order == ['AMS-2', 'AMS-9', 'AMS-10']


def test_sorting_by_how_much_is_done_puts_the_work_first():
    """The whole reason that order exists."""
    from features.ndt import report
    shown = _rows(['AMS-1', 'AMS-2', 'AMS-3'], unfinished={'AMS-2'})
    order = [m.joint.id for m in report.in_order(shown, 'state', False)]
    assert order[0] == 'AMS-2'


def test_sorting_can_be_turned_round():
    from features.ndt import report
    shown = _rows(['AMS-1', 'AMS-2', 'AMS-3'])
    up = [m.joint.id for m in report.in_order(shown, 'joint', False)]
    down = [m.joint.id for m in report.in_order(shown, 'joint', True)]
    assert up == list(reversed(down))


def test_every_offered_order_is_one_the_code_knows():
    from features.ndt import report
    shown = _rows(['AMS-1'])
    for key in report.ORDERS:
        assert report.in_order(shown, key, False)


def test_a_search_matches_a_joint_or_a_filename():
    """
    "Which joint was that scan on" is asked at least as often as "show me
    joint 26", so the filenames are searched too.
    """
    from features.ndt import page
    shown = _rows(['AMS-1', 'AMS-2'])
    state = {'look': 'AMS-2'}
    assert len(page._looked_for(state, shown)) == 1
    state = {'look': 'AMS-1-KL.scn'}
    assert len(page._looked_for(state, shown)) == 1
    state = {'look': ''}
    assert len(page._looked_for(state, shown)) == 2


def test_a_search_that_matches_nothing_says_so_rather_than_showing_all():
    from features.ndt import page
    shown = _rows(['AMS-1'])
    assert page._looked_for({'look': 'nothing like this'}, shown) == []


def test_a_section_left_open_is_still_open_after_a_redraw():
    """
    The page rebuilds itself whenever a correction is made, and a section
    somebody opened must not shut under them.
    """
    from features.ndt import page
    state = {}
    page._folded(state, {'id': 'cal', 'open': True})
    assert state['open']['cal'] is True
    page._folded(state, {'id': 'cal', 'open': False})
    assert state['open']['cal'] is False


def test_nonsense_from_the_browser_does_not_raise():
    from features.ndt import page
    state = {}
    for junk in (None, 'x', 42, {}, {'id': ''}):
        page._folded(state, junk)
    assert state.get('open', {}) == {}


# -- the rail, and one section for everything that did not count -----------

def test_the_rail_says_what_each_step_has_been_told():
    """
    The rail is built once and the page redraws around it, so the notes are
    their own elements. Written into the heading they would say "none chosen"
    for the rest of the session.
    """
    from features.ndt import page
    # How many of how many, because the number that matters while choosing is
    # how much is left to choose from.
    # A number either way, so an untouched step still says what it is
    # waiting for and the line does not change shape when the first rig
    # is chosen.
    assert page._rig_note({'sites': []}).startswith('0 of')
    assert page._rig_note({'sites': ['a']}).startswith('1 of')
    assert page._rig_note({'sites': ['a', 'b']}).startswith('2 of')
    assert page._files_note({'filenames': []}) == 'nothing yet'
    assert page._files_note({'filenames': ['a', 'b']}) == '2 read'


def test_every_reason_a_file_did_not_count_has_a_tab_and_a_why():
    from features.ndt import page
    assert [k for k, _ in page.TABS] == ['lost', 'cal', 'aside']
    for key, _label in page.TABS:
        assert page.WHY[key], key


def test_the_index_a_put_it_right_button_carries_is_stable_across_tabs():
    """
    Only one tab is drawn, but all the files go into the list the index runs
    over. Numbered per tab, the third calibration file and the third set-aside
    file would both be index 2, and the dialog would correct whichever tab
    happened to be showing.
    """
    from features.ndt import page
    cal = [gather.Aside(f'cal-{n}.scn', 'calibration run') for n in range(4)]
    aside = [gather.Aside(f'odd-{n}.txt', 'not a scan') for n in range(3)]

    held, offsets = [], {}
    for key, _ in page.TABS:
        offsets[key] = len(held)
        if key != 'lost':
            held.extend({'cal': cal, 'aside': aside}[key])

    assert offsets['cal'] == 0 and offsets['aside'] == 4
    assert held[offsets['aside'] + 1].filename == 'odd-1.txt'
    assert len(held) == 7


# -- the rig picker, and the page before there is anything on it ----------

def _rig_picker(state):
    """The page's rig picker, with the roster stubbed."""
    from features.ndt import page
    import features.ndt.page as mod
    real_sites = mod.sites
    # Site values rather than the id-to-label mapping: the picker shows the
    # rig's own name, and the label carries the customer in brackets after it.
    from domain import Site
    mod.sites = type('S', (), {'sites': staticmethod(lambda: [
        Site(id='s-1', name='Deepwater Corcovado', account='Transocean'),
        Site(id='s-2', name='Noble Viking', account='Noble')])})
    try:
        return page._rig_picker(state)
    finally:
        mod.sites = real_sites


def _picker(state):
    """What the picker draws: its chips, then its box and list."""
    picker = _rig_picker(state)
    return picker.chips_html() + picker._list_html()


def test_the_page_draws_the_shared_picker():
    """
    The picker was born here and lifted into ui/sitepicker.py; this page
    carried its own copy alongside -- markup, stylesheet and browser code --
    until the two drifted (the copy never closed on a click outside it).
    One picker now, so a fix to it is a fix everywhere.
    """
    from ui import sitepicker
    from features.ndt import report
    picker = _rig_picker({'sites': ['s-1'], 'risers': []})
    assert isinstance(picker, sitepicker.Picker)
    assert picker.noun == 'rig' and picker.add_label == 'Add a rig'
    for gone in ('data-ndt-rig', 'data-ndt-unrig', 'ndtRigCount', 'ndt_rig'):
        assert gone not in report.WIRING, gone
    assert '.ndt-rig {' not in report.CSS, 'the stylesheet is the shared one'


def test_the_picker_shows_what_is_chosen_and_what_is_left():
    """
    Chips and a list, not a select. A select puts what is chosen behind a
    control that has to be opened to be read, and the rigs a campaign covers
    are the first thing somebody checks against the folder in front of them.

    The list keeps every rig, ticked or not, rather than dropping the chosen
    ones: a list that loses a row when you pick it makes the next pick land
    somewhere else.
    """
    html = _picker({'sites': ['s-1'], 'risers': []})
    assert 'Deepwater Corcovado' in html            # the chip
    assert 'data-sp-unpick="s-1"' in html           # and how to take it off
    assert 'data-sp-opt="s-1"' in html              # still in the list
    assert 'ndt-rig-opt on' in html                 # and ticked
    assert 'data-sp-opt="s-2"' in html
    assert 'data-name="noble viking"' in html       # lower-cased, for filtering
    # The rig, not the rig and its customer. In a rail this narrow the label
    # ellipsises down to the customer being invisible and the rig half read.
    assert '(Transocean)' not in html


def test_a_rig_says_how_many_joints_it_has_once_that_is_known():
    """
    Merit has no count-only call and fifty two rigs, so the number beside a
    name is what has already been read rather than what could be asked for.
    Blank until then, which is honest; a rig chosen once carries its count
    for the rest of the session, which is the case that matters.
    """
    assert 'joints' not in _picker({'sites': [], 'risers': []})
    html = _picker({'sites': [], 'risers': [], 'rig_joints': {'s-1': 147}})
    assert '147 joints' in html
    # And only for the rig it was read for.
    assert html.count('joints') == 1


def test_the_count_is_learned_from_the_rig_each_joint_names():
    """
    Counted per rig rather than as one total, so reading four rigs at once
    teaches four numbers instead of one divided four ways.
    """
    from features.ndt import page
    import features.ndt.page as mod
    from domain import Site
    state = {'sites': ['s-1', 's-2'], 'rig_joints': {},
             'risers': [{'rig': {'name': 'Deepwater Corcovado'}},
                        {'rig': {'name': 'Deepwater Corcovado'}},
                        {'rig': {'name': 'Noble Viking'}}]}
    real_ui, real_sites = mod.ui, mod.sites
    mod.ui = type('U', (), {'run_javascript': staticmethod(
        lambda *_a, **_k: None)})
    mod.sites = type('S', (), {'sites': staticmethod(lambda: [
        Site(id='s-1', name='Deepwater Corcovado'),
        Site(id='s-2', name='Noble Viking')])})
    try:
        page._learn_counts(state)
    finally:
        mod.ui, mod.sites = real_ui, real_sites
    assert state['rig_joints'] == {'s-1': 2, 's-2': 1}


def test_a_count_learned_later_goes_into_the_list_already_drawn():
    """
    The list is drawn once, so the box keeps its caret; a count learned after
    that is handed to the picker to put in place, not drawn again.
    """
    from features.ndt import page
    import features.ndt.page as mod
    from domain import Site
    told = []
    state = {'sites': ['s-1'], 'rig_joints': {},
             'risers': [{'rig': {'name': 'Noble Viking'}}],
             'picker': type('P', (), {'show_counts': staticmethod(told.append)})}
    real_sites = mod.sites
    mod.sites = type('S', (), {'sites': staticmethod(lambda: [
        Site(id='s-1', name='Deepwater Corcovado'),
        Site(id='s-2', name='Noble Viking')])})
    try:
        page._learn_counts(state)
    finally:
        mod.sites = real_sites
    assert told == [{'s-2': 1}]


def test_the_whole_roster_is_drawn_so_typing_never_asks_the_server():
    """
    Filtering in Python redraws the list and takes the caret with it, which
    is what the analytics rig menu did. Worse here: redrawing the box to open
    the list destroyed the input somebody had just clicked into, so the list
    opened, the focus went, and typing did nothing at all.
    """
    html = _picker({'sites': [], 'risers': []})
    assert html.count('ndt-rig-opt') == 2           # every rig, unfiltered
    assert 'data-sp-filter' in html                 # the box that filters them
    assert 'hidden' in html                         # shut until focused


def test_the_picker_says_so_when_nothing_is_chosen():
    html = _picker({'sites': [], 'risers': []})
    assert 'Nothing can be matched' in html
    assert 'ndt-rig-opt on' not in html


def test_the_skeleton_draws_the_whole_shape():
    """
    A page that shows a heading and then stops reads as one that failed
    halfway through loading, and the eye goes looking for what went wrong.
    """
    from features.ndt import report
    bones = report.skeleton_rows(6)
    assert bones.count('ndt-jrow') == 6
    assert bones.count('ndt-pair') == 24          # four tubes on each
    assert bones.count('ndt-chip') == 18          # three places on each
    assert 'BOX' in bones and 'PIN' in bones


# -- the table's own heading ----------------------------------------------

def test_the_heading_says_how_many_joints_and_how_many_got_through():
    from features.ndt import page
    assert page._joints_note(31, 31) == '31 joints'
    assert page._joints_note(1, 1) == '1 joint'
    assert page._joints_note(10, 31) == '10 of 31 joints'


def test_the_search_is_remembered_without_redrawing_the_table():
    """
    The browser has already hidden the rows by the time the server hears
    about it. Drawing again here would undo the very thing that was just
    done, and take the caret in the search box with it.

    The server is told so that a redraw for some other reason -- a joint
    opened, a correction made -- comes back filtered the same way.
    """
    from features.ndt import page
    import features.ndt.page as mod
    drawn = []
    real = mod._draw
    mod._draw = lambda st: drawn.append(st)
    try:
        state = {}
        page._noted(state, 'look', 'ams-01')
        page._noted(state, 'hide_done', True)
    finally:
        mod._draw = real
    assert state == {'look': 'ams-01', 'hide_done': True}
    assert drawn == [], 'the browser is already showing it'


# -- what did not count ----------------------------------------------------

def test_the_section_says_how_much_did_not_count_and_how_much_is_put_right():
    from features.ndt import page
    assert page._aside_note(9, 0) == '9 files did not count'
    assert page._aside_note(1, 0) == '1 file did not count'
    assert page._aside_note(8, 1) == '8 files did not count · 1 put right'


def test_a_correction_taken_back_off_by_the_index_it_carried():
    """
    Guarded rather than trusted: the row was drawn against a list a redraw may
    since have replaced, so a stale click has to do nothing rather than undo
    whichever file now holds that place.
    """
    from features.ndt import page
    import features.ndt.page as mod
    from features.ndt import edits as corrections
    fixes = corrections.Edits()
    fixes.dropped.add('a/notes.txt')
    state = {'asides': [SimpleNamespace(filename='a/notes.txt')],
             'edits': fixes}
    again = []
    real = mod._rematch
    mod._rematch = lambda st: again.append(st)
    try:
        page._undo_one(state, '4')          # nothing at that index
        assert fixes.dropped == {'a/notes.txt'}
        assert again == []
        page._undo_one(state, None)         # nothing at all
        assert fixes.dropped == {'a/notes.txt'}
        page._undo_one(state, '0')
        assert fixes.dropped == set()
        assert len(again) == 1
    finally:
        mod._rematch = real


# -- the two forms ---------------------------------------------------------

def test_the_choices_are_chips_that_say_which_question_they_answer():
    """
    Chips rather than a select, and markup rather than widgets. Four hundred
    joints behind a drop-down is four hundred options to scroll past; as
    widgets they could not be drawn at all, which is the shape that stalled
    this page once already.
    """
    from features.ndt import page
    html = page._picks({'a': 'AMS-001', 'b': 'AMS-002'}, 'b', 'joint')
    assert 'data-ndt-field="joint"' in html
    assert html.count('ndt-pick"') == 1          # the one not chosen
    assert 'ndt-pick on"' in html                # and the one that is
    assert 'data-name="ams-001"' in html         # lower cased, for filtering
    assert '<select' not in html and 'q-select' not in html


def test_read_it_anyway_with_nothing_said_keeps_the_file_as_it_is():
    """
    The answer when the parser set a file aside over a practice word: it is
    read as its own name has it, rather than moved onto some other joint.
    """
    from features.ndt import page
    import features.ndt.page as mod
    from features.ndt import edits as corrections
    fixes = corrections.Edits()
    fixes.dropped.add('a/one.scn')
    state = {'fixing': SimpleNamespace(filename='a/one.scn'), 'edits': fixes,
             'picking': {}, 'fix_dialog': None}
    real = mod._rematch
    mod._rematch = lambda st: None
    try:
        page._fix_done(state, 'keep')
    finally:
        mod._rematch = real
    assert fixes.kept == {'a/one.scn'}
    assert fixes.dropped == set(), 'reading it undoes leaving it out'


def test_the_form_applies_what_its_chips_were_told():
    from features.ndt import page
    import features.ndt.page as mod
    from features.ndt import edits as corrections
    fixes = corrections.Edits()
    state = {'fixing': SimpleNamespace(filename='a/one.scn'), 'edits': fixes,
             'picking': {'joint': 'AMS-041', 'line': 'KL'},
             'fix_dialog': None}
    real = mod._rematch
    mod._rematch = lambda st: None
    try:
        page._fix_done(state, 'keep')
        assert fixes.joint == {'a/one.scn': 'AMS-041'}
        assert fixes.what == {'a/one.scn': 'KL'}
        assert fixes.kept == set(), 'it was placed, not merely kept'
        page._fix_done(state, 'undo')
        assert not fixes
        page._fix_done(state, 'out')
        assert fixes.dropped == {'a/one.scn'}
    finally:
        mod._rematch = real


def test_placing_a_joint_keeps_or_clears_what_was_picked():
    from features.ndt import page
    import features.ndt.page as mod
    from features.ndt import edits as corrections
    fixes = corrections.Edits()
    state = {'edits': fixes, 'riser_for': 'AMS-083', 'riser_dialog': None,
             'picking': {'riser': 'r-9'}}
    real = mod._rematch
    mod._rematch = lambda st: None
    try:
        page._riser_done(state, 'keep')
        assert fixes.riser == {'AMS-083': 'r-9'}
        page._riser_done(state, 'clear')
        assert fixes.riser == {}
        # Nothing picked and "use this joint" pressed is not a correction.
        state['picking'] = {'riser': ''}
        page._riser_done(state, 'keep')
        assert fixes.riser == {}
    finally:
        mod._rematch = real


def test_a_chip_is_remembered_without_redrawing_the_form():
    """
    The browser has already lit it. Redrawing would rebuild the dialog around
    the click that opened it and lose whatever else had been chosen.
    """
    from features.ndt import page
    state = {}
    page._picked(state, {'field': 'joint', 'value': 'AMS-041'})
    page._picked(state, {'field': 'line', 'value': ''})
    assert state['picking'] == {'joint': 'AMS-041', 'line': ''}
    page._picked(state, 'not a dict')
    assert state['picking'] == {'joint': 'AMS-041', 'line': ''}


# -- hidden has to mean hidden --------------------------------------------

def _no_media(css: str) -> str:
    """
    The stylesheet without its media blocks.

    A class restated inside one is an override at a width, which is the point
    of it. Only two rules at the same level are the accident worth catching.
    """
    out, at = [], 0
    while at < len(css):
        found = css.find('@media', at)
        if found < 0:
            out.append(css[at:])
            break
        out.append(css[at:found])
        depth, scan = 0, css.find('{', found)
        if scan < 0:
            break
        while scan < len(css):
            if css[scan] == '{':
                depth += 1
            elif css[scan] == '}':
                depth -= 1
                if depth == 0:
                    break
            scan += 1
        at = scan + 1
    return ''.join(out)


def _bare_css(css: str) -> str:
    """
    The stylesheet alone: no comments, no tags.

    The comments are prose and full of dots, and the block arrives wrapped in
    a <style> tag which reads as part of the first selector.
    """
    import re
    css = re.sub(r'/\*.*?\*/', ' ', css, flags=re.S)
    return re.sub(r'</?style[^>]*>', ' ', css)


def test_everything_the_browser_hides_is_told_to_disappear():
    """
    `hidden` works by the browser's own `[hidden] { display: none }`, and any
    author rule setting `display` outranks it. Half the things this page
    hides carry their own display -- a row is a grid, a joint in a picker is
    a flex -- so marking them hidden set a property and changed nothing on
    screen. Both searches looked as though they filtered and did not.

    Worse, it was checked by reading the property rather than the rendering,
    so the check agreed with the bug. This reads the stylesheet instead.
    """
    import re
    from features.ndt import report
    from ui import sitepicker

    # The page loads both: its own rules, and the shared rig picker's.
    css = _bare_css(report.CSS + sitepicker.CSS)
    # Every class the wiring sets `hidden` on, or renders with a hidden
    # attribute. Add to this when something new is hidden, which is the whole
    # point of the test.
    hides = ['ndt-jrow', 'ndt-jopen', 'ndt-pick', 'ndt-rig-opt',
             'ndt-file-row', 'ndt-run', 'ndt-nohit', 'ndt-picks-none',
             'ndt-rig-none', 'ndt-rig-list']
    told = set()
    for rule in re.findall(r'([^{}]+)\{[^{}]*display:\s*none\s*!important',
                           css):
        told.update(re.findall(r'\.([\w-]+)\[hidden\]', rule))
    for one in hides:
        assert one in told, f'.{one} can be hidden and never disappears'


def test_the_rule_is_not_a_blanket_one():
    """
    A bare [hidden] { display: none !important } was tried first and
    collapsed Quasar's own dialogs to nothing: an app this size has parts
    that rely on outranking the browser's default themselves.
    """
    import re
    from features.ndt import report
    from ui import sitepicker

    for rule in re.findall(r'([^{}]+)\{[^{}]*display:\s*none\s*!important',
                           _bare_css(report.CSS + sitepicker.CSS)):
        for one in rule.split(','):
            one = one.strip()
            if not one:
                continue
            assert one.startswith('.'), \
                f'{one!r} reaches past this page'


# -- what the code review turned up ---------------------------------------

def test_the_accounting_line_counts_each_file_once():
    """
    `seen` is the pile after both the ignored folders and the files dropped
    by hand have gone, so subtracting it alone counted the hand-dropped ones
    twice: three files with one dropped read "2 of 2 accounted for, 1 in
    folders you left out, 1 left out by hand" -- one file twice, and a folder
    rule nobody made. The brief calls this line load bearing and it had no
    test at all.
    """
    from features.ndt import gather
    from features.ndt import edits as corrections

    fixes = corrections.Edits()
    fixes.dropped.add('P/JUNK/notes.txt')
    names = ['P/A/AMS-001-MW.scn', 'P/A/AMS-001-MW.csv', 'P/JUNK/notes.txt']
    found = gather.gather(names, fixes)

    assert found.seen == 2, 'the pile after both kinds of leaving out'
    assert found.dropped == 1
    skipped = len(names) - found.seen - found.dropped
    assert skipped == 0, 'no folder rule was made, so none is reported'


def test_a_folder_left_out_is_still_counted_as_one():
    """The other half: the fix must not lose the folder count."""
    from features.ndt import gather, layout
    from features.ndt import edits as corrections

    plan = layout.Plan()
    plan.skip.add('P/JUNK')
    fixes = corrections.Edits()
    fixes.dropped.add('P/A/AMS-001-MW.csv')
    names = ['P/A/AMS-001-MW.scn', 'P/A/AMS-001-MW.csv',
             'P/JUNK/a.txt', 'P/JUNK/b.txt']
    found = gather.gather(names, fixes, plan)

    skipped = len(names) - found.seen - found.dropped
    assert skipped == 2, 'both files in the ignored folder'
    assert found.dropped == 1, 'and the one dropped by hand, said once'


def test_the_chips_and_the_drop_well_do_not_share_an_attribute():
    """
    Both listeners are on the document, so choosing a folder fired the chip
    handler too: a pick with no field, and an `on` class toggled onto the
    well's own button. Nothing styled it and the server ignored the blank
    field, so it did no harm yet, which is the worst kind of collision to
    leave lying.
    """
    from features.ndt import dropzone, page, report

    well = dropzone._SCRIPT + dropzone.CSS
    chips = page._picks({'a': 'AMS-001'}, '', 'joint')

    assert 'data-ndt-pick' in well, 'the well still claims its own'
    assert 'data-ndt-pick' not in chips
    assert 'data-ndt-chip' in chips
    # And the shared handler reads the chips by the name only they carry.
    assert "closest('[data-ndt-chip]')" in report.WIRING
    assert "closest('[data-ndt-pick]')" not in report.WIRING


def test_no_class_is_defined_twice_with_different_rules():
    """
    `.ndt-aside-why` was the paragraph above the list and the reason on a
    row. The row's rule -- one line, ellipsised -- won, and truncated the
    paragraph.
    """
    import re
    from features.ndt import report

    css = _no_media(_bare_css(report.CSS))
    seen = {}
    for rule in re.findall(r'([^{}]*)\{([^{}]*)\}', css):
        selector, body = rule[0].strip(), rule[1]
        # Single-class rules only: the compound ones are deliberate overrides.
        if not re.fullmatch(r'\.[\w-]+', selector):
            continue
        if selector in seen and seen[selector] != body.strip():
            raise AssertionError(
                f'{selector} is defined twice with different rules; the '
                f'second silently wins')
        seen[selector] = body.strip()
