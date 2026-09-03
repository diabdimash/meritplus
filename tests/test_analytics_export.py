"""
The dashboard as a workbook.

A chart answers a question on screen; a spreadsheet goes into a meeting and
comes back with somebody's notes in it. What matters is that it holds exactly
what the page held -- same filters, same rows -- because an export that quietly
contains more is worse than none: the numbers stop agreeing with what somebody
was just looking at.
"""

from datetime import datetime, timedelta

import pytest
from openpyxl import load_workbook

from features.analytics import export, questions, workflow
from features.analytics.documents import Document
from features.analytics.questions import Joint, RigStanding
from features.analytics.workflow import Record

NOW = datetime(2026, 8, 24)
ACTIVE, SCRAPPED = 3, 4
MODERATE = 3


def joint(cert_days=100, inspect_days=200, number='LGS-045', state=ACTIVE):
    return Joint(riser_id=number, joint_number=number,
                 serial='20091483-10450', account='Transocean',
                 rig='Deepwater Aquila', condition=MODERATE, state=state,
                 issued=NOW - timedelta(days=265),
                 expires=NOW + timedelta(days=cert_days),
                 next_inspection=NOW + timedelta(days=inspect_days),
                 inspection_type='Annual')


def rig(name='Deepwater Aquila', joints=None):
    return RigStanding(site_id='s-1', name=name, account='Transocean',
                       joints=list(joints if joints is not None else [joint()]))


def record(state='PENDING', days_ago=40):
    return Record(kind=workflow.INSPECTIONS, record_id='i-1', state=state,
                  started=NOW - timedelta(days=days_ago), joint='LGS-045',
                  serial='20091483-10450', rig='Deepwater Aquila',
                  account='Transocean', type_name='Annual',
                  raised_by='Devin Kline', finished_by='')


def document(type_code=6):
    return Document(document_id='d-1', title='CVD Disposition July 2026',
                    filename='cvd.xlsx', type_code=type_code,
                    rig='Deepwater Aquila', created=NOW - timedelta(days=5),
                    size=61385)


@pytest.fixture
def book(tmp_path):
    def write(rigs=None, records=(), found=(), chosen=None):
        out = export.write(tmp_path / 'out.xlsx',
                           rigs if rigs is not None else [rig()],
                           records, found, chosen, now=NOW)
        return load_workbook(out)
    return write


# -- what is in it ---------------------------------------------------------

def test_it_writes_a_workbook(book, tmp_path):
    assert (tmp_path / 'out.xlsx').exists() or book()


def test_it_opens_with_what_it_is(book):
    page = book()['What this is']
    said = {row[0]: row[1] for row in page.iter_rows(values_only=True) if row[0]}
    assert said['Rigs'] == 'Deepwater Aquila'
    assert said['Joints read'] == '1'
    assert 'Analytics export' in said['Merit Plus']


def test_the_joints_sheet_holds_both_dates_and_both_scales(book):
    page = book()['Joints']
    headings = [cell.value for cell in page[1]]
    assert 'Certificate expires' in headings
    assert 'Next inspection' in headings
    assert 'State' in headings and 'Condition' in headings
    row = [cell.value for cell in page[2]]
    assert row[headings.index('Joint')] == 'LGS-045'
    assert row[headings.index('Condition')] == 'Moderate'


def test_dates_are_written_as_dates_not_text(book):
    page = book()['Joints']
    headings = [cell.value for cell in page[1]]
    cell = page.cell(row=2, column=headings.index('Certificate expires') + 1)
    assert isinstance(cell.value, datetime)
    assert cell.number_format == 'dd-mmm-yy'


def test_the_work_list_is_latest_first(book):
    """The sheet somebody actually works through."""
    near = joint(cert_days=5, inspect_days=400, number='soon')
    far = joint(cert_days=-30, inspect_days=400, number='overdue')
    page = book([rig(joints=[near, far])])['Everything to do']
    joints = [row[2] for row in page.iter_rows(min_row=2, values_only=True)]
    assert joints[0] == 'overdue'


def test_the_workbook_holds_every_kind_of_work(book):
    """
    It used to hold certificates and inspections only, so an assessment nobody
    had written and a draft somebody had left were on the page and not in the
    file somebody took to a meeting.
    """
    page = book([rig(joints=[joint(cert_days=-10)])],
                records=[record()])['Everything to do']
    kinds = {row[0] for row in page.iter_rows(min_row=2, values_only=True)}
    assert 'Certificate due' in kinds
    assert 'Unfinished record' in kinds


def test_a_run_with_nothing_stuck_has_no_stuck_sheet(book):
    """An empty sheet reads as "nothing on file" rather than "not asked for"."""
    assert 'Not moving' not in book().sheetnames


def test_the_stuck_sheet_names_who_raised_it(book):
    page = book(records=[record()])['Not moving']
    headings = [cell.value for cell in page[1]]
    row = [cell.value for cell in page[2]]
    assert row[headings.index('Raised by')] == 'Devin Kline'
    assert row[headings.index('Days')] == 40


def test_finished_work_is_not_in_the_stuck_sheet(book):
    assert 'Not moving' not in book(records=[record('CONFIRMED')]).sheetnames


def test_the_library_is_not_written_at_all(book):
    """
    The library is read for the paperwork view. While that view is put away,
    a list of every file on the fleet is not something anybody asked this
    workbook for -- it is the one sheet whose rows say nothing about the
    joints the other three are about.
    """
    assert 'Documents' not in book(found=[document()]).sheetnames
    assert 'Documents' not in book().sheetnames


def test_the_sheets_that_are_written_are_about_joints(book):
    made = book(found=[document()]).sheetnames
    assert 'Joints' in made and 'Everything to do' in made


# -- it holds what the page held, not more --------------------------------

def test_only_the_joints_given_are_written(book):
    """
    The page hands in what its filters left. An export that quietly holds more
    stops agreeing with what somebody was just looking at.
    """
    page = book([rig(joints=[joint(number='a'), joint(number='b')])])['Joints']
    written = [row[2] for row in page.iter_rows(min_row=2, values_only=True)]
    assert written == ['a', 'b']


def test_the_filters_that_were_on_are_written_down(book):
    """So a file found in three months explains what it is a view of."""
    page = book(chosen={'within_days': 90,
                        'standing': ['expired']})['What this is']
    said = {row[0]: row[1] for row in page.iter_rows(values_only=True) if row[0]}
    assert said['Filter: within_days'] == 'due within 90 days'
    assert said['Filter: standing'] == 'Overdue'


def test_no_filters_says_so_rather_than_saying_nothing(book):
    page = book(chosen={})['What this is']
    said = {row[0]: row[1] for row in page.iter_rows(values_only=True) if row[0]}
    assert 'everything read is here' in said['Filters']


def test_a_scrapped_joint_is_in_the_joints_sheet_but_not_the_work_list():
    """
    It is in the fleet and not in anybody's work, which is what the two sheets
    are for.
    """
    import tempfile
    from pathlib import Path
    one = rig(joints=[joint(cert_days=-10, number='live', state=ACTIVE),
                      joint(cert_days=-10, number='gone', state=SCRAPPED)])
    with tempfile.TemporaryDirectory() as folder:
        book = load_workbook(export.write(Path(folder) / 'x.xlsx', [one],
                                          now=NOW))
    everything = [row[2] for row in
                  book['Joints'].iter_rows(min_row=2, values_only=True)]
    work = [row[2] for row in
            book['Everything to do'].iter_rows(min_row=2, values_only=True)]
    assert sorted(everything) == ['gone', 'live']
    assert 'gone' not in work
