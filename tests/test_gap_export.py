"""
The workbook: what it contains, and what it must not quietly leave out.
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
         'buoyancy': ('mainTube', 'buoyancy')}


def graded(notes=None, **grades):
    out = copy.deepcopy(DETAIL)
    body = out.get('data', out)
    body = body.get('inspection', body)
    for key, grade in grades.items():
        where, sub = HOLDS[key]
        subs = body['components'][where]['subComponents']
        subs[sub]['condition'] = {'id': str(grade)}
    for key, said in (notes or {}).items():
        where, sub = HOLDS[key]
        body['components'][where]['subComponents'][sub]['notes'] = said
    return out


def named(envelope, component, name):
    """Rename a component the way Merit renames it between inspections."""
    body = envelope.get('data', envelope)
    body = body.get('inspection', body)
    body['components'][component]['name'] = name
    return envelope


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
    assert [c.value for c in page[1]][:3] == ['Joint', 'Serial', 'Site']
    row = rows_of(page)[0]
    assert row[0] == 'AMS-106'
    assert row[2] == 'Deepwater Luanda', 'which rig it is on'
    assert row[3] == datetime(2024, 3, 12) and row[5] == datetime(2026, 1, 8)
    assert row[7] == gap.days_between
    assert row[9] == 2, 'two parts worse'
    assert row[16] == (gap.welds or None), 'welds passed over, blank at none'
    assert row[17] == gap.headline


def test_the_changes_sheet_leaves_out_the_parts_that_did_not_move():
    """
    Unchanged parts are the bulk of any inspection and none of them is why
    somebody opened the file. The Joints sheet counts them.
    """
    gap = a_gap(now={'ariserHardware': 4}, then={'ariserHardware': 2})
    rows = rows_of(book_of([gap])['Changes'])
    verdicts = {row[8] for row in rows}
    assert 'Unchanged' not in verdicts
    assert 'Worse' in verdicts
    moved = [s for s in gap.shifts if s.verdict != compare.SAME]
    assert len(rows) == len(moved)


def test_a_part_nobody_could_reach_is_named_that_and_not_subtracted():
    gap = a_gap(now={'ariserHardware': 0}, then={'ariserHardware': 4})
    row = next(r for r in rows_of(book_of([gap])['Changes'])
               if r[4] == 'Riser Hardware')
    assert row[5] == '4' and row[6] == 'not reached'
    assert row[7] is None, 'no number of grades moved'
    assert row[8] == 'Not reached this time'


def test_both_inspectors_words_travel_with_the_grades():
    """
    A grade without the note sends somebody back into Merit to ask why, and
    the newest note alone does not say what changed.
    """
    gap = a_gap(now={'ariserHardware': 4,
                     'notes': {'ariserHardware': 'crack, 40mm, monitored'}},
                then={'ariserHardware': 2,
                      'notes': {'ariserHardware': 'slight crack'}})
    book = book_of([gap])
    assert [c.value for c in book['Changes'][1]][9:11] == [
        'Inspector notes, previous', 'Inspector notes, latest']
    row = next(r for r in rows_of(book['Changes'])
               if r[4] == 'Riser Hardware')
    assert row[9] == 'slight crack'
    assert row[10] == 'crack, 40mm, monitored'


def test_a_component_spelled_two_ways_is_one_row_not_two():
    """
    The live bug: "Main Tube" on one inspection against "Main-Tube" on the
    other split one component in two, and every part of it was reported
    twice -- once as newly recorded, once as no longer recorded.
    """
    gap = compare.compare(
        A_RISER, compare.Seen('i2', datetime(2026, 1, 8)),
        compare.Seen('i1', datetime(2024, 3, 12)),
        named(graded(buoyancy=3), 'mainTube', 'Main Tube'),
        named(graded(buoyancy=5), 'mainTube', 'Main-Tube'))
    rows = [r for r in rows_of(book_of([gap])['Changes'])
            if r[4] == 'Buoyancy Module']
    assert len(rows) == 1
    assert rows[0][3] == 'Main Tube'
    assert (rows[0][5], rows[0][6]) == ('5', '3')


def test_the_joints_that_could_not_be_compared_are_written_down():
    lone = [compare.Lone('r9', 'AMS-9', 'S9', 'Deepwater Luanda',
                         compare.Seen('i9', datetime(2025, 5, 1), 'Annual',
                                      'CONFIRMED'))]
    rows = rows_of(book_of([a_gap()], lone)['Not compared'])
    assert rows[0][0] == 'AMS-9'
    assert rows[0][2] == 'Deepwater Luanda'
    assert rows[0][3] == 'one inspection only'
    assert rows[0][4] == datetime(2025, 5, 1)


def test_the_worst_joints_are_written_first():
    big = a_gap(now={'ariserHardware': 5}, then={'ariserHardware': 1})
    small = a_gap(now={'ariserHardware': 3}, then={'ariserHardware': 2})
    quiet = a_gap()
    rows = rows_of(book_of([quiet, small, big])['Joints'])
    assert [row[9] for row in rows] == [1, 1, 0]
    assert rows[0][17].startswith('Riser Hardware 1 to 5')


def test_the_filename_carries_the_site_and_the_moment():
    name = export.filename('Deepwater Luanda (DSL) - Onshore', WHEN)
    assert name == 'inspection-gaps-Deepwater_Luanda-20260108-0930.xlsx'
    assert export.filename('', WHEN).startswith('inspection-gaps-site-')


def test_several_sites_are_counted_rather_than_spelled_out_in_the_name():
    """The cover sheet holds the names; a filename nobody can read is worse
    than a count."""
    name = export.filename('Deepwater Luanda, Brava Star, Ocean King', WHEN)
    assert name == 'inspection-gaps-3-sites-20260108-0930.xlsx'


def test_the_changes_sheet_walks_a_joint_box_body_pin():
    """
    The same order as the panel, so the sheet and the screen read the same
    way round for anybody holding both.
    """
    gap = a_gap(now={'ariserHardware': 4, 'buoyancy': 5},
                then={'ariserHardware': 2, 'buoyancy': 3})
    seen = [row[3] for row in rows_of(book_of([gap])['Changes'])]
    assert seen == ['Box-End', 'Main Tube']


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


def test_the_cover_names_every_site_it_covers():
    book = book_of([a_gap()], site='Deepwater Luanda, Brava Star')
    said = ' '.join(str(c.value or '')
                    for row in book['What this is'].iter_rows() for c in row)
    assert 'Deepwater Luanda, Brava Star' in said


def test_the_cover_says_what_was_left_out_of_the_comparison():
    """
    Welds are the only thing left out, and the cover says so. Every other
    part the inspection carries is listed, graded or not, so this holds the
    same parts the inspection form does -- a row in one and missing from
    the other is a person checking whether they misread it.
    """
    said = ' '.join(str(c.value or '')
                    for row in book_of([a_gap()])['What this is'].iter_rows()
                    for c in row)
    assert 'Weld conditions' in said
    assert 'listed, graded or not' in said
