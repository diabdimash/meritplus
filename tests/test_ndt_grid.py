"""
The joints as one row each.

The table this replaces gave every joint four rows. That is honest and it does
not scale: 225 joints is 900 rows, and "which joints are finished" is answered
by scrolling past every one that is.

What is asserted here is the encoding, because the encoding is the whole idea.
A letter says which file, a number says how many arrived, and a colour says
whether the pair is complete. A gap has to be visible without reading
anything.
"""

import re
from types import SimpleNamespace

from features.ndt import gather, grid


def joint(files):
    got = gather.gather(files)
    return [SimpleNamespace(joint=j, placed=False, riser=None,
                            how='no rig chosen') for j in got.joints]


def badges(html):
    """The badge text and state, in order."""
    return re.findall(r'class="ndt-b (\w+)">([SD]\d*)<', html)


# -- what a cell says ------------------------------------------------------

def test_a_finished_tube_reads_as_a_pair_that_is_in():
    html = grid.rows(joint(['AMS-1-MW.scn', 'AMS-1-MW.csv']))
    assert ('both', 'S1') in badges(html)
    assert ('both', 'D1') in badges(html)


def test_a_scan_with_no_export_says_which_half_is_missing():
    """The whole point: the gap is visible without reading anything."""
    html = grid.rows(joint(['AMS-1-MW.scn']))
    got = badges(html)
    assert ('half', 'S1') in got        # the one that came
    assert ('gone', 'D') in got         # the one that did not, and no number


def test_an_export_with_no_scan_is_the_same_problem_the_other_way():
    got = badges(grid.rows(joint(['AMS-1-MW.csv'])))
    assert ('half', 'D1') in got and ('gone', 'S') in got


def test_a_tube_with_nothing_reads_as_nothing():
    html = grid.rows(joint(['AMS-1-MW.scn', 'AMS-1-MW.csv']))
    got = badges(html)
    # the other three tubes never arrived
    assert got.count(('gone', 'S')) == 3 and got.count(('gone', 'D')) == 3


def test_the_number_is_how_many_arrived():
    """A tube scanned twice says S2, which the old table said in a footnote."""
    html = grid.rows(joint(['AMS-1-MW.scn', 'AMS-1-MW-S2.scn',
                            'AMS-1-MW.csv']))
    assert ('both', 'S2') in badges(html)


def test_every_joint_has_four_tubes_whether_or_not_it_has_files():
    html = grid.rows(joint(['AMS-1-MW.scn']))
    assert html.count('ndt-pair') == 4


# -- how the joint reads ---------------------------------------------------

def test_the_dot_shows_the_worst_of_the_four():
    """A joint one export short must not look finished."""
    whole = ['AMS-1-%s.%s' % (w, e) for w in gather.OWED
             for e in ('scn', 'csv')]
    assert 'ndt-dot done' in grid.rows(joint(whole))
    assert 'ndt-dot part' in grid.rows(joint(whole[:-1]))
    assert 'ndt-dot none' in grid.rows(joint(['AMS-1-MW.scn']))


def test_welds_are_three_places_in_the_same_row():
    html = grid.rows(joint(['AMS-1-BOX-GW.wld']))
    assert html.count('ndt-chip') == 3
    assert html.count('ndt-chip on') == 1


def test_the_places_run_along_the_joint_not_alphabetically():
    html = grid.rows(joint(['AMS-1-MW.scn']))
    order = re.findall(r'ndt-chip[^"]*">(\w+)<', html)
    assert order == ['BOX', 'MID', 'PIN']


# -- opening one -----------------------------------------------------------

def test_a_closed_joint_carries_no_detail():
    assert 'ndt-jopen' not in grid.rows(joint(['AMS-1-MW.scn']))


def test_an_opened_joint_names_every_file_and_every_gap():
    shown = joint(['AMS-1-MW.scn', 'AMS-1-MW.csv', 'AMS-1-BOX-GW.wld'])
    html = grid.rows(shown, opened={'AMS-1'})
    assert 'ndt-jopen' in html
    assert 'AMS-1-MW.scn' in html and 'AMS-1-MW.csv' in html
    assert 'AMS-1-BOX-GW.wld' in html
    assert html.count('none') >= 3          # the tubes that never came


def test_an_opened_weld_says_not_exported_rather_than_missing():
    """A weld has no data export and never did. Red there is a false alarm."""
    html = grid.rows(joint(['AMS-1-BOX-GW.wld']), opened={'AMS-1'})
    assert 'not exported' in html


def test_the_spare_files_are_named_when_a_joint_is_opened():
    html = grid.rows(joint(['AMS-1-MW.scn', 'AMS-1-MW-S2.scn']),
                     opened={'AMS-1'})
    assert 'AMS-1-MW.scn' in html and 'AMS-1-MW-S2.scn' in html


def test_only_the_opened_joint_pays_for_its_detail():
    shown = joint(['AMS-1-MW.scn', 'AMS-2-MW.scn'])
    assert grid.rows(shown, opened={'AMS-1'}).count('ndt-jopen') == 1


# -- the size it was built for ---------------------------------------------

def test_two_hundred_joints_is_two_hundred_rows():
    files = [f'AMS-{n:03d}-{w}.{e}' for n in range(1, 226)
             for w in gather.OWED for e in ('scn', 'csv')]
    shown = joint(files)
    html = grid.rows(shown)
    assert len(shown) == 225
    assert html.count('ndt-jrow') == 225
    assert html.count('ndt-pair') == 900


def test_nothing_in_a_filename_can_break_the_markup():
    """
    A joint id reaches the markup in three places and a filename in one more.
    All of it comes off a disk somebody else filled.
    """
    shown = joint(['AM<S>-1-MW.scn'])
    assert shown, 'the name must still parse, or this proves nothing'
    html = grid.rows(shown, opened={shown[0].joint.id})
    assert '<script' not in html
    assert 'AM&lt;S&gt;-1' in html
    assert '<S>' not in html
