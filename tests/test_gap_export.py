"""
The workbook: what it contains, and what it must not quietly leave out.
"""

import copy
import io
import json
import pathlib
from datetime import datetime

from openpyxl import load_workbook

from features.gap import compare, export

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
DETAIL = json.loads((FIXTURES / 'get_inspection_full.json').read_text())

A_RISER = {'id': 'r1', 'jointNumber': 'AMS-106', 'serialNumber': '2009-10632',
           'site': {'name': 'Deepwater Luanda'}}
WHEN = datetime(2026, 1, 8, 9, 30)


def graded(**grades):
    out = copy.deepcopy(DETAIL)
    body = out.get('data', out)
    body = body.get('inspection', body)
    holds = {'ariserHardware': ('box', 'ariserHardware'),
             'chokeLine': ('box', 'chokeLine'),
             'buoyancy': ('mainTube', 'buoyancy')}
    for key, grade in grades.items():
        where, sub = holds[key]
        body['components'][where]['subComponents'][sub]['condition'] = \
            {'id': str(grade)}
    return out


def a_gap(**kw):
    latest = compare.Seen('i2', datetime(2026, 1, 8), 'Major', 'CONFIRMED')
    previous = compare.Seen('i1', datetime(2024, 3, 12), 'Major', 'CONFIRMED')
    return compare.compare(A_RISER, latest, previous,
                           graded(**kw.get('now', {})),
                           graded(**kw.get('then', {})))


def book_of(gaps, lone=(), site='Deepwater Luanda'):
    blob = export.write(site, list(gaps), list(lone), now=WHEN)
    return load_workbook(io.BytesIO(blob))


def rows_of(page):
    return [[c.value for c in row] for row in page.iter_rows(min_row=2)]


def test_every_sheet_a_reader_needs_is_there():
    book = book_of([a_gap(now={'ariserHardware': 4},
                          then={'ariserHardware': 2})])
    assert book.sheetnames == ['What this is', 'Joints', 'Changes',
                               'Not compared']


def test_the_cover_explains_what_a_grade_of_nought_means():
    """
    A file found on a desktop in three months has to explain itself, and
    the one thing a reader can get wrong is the hole in the scale.
    """
    book = book_of([a_gap(now={'ariserHardware': 0},
                          then={'ariserHardware': 4})])
    said = ' '.join(str(c.value or '')
                    for row in book['What this is'].iter_rows()
                    for c in row)
    assert 'Access Not Permitted' in said
    assert 'has not been looked at' in said
    assert 'Confirmed only' in said


def test_a_joint_gets_one_row_with_its_counts_and_its_headline():
    gap = a_gap(now={'ariserHardware': 4, 'chokeLine': 5},
                then={'ariserHardware': 2, 'chokeLine': 4})
    page = book_of([gap])['Joints']
    assert [c.value for c in page[1]][:2] == ['Joint', 'Serial']
    row = rows_of(page)[0]
    assert row[0] == 'AMS-106'
    assert row[2] == datetime(2024, 3, 12) and row[4] == datetime(2026, 1, 8)
    assert row[6] == gap.days_between
    assert row[8] == 2, 'two parts worse'
    assert row[15] == gap.headline


def test_the_changes_sheet_leaves_out_the_parts_that_did_not_move():
    """
    Unchanged parts are the bulk of any inspection and none of them is why
    somebody opened the file. The Joints sheet counts them.
    """
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    rows = rows_of(book_of([gap])['Changes'])
    verdicts = {row[7] for row in rows}
    assert 'Unchanged' not in verdicts
    assert 'Worse' in verdicts
    moved = [s for s in gap.shifts if s.verdict != compare.SAME]
    assert len(rows) == len(moved)


def test_a_part_nobody_could_reach_is_named_that_and_not_subtracted():
    gap = a_gap(now={'ariserHardware': 0}, then={'ariserHardware': 4})
    row = next(r for r in rows_of(book_of([gap])['Changes'])
               if r[3] == 'Riser Hardware')
    assert row[4] == '4' and row[5] == 'not reached'
    assert row[6] is None, 'no number of grades moved'
    assert row[7] == 'Not reached this time'


def test_the_inspectors_own_words_travel_with_the_grade():
    """A grade without the note sends somebody back into Merit to ask why."""
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    row = next(r for r in rows_of(book_of([gap])['Changes'])
               if r[3] == 'Riser Hardware')
    assert 'Corrosion on fasteners' in str(row[8])


def test_the_joints_that_could_not_be_compared_are_written_down():
    lone = [compare.Lone('r9', 'AMS-9', 'S9', 'Deepwater Luanda',
                         compare.Seen('i9', datetime(2025, 5, 1), 'Annual',
                                      'CONFIRMED'))]
    rows = rows_of(book_of([a_gap()], lone)['Not compared'])
    assert rows[0][0] == 'AMS-9'
    assert rows[0][2] == 'one inspection only'
    assert rows[0][3] == datetime(2025, 5, 1)


def test_the_worst_joints_are_written_first():
    big = a_gap(now={'ariserHardware': 5}, then={'ariserHardware': 1})
    small = a_gap(now={'ariserHardware': 3}, then={'ariserHardware': 2})
    quiet = a_gap()
    rows = rows_of(book_of([quiet, small, big])['Joints'])
    assert [row[8] for row in rows] == [1, 1, 0]
    assert rows[0][15].startswith('Riser Hardware 1 to 5')


def test_the_filename_carries_the_site_and_the_moment():
    name = export.filename('Deepwater Luanda (DSL) - Onshore', WHEN)
    assert name == 'inspection-gaps-Deepwater_Luanda-20260108-0930.xlsx'
    assert export.filename('', WHEN).startswith('inspection-gaps-site-')


def test_nothing_is_written_that_was_not_handed_over():
    """
    The page passes the ticked joints and this writes those. An export
    quietly holding more than the screen did is how two people end up
    arguing from one filename.
    """
    kept = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    book = book_of([kept])
    assert len(rows_of(book['Joints'])) == 1
    assert {row[0] for row in rows_of(book['Changes'])} == {'AMS-106'}
