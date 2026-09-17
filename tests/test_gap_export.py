"""
The workbook: one sheet, joints down and lines across.

It was four sheets with a change to a row, which turns forty joints into
six hundred and answers a question nobody asks. These are mostly about the
shape rather than the styling: a joint is a row, a line is a column, a cell
is a condition and nothing deeper, and the joints the report says nothing
about are on the sheet somebody is reading.
"""

import copy
import io
import json
import pathlib
from datetime import datetime

from openpyxl import load_workbook

from domain import comparison as compare
from features.gap import export

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
DETAIL = json.loads((FIXTURES / 'get_inspection_full.json').read_text())

A_RISER = {'id': 'r1', 'jointNumber': 'AMS-106', 'serialNumber': '2009-10632',
           'site': {'name': 'Deepwater Luanda'}}
WHEN = datetime(2026, 1, 8, 9, 30)

HOLDS = {'ariserHardware': ('box', 'ariserHardware'),
         'chokeLine': ('box', 'chokeLine'),
         'buoyancy': ('mainTube', 'buoyancy'),
         'killLine': ('pin', 'killLine')}


def graded(notes=None, **grades):
    out = copy.deepcopy(DETAIL)
    body = out.get('data', out)
    body = body.get('inspection', body)
    for key, grade in grades.items():
        where, sub = HOLDS[key]
        subs = body['components'][where]['subComponents']
        if grade is None:
            subs.pop(sub, None)
            continue
        subs[sub]['condition'] = {'id': str(grade)}
    for key, said in (notes or {}).items():
        where, sub = HOLDS[key]
        body['components'][where]['subComponents'][sub]['notes'] = said
    return out


def a_gap(riser=None, **kw):
    latest = compare.Seen('i2', datetime(2026, 1, 8), 'Major', 'CONFIRMED')
    previous = compare.Seen('i1', datetime(2024, 3, 12), 'Major', 'CONFIRMED')
    return compare.compare(riser or A_RISER, latest, previous,
                           graded(**kw.get('now', {})),
                           graded(**kw.get('then', {})))


def book_of(gaps, lone=(), site='Deepwater Luanda', confirmed_only=True):
    blob = export.write(site, list(gaps), list(lone),
                        confirmed_only=confirmed_only, now=WHEN)
    return load_workbook(io.BytesIO(blob))


def grid(page):
    """Every cell's value, by (row, column)."""
    return {(c.row, c.column): c.value
            for row in page.iter_rows() for c in row}


def head_row(page) -> int:
    """The row the column names are on."""
    for row in page.iter_rows():
        for cell in row:
            if cell.value == 'Joint':
                return cell.row
    raise AssertionError('no heading row')


def named(page):
    """Column number by column name, on the heading row."""
    return {cell.value: cell.column
            for cell in page[head_row(page)] if cell.value}


def intro(page) -> str:
    return ' '.join(str(page.cell(row=n, column=1).value or '')
                    for n in range(1, head_row(page)))


# -- one tab ------------------------------------------------------------------

def test_there_is_one_sheet_and_it_is_the_analysis():
    """Four tabs meant three of them were somewhere else."""
    book = book_of([a_gap(now={'ariserHardware': 4},
                          then={'ariserHardware': 2})])
    assert book.sheetnames == ['Gap analysis']


def test_the_first_rows_say_what_this_is_and_nothing_more():
    """
    Two lines, not four. The two that went explained the grade scale and
    the rules, and a paragraph merged across twenty columns is a wall
    somebody scrolls past to reach the table.
    """
    page = book_of([a_gap(now={'ariserHardware': 0},
                          then={'ariserHardware': 4})])['Gap analysis']
    said = intro(page)
    assert 'Inspection gap analysis' in said
    assert 'Deepwater Luanda' in said
    assert 'joints compared' in said
    assert 'confirmed inspections only' in said
    assert 'Access Not Permitted' not in said, 'the wall is gone'
    assert 'Merit grades 1' not in said
    # Two title lines, a blank, the component row, then the names.
    assert head_row(page) == 5, 'the table starts near the top'


def test_the_rules_are_said_when_they_are_loosened():
    said = intro(book_of([a_gap()], confirmed_only=False)['Gap analysis'])
    assert 'pending and draft' in said


# -- a joint a row, a line a column -------------------------------------------

def test_a_joint_is_a_row_and_a_line_is_a_column():
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    page = book_of([gap])['Gap analysis']
    where = named(page)
    assert list(where)[:4] == ['Joint', 'Serial', 'Previous', 'Latest']
    assert 'Worse' not in where, (
        'the cells say which lines moved and the fill says which way, so a '
        'column totalling them was a number beside its own working')
    assert 'Riser Hardware' in where and 'Choke Line' in where
    first = head_row(page) + 1
    assert page.cell(row=first, column=where['Joint']).value == 'AMS-106'
    assert page.cell(row=first, column=where['Serial']).value == '2009-10632'
    assert page.cell(row=first,
                     column=where['Previous']).value == datetime(2024, 3, 12)
    assert page.cell(row=first,
                     column=where['Latest']).value == datetime(2026, 1, 8)


def test_the_columns_run_box_end_then_body_then_pin_end():
    """However Merit happened to order its record."""
    page = book_of([a_gap()])['Gap analysis']
    groups = [page.cell(row=head_row(page) - 1, column=n).value
              for n in range(1, page.max_column + 1)]
    assert [one for one in groups if one] == ['Box-End', 'Main Tube',
                                              'Pin-End']


def test_a_line_only_one_joint_carries_still_gets_a_column():
    """And the joint without it gets a blank, which is the truthful cell."""
    without = a_gap(now={'killLine': None}, then={'killLine': None})
    page = book_of([without, a_gap()])['Gap analysis']
    where = named(page)
    assert 'Kill Line' in where
    seen = [page.cell(row=n, column=where['Kill Line']).value
            for n in (head_row(page) + 1, head_row(page) + 2)]
    assert None in seen


def test_the_worst_joints_are_at_the_top():
    big = a_gap(now={'ariserHardware': 5}, then={'ariserHardware': 1})
    small = a_gap(now={'ariserHardware': 3}, then={'ariserHardware': 2})
    page = book_of([a_gap(), small, big])['Gap analysis']
    where = named(page)
    assert page.cell(row=head_row(page) + 1,
                     column=where['Riser Hardware']).value == '1 → 5'


def test_the_joint_columns_stay_put_while_the_lines_are_read_across():
    """Frozen at the first line column, whatever the lead columns come to."""
    page = book_of([a_gap()])['Gap analysis']
    assert page.freeze_panes is not None
    assert page.freeze_panes.startswith('E'), page.freeze_panes
    assert named(page)['Joint'] == 1


# -- what a cell says ----------------------------------------------------------

def test_a_change_reads_as_the_two_grades():
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    page = book_of([gap])['Gap analysis']
    assert page.cell(row=head_row(page) + 1,
                     column=named(page)['Riser Hardware']
                     ).value == '2 → 4'


def test_unchanged_reads_as_the_grade_alone():
    """
    Written "3 to 3" it is indistinguishable at a glance from "2 to 4",
    and twenty of them on a row hide the one that matters.
    """
    page = book_of([a_gap()])['Gap analysis']
    assert page.cell(row=head_row(page) + 1,
                     column=named(page)['Choke Line']).value == '4'


def test_a_part_nobody_could_reach_says_so_and_is_not_subtracted():
    gap = a_gap(now={'ariserHardware': 0}, then={'ariserHardware': 4})
    page = book_of([gap])['Gap analysis']
    assert page.cell(row=head_row(page) + 1,
                     column=named(page)['Riser Hardware']
                     ).value == '4 → not reached'


def test_a_line_one_visit_recorded_and_the_other_did_not_says_which():
    assert export.said_in_a_cell(compare.Shift(
        'Box-End', 'Choke Line', None, 3, compare.ADDED)) == '3 (new)'
    assert export.said_in_a_cell(compare.Shift(
        'Box-End', 'Choke Line', 4, None, compare.DROPPED)) == '4 (gone)'


def test_a_line_neither_visit_recorded_is_an_empty_cell():
    assert export.said_in_a_cell(compare.Shift(
        'Box-End', 'NDT', None, None, compare.SAME)) == ''


def test_a_cell_holds_a_condition_and_nothing_deeper():
    """
    A line's readings are in the inspection form, where they can be looked
    at properly. Taking a part to pieces in a spreadsheet cell is what made
    the last workbook unreadable.
    """
    gap = a_gap(now={'ariserHardware': 4,
                     'notes': {'ariserHardware': 'Condition 4: Thrust Collar'
                                                 ' - corrosion on fasteners'}},
                then={'ariserHardware': 2})
    page = book_of([gap])['Gap analysis']
    everything = ' '.join(str(v) for v in grid(page).values() if v)
    assert 'Thrust Collar' not in everything
    assert 'corrosion' not in everything


def test_a_worsening_is_coloured_and_a_quiet_line_is_not():
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    page = book_of([gap])['Gap analysis']
    where, row = named(page), head_row(page) + 1
    worse = page.cell(row=row, column=where['Riser Hardware'])
    quiet = page.cell(row=row, column=where['Choke Line'])
    assert str(worse.fill.fgColor.rgb).endswith('F6D9D9')
    assert quiet.fill.fgColor.rgb != worse.fill.fgColor.rgb


# -- the site column, only when it says something ------------------------------

def test_one_site_needs_no_site_column():
    assert 'Site' not in named(book_of([a_gap()])['Gap analysis'])


def test_two_sites_get_one():
    elsewhere = dict(A_RISER, id='r2', jointNumber='BVS-1',
                     site={'name': 'Brava Star'})
    page = book_of([a_gap(), a_gap(elsewhere)])['Gap analysis']
    where = named(page)
    assert 'Site' in where
    seen = {page.cell(row=n, column=where['Site']).value
            for n in (head_row(page) + 1, head_row(page) + 2)}
    assert seen == {'Deepwater Luanda', 'Brava Star'}


# -- the joints it says nothing about ------------------------------------------

def test_the_joints_that_could_not_be_compared_are_on_the_same_sheet():
    """
    A table of forty joints reads as a survey of the rig, and the ones only
    ever inspected once are what makes that untrue.
    """
    lone = [compare.Lone('r9', 'AMS-9', 'S9', 'Deepwater Luanda',
                         compare.Seen('i9', datetime(2025, 5, 1), 'Annual',
                                      'CONFIRMED'))]
    values = list(grid(book_of([a_gap()], lone)['Gap analysis']).values())
    said = [v for v in values if isinstance(v, str)
            and v.startswith('Not compared')]
    assert said and '1 joints' in said[0]
    assert 'AMS-9' in values
    assert datetime(2025, 5, 1) in values


def test_no_lone_joints_means_no_footer_at_all():
    values = grid(book_of([a_gap()])['Gap analysis']).values()
    assert [v for v in values
            if isinstance(v, str) and v.startswith('Not compared')] == []


# -- the name on the file ------------------------------------------------------

def test_the_filename_carries_the_site_and_the_moment():
    name = export.filename('Deepwater Luanda (DSL) - Onshore', WHEN)
    assert name == 'inspection-gaps-Deepwater_Luanda-20260108-0930.xlsx'
    assert export.filename('', WHEN).startswith('inspection-gaps-site-')


def test_several_sites_are_counted_rather_than_spelled_out_in_the_name():
    assert export.filename('Deepwater Luanda, Brava Star, Ocean King',
                           WHEN) == 'inspection-gaps-3-sites-20260108-0930.xlsx'


def test_nothing_is_written_that_was_not_handed_over():
    """
    The page passes the ticked joints and this writes those. An export
    quietly holding more than the screen did is how two people end up
    arguing from one filename.
    """
    values = grid(book_of([a_gap()])['Gap analysis']).values()
    assert len([v for v in values if v == 'AMS-106']) == 1


def test_a_line_no_joint_recorded_gets_no_column_at_all():
    """
    Merit lists every part a riser could have, so a line nobody graded
    once still took a column -- and a reader scanned past it on every row.
    A column empty for every joint is width and nothing else.
    """
    bare = a_gap(now={'killLine': None}, then={'killLine': None})
    where = named(book_of([bare])['Gap analysis'])
    assert 'Kill Line' not in where, 'on neither visit, anywhere'
    assert 'Riser Hardware' in where, 'and the ones with a grade stay'


def test_ndt_is_not_a_column_at_all():
    """
    It is graded from scan results rather than from what an inspector can
    see, so it is left out of the comparison before it reaches here.
    """
    assert 'NDT' not in named(book_of([a_gap()])['Gap analysis'])


def test_a_line_that_got_better_is_highlighted_as_well():
    """
    Green lettering on white is invisible against a coloured row two
    columns over, and a repair is worth finding as easily as a
    deterioration: it is the evidence that something was done.
    """
    gap = a_gap(now={'ariserHardware': 2}, then={'ariserHardware': 4})
    page = book_of([gap])['Gap analysis']
    cell = page.cell(row=head_row(page) + 1,
                     column=named(page)['Riser Hardware'])
    assert cell.value == '4 \u2192 2'
    assert str(cell.fill.fgColor.rgb).endswith('E0EFE5')
    assert cell.font.color.rgb.endswith('1F6B43')


def test_the_four_things_that_can_happen_are_four_different_fills():
    """Worse, better, not reached and no longer recorded read apart."""
    seen = {}
    for name, before, after, verdict in (
            ('worse', 2, 4, compare.WORSE), ('better', 4, 2, compare.BETTER),
            ('blocked', 4, 0, compare.BLOCKED),
            ('gone', 4, None, compare.DROPPED)):
        shift = compare.Shift('Box-End', 'Choke Line', before, after, verdict)
        page = book_of([a_gap()])['Gap analysis']
        cell = page.cell(row=1, column=1)
        export._dress(cell, shift)
        seen[name] = str(cell.fill.fgColor.rgb)
    assert len(set(seen.values())) == 4, seen
