"""
A saved definition, through Merit, to a workbook.

The three pieces are tested apart -- the engine against four objects, the
workbook against made-up rows -- and this is the one that proves they fit:
a Report literal goes in, Merit's own JSON shapes go through, and a file
comes out with the right joints on the right sheets.

The report run here is the one asked for most often: remaining life per
line, from the latest major assessment, with the inventory kept visible.
"""
import io

import pytest
from openpyxl import load_workbook

from domain.report_fields import FIELDS
from domain.reporting import (Attach, Expand, Narrow, Report, build, cells,
                              titles)
from features.reports import gather, sheet

REMAINING_LIFE = Report(
    name='Remaining life by line',
    spine='risers',
    attach=Attach('assessments', on='riser_id',
                  where=(Narrow('status_name', equals='Confirmed'),),
                  reduce='latest', by='assessed_date'),
    # The lines that carry a remaining life. `recorded_anomalies`
    # answers a different question -- was an anomaly found -- and
    # drops a line assessed and sound, which is one this wants.
    expand=Expand(over='anomalies',
                  where=(Narrow('remaining_life', present=True),),
                  order=('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost'),
                  order_on='part'),
    columns=('spine.site_name', 'spine.joint_number',
             'attached.assessed_date', 'part.part', 'part.remaining_life'),
)


class FakeMerit:
    """Merit, answering with the shapes it really answers with."""

    def __init__(self, risers, assessments):
        self._risers = risers
        self._assessments = assessments
        self.asked = []

    def risers_on_site(self, site_id, *, every_state=False):
        self.asked.append(('risers', site_id))
        return [r for r in self._risers if r['_site'] == site_id]

    def search_assessments(self, site_ids, count=2000, **filters):
        self.asked.append(('assessments', tuple(site_ids)))
        return [a for a in self._assessments if a['_site'] in site_ids]


def a_riser(site, joint, serial, rig):
    return {'_site': site, 'id': f'r-{joint}', 'jointNumber': joint,
            'serialNumber': serial, 'site': {'name': rig}}


def an_assessment(site, riser_joint, when, status=3, lives=(6.4, 5.1, 7.8, 4.2)):
    main, choke, kill, boost = lives
    return {'_site': site, 'id': f'a-{riser_joint}-{when}',
            'riserId': f'r-{riser_joint}', 'assessedDate': when,
            'status': status, 'assessor': 'K Dighe',
            'mainTubeRemainingLife': main, 'mainTubeBoxAnomaly': 1,
            'chokeLineRemainingLife': choke, 'chokeLineBoxAnomaly': 2,
            'killLineRemainingLife': kill,
            'mudBoostRemainingLife': boost}


JAN_2026 = 1768392000     # mid-January, comfortably inside the year
JUL_2026 = 1783080000


@pytest.fixture
def merit():
    return FakeMerit(
        risers=[a_riser('s-1', 'DDS1-104', '11053607-001', 'Tidal Action'),
                a_riser('s-1', 'DDS1-105', '11053607-002', 'Tidal Action'),
                a_riser('s-2', 'LGS-045', '20091483-104', 'Deepwater Aquila')],
        assessments=[
            an_assessment('s-1', 'DDS1-104', JAN_2026, lives=(1, 1, 1, 1)),
            an_assessment('s-1', 'DDS1-104', JUL_2026, lives=(6.4, 5.1, 7.8, 4.2)),
            an_assessment('s-2', 'LGS-045', JAN_2026, lives=(9.9, 8.8, 7.7, 6.6)),
        ])


def run(merit, report=REMAINING_LIFE, sites=('s-1', 's-2')):
    spine, attached = gather.read(merit, report, list(sites))
    rows = build(report, spine, attached)
    return cells(report, rows, FIELDS), titles(report, FIELDS)


def test_a_definition_becomes_rows_merit_actually_answered(merit):
    made, heads = run(merit)
    assert heads == ['Rig', 'Joint Number', 'Assessed Date', 'Line',
                     'Remaining Life (yrs)']
    joints = [row['Joint Number'] for row in made]
    assert joints.count('DDS1-104') == 4, 'four lines'
    assert joints.count('LGS-045') == 4
    assert joints.count('DDS1-105') == 1, 'never assessed, still one row'


def test_the_latest_assessment_is_the_one_reported(merit):
    made, _ = run(merit)
    theirs = [r for r in made if r['Joint Number'] == 'DDS1-104']
    lives = {r['Line']: r['Remaining Life (yrs)'] for r in theirs}
    assert lives['Main Tube'] == 6.4, 'July, not January'
    assert lives['Choke Line'] == 5.1


def test_merit_is_asked_once_per_collection_not_once_per_joint(merit):
    run(merit)
    assert merit.asked.count(('assessments', ('s-1', 's-2'))) == 1
    assert len([a for a in merit.asked if a[0] == 'risers']) == 2, 'a rig each'


def test_a_rig_with_nothing_on_it_is_not_an_error(merit):
    made, _ = run(merit, sites=('s-9',))
    assert made == []


def test_the_whole_thing_comes_out_as_a_workbook(merit, tmp_path):
    made, heads = run(merit)
    blob = sheet.write(REMAINING_LIFE.name, heads, made,
                       repeated=('Joint Number', 'Assessed Date'),
                       flag_on='Joint Number')
    book = load_workbook(io.BytesIO(blob))

    assert book.sheetnames == ['Summary', 'Tidal Action',
                               'Deepwater Aquila', 'All Rigs']
    page = book['Tidal Action']
    assert [c.value for c in page[3]] == heads
    # Merged, so only the top-left of each block carries the value --
    # which is the whole point of merging it.
    assert 'B4:B7' in {str(r) for r in page.merged_cells.ranges}
    assert page.cell(row=4, column=2).value == 'DDS1-104'
    assert [page.cell(row=r, column=2).value for r in (5, 6, 7)] ==         [None, None, None]
    assert page.cell(row=8, column=2).value == 'DDS1-105',         'never assessed, and still on the sheet'
    assert [page.cell(row=r, column=4).value for r in range(4, 8)] ==         ['Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost']

    # And it is a file somebody can open.
    written = tmp_path / sheet.filename(REMAINING_LIFE.name)
    written.write_bytes(blob)
    assert written.stat().st_size > 4000


def test_a_draft_assessment_is_not_the_latest_confirmed(merit):
    """status 3 is Confirmed; anything else should not be reported as one."""
    merit._assessments.append(
        an_assessment('s-1', 'DDS1-105', JUL_2026, status=1,
                      lives=(2, 2, 2, 2)))
    made, _ = run(merit)
    theirs = [r for r in made if r['Joint Number'] == 'DDS1-105']
    assert len(theirs) == 1 and theirs[0]['Line'] in (None, '')


# -- what the run will cost, said before it starts ------------------------

def test_a_free_report_says_how_many_reads():
    said = gather.estimate(REMAINING_LIFE, FIELDS, rigs=2)
    assert said == '4 reads from Merit'


def test_a_report_wanting_a_detail_per_record_says_so():
    costly = Report(name='x', spine='risers',
                    attach=Attach('assessments', on='riser_id'),
                    columns=('spine.joint_number', 'attached.worst_anomaly'))
    assert 'Worst Anomaly' in gather.estimate(costly, FIELDS, rigs=1)
    said = gather.estimate(costly, FIELDS, rigs=1, joints=100)
    assert '102 in all' in said
