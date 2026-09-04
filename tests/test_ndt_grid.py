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


# -- what the row carries, and what it no longer does ----------------------

def test_the_row_does_not_count_its_files():
    """
    The count was a column of numbers nobody sorted by and nobody read: how
    many files a joint holds says nothing about whether it is finished, which
    is the only question the table exists to answer. The badges say how many
    of each arrived, in the cell where that means something.
    """
    shown = joint(['AMS-001-MW.scn', 'AMS-001-MW.csv'])
    assert 'ndt-jfiles' not in grid.rows(shown)
    assert 'Files' not in grid.heading('joint', False)
    assert [k for k, _ in grid.COLUMNS] == ['joint']


def test_a_tube_that_owes_something_says_so_on_the_cell():
    """
    The badges inside say which half is missing; the cell itself is tinted so
    that the gaps down a column of two hundred rows are a pattern seen before
    a single badge is read.
    """
    both = grid.rows(joint(['AMS-001-MW.scn', 'AMS-001-MW.csv']))
    half = grid.rows(joint(['AMS-002-MW.scn']))
    assert 'ndt-pair half' in half
    assert 'ndt-pair gone' in half        # the three tubes with nothing at all
    # A finished tube is left alone: there is nothing to find in it.
    assert 'ndt-pair half' not in both.split('Booster')[0].split('</div>')[0]


def test_every_row_carries_what_a_search_would_ask_it():
    """
    The search runs in the browser, so what it searches has to be in the page.
    On the server it redrew the table on every keystroke, which destroyed the
    box being typed into.
    """
    # All four tubes, both halves each: a joint is not finished because one
    # tube is.
    shown = joint([f'AMS-001-{w}.{e}' for w in gather.OWED
                   for e in ('scn', 'csv')])
    html = grid.rows(shown)
    assert 'data-ndt-row=' in html
    assert 'data-done="1"' in html          # this one is finished
    hay = re.search(r'data-hay="([^"]*)"', html).group(1)
    assert 'ams-001' in hay                 # the joint, as the files wrote it
    assert 'ams-001-mw.scn' in hay          # and the filenames themselves
    assert hay == hay.lower(), 'the browser compares against lower case'


def test_an_unfinished_row_says_that_too():
    html = grid.rows(joint(['AMS-002-MW.scn']))
    assert 'data-done="0"' in html


# -- an opened joint: one row per line ------------------------------------

def test_two_scans_at_one_place_are_one_row():
    """
    Welds are keyed by where they were taken and by their scan number, so a
    joint scanned twice at the box end grew two rows both called "Girth weld
    BOX" and somebody had to read the filenames to see they were the same
    place. What repeats is the file, not the line.
    """
    shown = joint(['AMS-001-BOX-GW-SCN1.scn', 'AMS-001-BOX-GW-SCN2.scn'])
    html = grid.detail(shown[0], shown[0].joint)
    assert html.count('Girth weld BOX') == 1
    assert 'AMS-001-BOX-GW-SCN1.scn' in html
    assert 'AMS-001-BOX-GW-SCN2.scn' in html


def test_a_second_export_is_filed_under_the_exports():
    """
    Spares were all listed under "Scan file" whatever they were, so a repeated
    .csv appeared in the scan column. On a page whose whole job is saying what
    is missing, a file in the wrong column is worse than saying nothing.
    """
    shown = joint(['AMS-001-MW.scn', 'AMS-001-MW.csv', 'AMS-001-MW-SCN2.csv'])
    html = grid.detail(shown[0], shown[0].joint)
    row = [r for r in re.findall(r'<tr>(.*?)</tr>', html, re.S)
           if 'Main Tube' in r][0]
    cells = re.findall(r'<td>(.*?)</td>', row, re.S)
    assert cells[1].count('.csv') == 0, 'no export belongs in the scan column'
    assert cells[2].count('.csv') == 2, 'both exports belong in this one'


def test_every_weld_place_gets_a_row_even_with_nothing_in_it():
    """A gap is the thing being looked for, so it has to have somewhere to be."""
    shown = joint(['AMS-001-MW.scn'])
    html = grid.detail(shown[0], shown[0].joint)
    for place in grid.PLACES:
        assert f'Girth weld {place}' in html
    assert html.count('not exported') == 3


# -- saying a joint is the wrong joint --------------------------------------

def _placed_joint(number='109', serial='SN-9', on_rig=True):
    from types import SimpleNamespace
    from features.ndt import gather, match
    names = [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]
    joint = gather.gather(names).joints[0]
    riser = (match.Riser(id='r-9', number=number, serial=serial, rig='Rig')
             if on_rig else None)
    return SimpleNamespace(joint=joint, placed=on_rig, riser=riser), joint


def test_an_opened_joint_says_which_merit_joint_it_is_and_offers_to_move():
    """
    The only way to move a joint used to be on the list of joints the roster
    could not place. A joint placed confidently and wrongly -- the filenames
    said 083, Merit meant 109 -- had nowhere to be corrected, and its files
    went onto the wrong inspection with nothing to be done.
    """
    placed, joint = _placed_joint()
    html = grid.detail(placed, joint)
    assert 'On Merit joint <b>109' in html
    assert '(SN-9)' in html
    assert 'data-ndt-riser="AMS-001"' in html
    assert 'Not this joint? Change it' in html


def test_an_unplaced_joint_says_so_and_asks_which():
    placed, joint = _placed_joint(on_rig=False)
    html = grid.detail(placed, joint)
    assert 'Not on a chosen rig' in html
    assert 'data-ndt-riser="AMS-001"' in html
    assert 'Which joint is it?' in html


def test_the_move_is_offered_in_the_opened_joint_and_not_on_the_closed_row():
    """
    On every closed row it would be two hundred buttons saying the same
    thing. It is in the joint somebody has opened to look at.
    """
    placed, joint = _placed_joint()
    shut = grid.rows([placed], opened=set())
    assert 'data-ndt-riser' not in shut
    opened = grid.rows([placed], opened={joint.id})
    assert opened.count('data-ndt-riser') == 1


def test_the_move_button_is_not_inside_the_thing_that_opens_the_row():
    """
    The browser answers whichever it finds first, and a button inside the
    row's name would open and shut the joint instead of moving it.
    """
    placed, joint = _placed_joint()
    html = grid.rows([placed], opened={joint.id})
    name_ends = html.index('</div>', html.index('data-ndt-open='))
    assert html.index('data-ndt-riser') > name_ends
