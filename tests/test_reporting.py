"""
The report engine, tested against the reports somebody actually asked for.

Four of these exist today as standalone scripts outside this app. If the
engine can produce them from a saved definition it will produce the sixty
nobody has asked for yet, and if it cannot then it is a framework rather
than a tool. So they are the acceptance tests, by name:

    all risers inspected this year
    all risers that had a major inspection this year
    latest confirmed assessment per joint
    remaining life per line, from the latest major assessment

Everything here runs against four objects in memory. The shape of a report
is where the mistakes are, and finding them should not need a rig.
"""
from datetime import datetime

import pytest

from domain.report_fields import FIELDS
from domain.reporting import (Attach, Expand, Narrow, Report, build, cells,
                              costs, group, titles)


# -- stand-ins, carrying only what a report reads -------------------------

class Riser:
    def __init__(self, id, joint_number, serial_number='S', site_name='Rig A'):
        self.id = id
        self.joint_number = joint_number
        self.serial_number = serial_number
        self.site_name = site_name
        self.status = 'NONE'


class Anomaly:
    def __init__(self, part, remaining_life=None, box=None, pin=None):
        self.part = part
        self.remaining_life = remaining_life
        self.box, self.pin = box, pin

    @property
    def worst(self):
        grades = [g for g in (self.box, self.pin) if g is not None]
        return max(grades) if grades else None


class Assessment:
    def __init__(self, id, riser_id, assessed_date, status_name='Confirmed',
                 inspection_type='Major', anomalies=(), final='MODERATE'):
        self.id = id
        self.riser_id = riser_id
        self.assessed_date = assessed_date
        self.status_name = status_name
        self.inspection_type = inspection_type
        self.anomalies = list(anomalies)
        self.present_riser_status_name = final
        self.assessor = 'K Dighe'


class Inspection:
    def __init__(self, id, riser, date, type='Annual', status='Confirmed'):
        self.id = id
        self.riser = riser
        self.date = date
        self.type = type
        self.status = status
        self.created_by = 'D Abdimash'


JAN, JUL = datetime(2026, 1, 14), datetime(2026, 7, 7)
LAST_YEAR = datetime(2025, 5, 2)

A = Riser('r-1', 'DDS1-104')
B = Riser('r-2', 'DDS1-105')
C = Riser('r-3', 'DDS1-106')
FLEET = [A, B, C]


def lines(main=6.4, choke=5.1, kill=7.8, boost=4.2):
    return [Anomaly('Main Tube', main), Anomaly('Choke Line', choke),
            Anomaly('Kill Line', kill), Anomaly('Mud Boost', boost)]


# -- the inventory stays visible ------------------------------------------

def test_a_joint_with_nothing_attached_is_still_a_row():
    """
    Stated twice in the reports this was built from, and it is the whole
    point of them: a joint with no confirmed assessment is the row somebody
    opened the report to find. Dropping it turns the answer upside down.
    """
    report = Report(name='latest', spine='risers', columns=('risers.joint_number',),
                    links=(Attach('assessments', on='riser_id',
                                  reduce='latest', by='assessed_date'),))
    held = group([Assessment('a-1', 'r-1', JAN)], on='riser_id')
    rows = build(report, FLEET, {'assessments': held})

    assert [r.spine.joint_number for r in rows] == \
        ['DDS1-104', 'DDS1-105', 'DDS1-106']
    assert rows[0].linked.get('assessments') is not None
    assert rows[1].linked.get('assessments') is None and rows[2].linked.get('assessments') is None


def test_a_report_can_be_told_to_drop_them_instead():
    report = Report(name='x', spine='risers', columns=('risers.joint_number',),
                    links=(Attach('assessments', on='riser_id',
                                  reduce='latest', by='assessed_date',
                                  required=True),))
    rows = build(report, FLEET, {'assessments': group(
        [Assessment('a', 'r-2', JAN)], 'riser_id')})
    assert [r.spine.joint_number for r in rows] == ['DDS1-105']


# -- "all risers inspected this year" -------------------------------------

INSPECTED_THIS_YEAR = Report(
    name='Risers inspected this year',
    spine='risers',
    links=(Attach('inspections', on='riser.id',
                  where=(Narrow('date', year=2026),),
                  reduce='exists', by='date'),),
    columns=('risers.joint_number', 'risers.serial_number', 'inspections.found',
             'inspections.count'),
)


def test_risers_inspected_this_year():
    held = group([Inspection('i-1', A, JAN), Inspection('i-2', A, JUL),
                  Inspection('i-3', B, LAST_YEAR)], on='riser.id')
    rows = build(INSPECTED_THIS_YEAR, FLEET, {'inspections': held})
    out = cells(INSPECTED_THIS_YEAR, rows, FIELDS)

    assert [c['Joint Number'] for c in out] == \
        ['DDS1-104', 'DDS1-105', 'DDS1-106']
    assert [c['Any Inspection'] for c in out] == [True, False, False]
    assert [c['Inspections'] for c in out] == [2, 0, 0], \
        'B was inspected, but last year'


def test_the_columns_come_out_in_the_order_they_were_asked_for():
    assert titles(INSPECTED_THIS_YEAR, FIELDS) == \
        ['Joint Number', 'Serial Number', 'Any Inspection', 'Inspections']


# -- "a major inspection this year" ---------------------------------------

def test_major_inspection_this_year():
    report = Report(
        name='Major this year', spine='risers',
        links=(Attach('inspections', on='riser.id',
                      where=(Narrow('type', equals='Major'),
                             Narrow('date', year=2026)),
                      reduce='exists', by='date'),),
        columns=('risers.joint_number', 'inspections.found'))
    held = group([Inspection('i-1', A, JAN, type='Major'),
                  Inspection('i-2', B, JUL, type='Annual'),
                  Inspection('i-3', C, LAST_YEAR, type='Major')], 'riser.id')
    out = cells(report, build(report, FLEET, {'inspections': held}), FIELDS)
    assert [c['Any Inspection'] for c in out] == [True, False, False]


def test_a_type_merit_spelled_differently_still_matches():
    """
    Merit writes Major in one place and major in another. A report that
    silently found nothing would read as a rig with no major inspections,
    which is a believable answer and a wrong one.
    """
    report = Report(name='x', spine='risers',
                    links=(Attach('inspections', on='riser.id',
                                  where=(Narrow('type', equals='Major'),),
                                  reduce='exists', by='date'),),
                    columns=('inspections.found',))
    held = group([Inspection('i', A, JAN, type='  major ')], 'riser.id')
    assert cells(report, build(report, FLEET, {'inspections': held}), FIELDS)[0]['Any Inspection'] is True


# -- "latest confirmed assessment per joint" ------------------------------

LATEST_CONFIRMED = Report(
    name='Latest confirmed assessment',
    spine='risers',
    links=(Attach('assessments', on='riser_id',
                  where=(Narrow('status_name', equals='Confirmed'),),
                  reduce='latest', by='assessed_date'),),
    columns=('risers.joint_number', 'assessments.assessed_date',
             'assessments.present_riser_status_name'),
)


def test_the_latest_confirmed_assessment_wins():
    held = group([
        Assessment('old', 'r-1', LAST_YEAR, final='SLIGHT'),
        Assessment('new', 'r-1', JUL, final='SEVERE'),
        Assessment('draft', 'r-2', JUL, status_name='Draft', final='NONE'),
    ], on='riser_id')
    out = cells(LATEST_CONFIRMED, build(LATEST_CONFIRMED, FLEET, {'assessments': held}), FIELDS)

    assert out[0]['Assessed Date'] == JUL
    # Merit's SEVERE, written as a person writes it.
    assert out[0]['Final Condition'] == 'Severe', 'the newer one'
    assert out[1]['Final Condition'] is None, 'a draft is not confirmed'
    assert out[2]['Final Condition'] is None, 'never assessed'


def test_an_assessment_with_no_date_cannot_be_the_latest():
    """
    Not treated as the oldest either. If nothing carries the date then
    nothing is newest, and the row attaches nothing rather than picking
    whichever happened to be first in the list.
    """
    held = group([Assessment('a', 'r-1', None)], on='riser_id')
    rows = build(LATEST_CONFIRMED, [A], {'assessments': held})
    assert rows[0].linked.get('assessments') is None


# -- "remaining life per line" --------------------------------------------

REMAINING_LIFE = Report(
    name='Remaining life by line',
    spine='risers',
    links=(Attach('assessments', on='riser_id',
                  where=(Narrow('inspection_type', equals='Major'),),
                  reduce='latest', by='assessed_date'),),
    expand=Expand(over='anomalies'),
    columns=('risers.joint_number', 'assessments.assessed_date',
             'lines.part', 'lines.remaining_life'),
)


def test_one_joint_becomes_one_row_per_line():
    held = group([Assessment('a', 'r-1', JUL, anomalies=lines())], 'riser_id')
    out = cells(REMAINING_LIFE, build(REMAINING_LIFE, [A], {'assessments': held}), FIELDS)

    assert [c['Line'] for c in out] == \
        ['Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost']
    assert [c['Remaining Life (yrs)'] for c in out] == [6.4, 5.1, 7.8, 4.2]
    assert {c['Joint Number'] for c in out} == {'DDS1-104'}, \
        'the joint repeats down the block'


def test_a_joint_with_no_major_assessment_is_one_row_not_four():
    """It still appears -- the inventory stays visible -- but there are no
    lines to show, and four empty rows would read as four missing lines."""
    rows = build(REMAINING_LIFE, FLEET, {'assessments': group(
        [Assessment('a', 'r-1', JUL, anomalies=lines())], 'riser_id')})
    by_joint = {}
    for row in rows:
        by_joint.setdefault(row.spine.joint_number, []).append(row)
    assert len(by_joint['DDS1-104']) == 4
    assert len(by_joint['DDS1-105']) == 1
    assert by_joint['DDS1-105'][0].part is None


def test_the_latest_major_is_the_one_expanded():
    held = group([
        Assessment('old', 'r-1', LAST_YEAR, anomalies=lines(main=1.0)),
        Assessment('new', 'r-1', JUL, anomalies=lines(main=9.0)),
    ], on='riser_id')
    out = cells(REMAINING_LIFE, build(REMAINING_LIFE, [A], {'assessments': held}), FIELDS)
    assert out[0]['Remaining Life (yrs)'] == 9.0


# -- "every major assessment in 2026", spined on the assessment -----------

def test_an_assessment_can_be_the_spine_and_a_joint_can_repeat():
    """
    A joint assessed twice in the year appears twice, which is the point of
    that report -- the duplicates are what it is looking for.
    """
    report = Report(
        name='Major assessments 2026', spine='assessments',
        where=(Narrow('inspection_type', equals='Major'),
               Narrow('assessed_date', year=2026)),
        expand=Expand(over='anomalies'),
        columns=('assessments.assessed_date', 'lines.part', 'lines.remaining_life'))
    every = [Assessment('a', 'r-1', JAN, anomalies=lines()),
             Assessment('b', 'r-1', JUL, anomalies=lines()),
             Assessment('c', 'r-2', LAST_YEAR, anomalies=lines())]
    out = cells(report, build(report, every), FIELDS)

    assert len(out) == 8, 'two assessments, four lines each'
    assert {c['Assessed Date'] for c in out} == {JAN, JUL}


# -- what it costs --------------------------------------------------------

def test_the_costly_columns_are_named_before_the_run():
    """
    Per-line remaining life is on the assessment detail, one call each, so
    a hundred joints is a hundred reads. Somebody choosing it should be
    told that rather than watch a progress bar for four minutes.
    """
    # Final Condition is not on a searchAssessments row: one read each.
    assert costs(LATEST_CONFIRMED, FIELDS) == ['Final Condition']
    report = Report(name='x', spine='risers',
                    columns=('risers.joint_number', 'assessments.assessor'))
    assert costs(report, FIELDS) == []
    report = Report(name='x', spine='risers',
                    columns=('risers.joint_number',
                             'assessments.worst_anomaly.part'))
    assert costs(report, FIELDS) == ['Worst Line']


def test_a_column_naming_nothing_comes_out_empty_rather_than_raising():
    report = Report(name='x', spine='risers',
                    columns=('risers.joint_number', 'nonsense.field'))
    out = cells(report, build(report, [A]), FIELDS)
    assert out[0]['Joint Number'] == 'DDS1-104'
    assert out[0]['nonsense.field'] is None


def test_an_attached_column_on_a_row_with_nothing_attached_is_empty():
    out = cells(LATEST_CONFIRMED, build(LATEST_CONFIRMED, [A], {}), FIELDS)
    assert out[0]['Assessed Date'] is None
    assert out[0]['Joint Number'] == 'DDS1-104'


# -- the join -------------------------------------------------------------

def test_the_attached_collection_is_grouped_once_not_scanned_per_row():
    """
    A hundred joints against four hundred assessments is forty thousand
    comparisons done the obvious way.
    """
    held = group([Assessment('a', 'r-1', JAN), Assessment('b', 'r-1', JUL),
                  Assessment('c', 'r-2', JAN)], on='riser_id')
    assert sorted(held) == ['r-1', 'r-2']
    assert len(held['r-1']) == 2


def test_a_join_key_can_reach_through_an_object():
    """An assessment carries riser_id; an inspection carries the riser."""
    held = group([Inspection('i', A, JAN)], on='riser.id')
    assert list(held) == ['r-1']


def test_which_object_the_expansion_reads_from_can_be_said_outright():
    """
    Left blank it is whichever record in the row carries the list -- the
    linked assessment on a riser report. Said outright it is that one.
    """
    attached_report = Report(
        name='x', spine='risers', expand=Expand(over='anomalies'),
        links=(Attach('assessments', on='riser_id', reduce='latest',
                      by='assessed_date'),),
        columns=('lines.part',))
    assert attached_report.expand.carried_by(attached_report) == \
        'link.assessments'

    spined = Report(name='y', spine='assessments',
                    expand=Expand(over='anomalies'), columns=('lines.part',))
    assert spined.expand.carried_by(spined) == 'spine'

    told = Report(name='z', spine='risers', expand=Expand(over='x', of='spine'),
                  links=(Attach('assessments', on='riser_id'),),
                  columns=('lines.part',))
    assert told.expand.carried_by(told) == 'spine'


# -- narrowing and ordering an expansion ----------------------------------

def test_an_expansion_can_be_narrowed_to_the_parts_worth_a_row():
    """
    A line with seven years left and no anomaly recorded against it is
    assessed and sound, which a remaining-life report wants. Merit records
    six parts on a riser, two of them hydraulic lines that often carry
    nothing, and six rows a joint where four are blank is a worse report.
    """
    full = lines() + [Anomaly('Hydraulic Line 1'), Anomaly('Hydraulic Line 2')]
    report = Report(
        name='x', spine='risers',
        links=(Attach('assessments', on='riser_id', reduce='latest',
                      by='assessed_date'),),
        expand=Expand(over='anomalies',
                      where=(Narrow('remaining_life', present=True),)),
        columns=('lines.part',))
    held = group([Assessment('a', 'r-1', JUL, anomalies=full)], 'riser_id')
    out = cells(report, build(report, [A], {'assessments': held}), FIELDS)
    assert [c['Line'] for c in out] == \
        ['Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost']


def test_an_expansion_comes_out_in_the_order_the_report_asked_for():
    """
    The domain lists parts alphabetically, which is how their Merit keys
    sort and means nothing on a page. Every one of these reports is
    written main tube first.
    """
    alphabetical = [Anomaly('Choke Line', 5.1), Anomaly('Kill Line', 7.8),
                    Anomaly('Main Tube', 6.4), Anomaly('Mud Boost', 4.2)]
    report = Report(
        name='x', spine='risers',
        links=(Attach('assessments', on='riser_id', reduce='latest',
                      by='assessed_date'),),
        expand=Expand(over='anomalies', order_on='part',
                      order=('Main Tube', 'Choke Line', 'Kill Line',
                             'Mud Boost')),
        columns=('lines.part',))
    held = group([Assessment('a', 'r-1', JUL, anomalies=alphabetical)],
                 'riser_id')
    out = cells(report, build(report, [A], {'assessments': held}), FIELDS)
    assert [c['Line'] for c in out] == \
        ['Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost']


def test_a_part_the_order_does_not_name_keeps_its_place_at_the_end():
    """So a part added to Merit does not fall out of an older report."""
    with_new = lines() + [Anomaly('Booster Line', 3.3)]
    report = Report(
        name='x', spine='assessments', expand=Expand(
            over='anomalies', order_on='part',
            order=('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost')),
        columns=('lines.part',))
    out = cells(report, build(report, [Assessment('a', 'r-1', JUL,
                                                  anomalies=with_new)]), FIELDS)
    assert [c['Line'] for c in out][-1] == 'Booster Line'


@pytest.mark.parametrize('value, present, kept', [
    (6.4, True, True), (None, True, False), (0.0, True, True),
    (None, False, True), (6.4, False, False), ('', True, False),
])
def test_present_asks_whether_there_is_anything_there(value, present, kept):
    """Nought is a reading. Nothing is not."""
    rule = Narrow('remaining_life', present=present)
    assert rule.holds(Anomaly('Main Tube', value)) is kept


# -- more than one kind of record on a row --------------------------------

BOTH = Report(
    name='Assessed and inspected', spine='risers',
    links=(Attach('assessments', on='riser_id', reduce='latest',
                  by='assessed_date'),
           Attach('inspections', on='riser.id', reduce='count', by='date',
                  where=(Narrow('date', year=2026),))),
    columns=('risers.joint_number', 'assessments.assessed_date',
             'inspections.found', 'inspections.count'))


def both_held():
    return {
        'assessments': group([Assessment('a', 'r-1', JUL),
                              Assessment('b', 'r-2', JAN)], 'riser_id'),
        'inspections': group([Inspection('i', A, JAN),
                              Inspection('j', A, JUL),
                              Inspection('k', C, JUL)], 'riser.id'),
    }


def test_a_riser_carries_its_assessment_and_its_inspections_side_by_side():
    out = cells(BOTH, build(BOTH, FLEET, both_held()), FIELDS)
    assert [c['Assessed Date'] for c in out] == [JUL, JAN, None]
    assert [c['Any Inspection'] for c in out] == [True, False, True]
    assert [c['Inspections'] for c in out] == [2, 0, 1]


def test_one_link_may_repeat_a_row_and_the_others_ride_along():
    every = Report(
        name='x', spine='risers',
        links=(Attach('assessments', on='riser_id', reduce='latest',
                      by='assessed_date'),
               Attach('inspections', on='riser.id', reduce='all', by='date')),
        columns=('risers.joint_number', 'assessments.assessed_date',
                 'inspections.date'))
    out = cells(every, build(every, [A], both_held()), FIELDS)
    assert [c['Inspection Date'] for c in out] == [JAN, JUL]
    assert [c['Assessed Date'] for c in out] == [JUL, JUL]


def test_each_link_decides_for_itself_whether_a_row_without_it_stays():
    picky = Report(
        name='x', spine='risers',
        links=(Attach('assessments', on='riser_id', reduce='latest',
                      by='assessed_date'),
               Attach('inspections', on='riser.id', reduce='exists',
                      by='date', required=True)),
        columns=('risers.joint_number',))
    out = cells(picky, build(picky, FLEET, both_held()), FIELDS)
    assert [c['Joint Number'] for c in out] == ['DDS1-104', 'DDS1-106'], \
        'B has an assessment but no inspection, and inspections are required'
