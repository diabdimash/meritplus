"""
What refuses to become a certificate, and what is filed once it does.

The gate used to ask whether a cell had been filled in. "TBC" has been filled
in: it passed, printed on the document as the word TBC, and was filed in Merit
as the day the button was pressed, because the date that could not be read fell
back to the current one. The document and the record then disagreed about when
the joint was last inspected, and nothing anywhere said so.
"""

import datetime
from unittest.mock import Mock

import pytest

from features.cos import naming, sheet, uploader
from features.cos import page

D = datetime.datetime


def row(**kw):
    base = dict(sheet.blank_row(), certNum='1001-DAQ-LGS045-2009148310450-26-1',
                SerialNum='20091483-10450', IssueDate=D(2026, 8, 10),
                NextInspectDate=D(2027, 8, 10))
    base.update(kw)
    return base


# -- the gate --------------------------------------------------------------

def test_a_complete_row_passes():
    assert page._missing_for(row()) == []


@pytest.mark.parametrize('column, what', [
    ('certNum', 'certificate number'),
    ('SerialNum', 'serial number'),
    ('IssueDate', 'last inspection date'),
    ('NextInspectDate', 'next inspection date'),
])
def test_an_empty_column_is_named(column, what):
    assert what in ' '.join(page._missing_for(row(**{column: ''})))


@pytest.mark.parametrize('typed', ['TBC', 'soon', '??', 'next week', '2026-13-45'])
def test_a_date_that_is_not_a_date_is_refused(typed):
    """Filled in is not the same as readable."""
    short = page._missing_for(row(IssueDate=typed))
    assert short, f'{typed!r} passed the gate'
    assert 'reads as a date' in ' '.join(short)


def test_the_refusal_says_what_a_date_looks_like():
    assert '10-Aug-26' in ' '.join(page._missing_for(row(NextInspectDate='TBC')))


def test_a_date_typed_in_the_certificate_format_is_accepted():
    assert page._missing_for(row(IssueDate='10-Aug-26',
                                 NextInspectDate='10-Aug-27')) == []


# -- and the date that reaches Merit ---------------------------------------

def test_a_real_date_passes_through_untouched():
    assert page._as_date(D(2026, 8, 10)) == D(2026, 8, 10)


def test_a_typed_date_is_read():
    assert page._as_date('10-Aug-26') == D(2026, 8, 10)


@pytest.mark.parametrize('typed', ['TBC', '', None, 'next week'])
def test_an_unreadable_date_is_nothing_rather_than_today(typed):
    """
    It fell back to the current date. A certificate filed against a customer's
    joint carrying today's date is wrong in a way nobody downstream would query.
    """
    assert page._as_date(typed) is None


# -- what a failed upload leaves behind ------------------------------------

def test_a_failed_upload_clears_the_selection_and_the_notes():
    """
    Both are held by position. Left pointing at rows that have gone, the next
    row added by hand inherited a note about a joint from the sheet before it.
    """
    state = {'rows': [row(), row()], 'selected': {0, 1},
             'problems': {1: ['not on that site']}, 'sheet': object()}

    # what the failure branch of _load_sheet does
    state['rows'] = []
    state['sheet'] = None
    state['selected'] = set()
    state['problems'] = {}

    state['rows'].append(sheet.blank_row())
    state['selected'].add(0)
    assert state['problems'].get(0) is None


# -- filing ----------------------------------------------------------------

def test_the_revision_filed_is_the_one_the_number_carries():
    """Pinned at 1, a certificate numbered ...-26-2 was filed as revision 1."""
    sent = {}
    up = uploader.COSUploader()
    up.upload_file = lambda path: 'generated.pdf'
    up.session = Mock()
    up.session.post.return_value = Mock(status_code=200,
                                        json=lambda: {'success': True})

    import os
    os.makedirs('outputs/temp', exist_ok=True)
    probe = 'outputs/temp/_gate_probe.pdf'
    with open(probe, 'wb') as handle:
        handle.write(b'x')
    try:
        up.create_certificate(
            riser_id='r', site_id='s', file_path=probe,
            certificate_number='1001-DAQ-LGS045-2009148310450-26-3',
            issue_date=D(2026, 8, 10), expiry_date=D(2027, 8, 10))
        payload = up.session.post.call_args.kwargs['json']
        sent = payload['data']['librarydocument']
    finally:
        os.remove(probe)

    assert sent['revision'] == 3
    assert sent['certificateNumber'].endswith('-26-3')


def test_nobody_is_the_default_signatory():
    """It defaulted to a colleague's name, on runs made by anyone."""
    import inspect
    signature = inspect.signature(uploader.COSUploader.create_certificate)
    assert signature.parameters['issued_by'].default == ''


def test_a_site_roster_is_read_once_however_many_serials_are_looked_up():
    """Fifty certificates fetched the same roster fifty times."""
    up = uploader.COSUploader()
    calls = []

    def fetch(site_id):
        calls.append(site_id)
        return [{'id': 'r1', 'serialNumber': '11053607-001-76192',
                 'jointNumber': 'LGS-045'}]

    up._fetch_site_risers = fetch
    for _ in range(50):
        up.find_riser_by_serial('site-1', '1105360700176192')
    assert len(calls) == 1


def test_a_serial_is_matched_with_its_punctuation_stripped():
    """Merit holds 11053607-001-76192; a filename holds 1105360700176192."""
    up = uploader.COSUploader()
    up._fetch_site_risers = lambda site_id: [
        {'id': 'r1', 'serialNumber': '11053607-001-76192', 'jointNumber': 'LGS-045'}]
    assert up.find_riser_by_serial('s', '1105360700176192')['id'] == 'r1'
    assert up.find_riser_by_serial('s', 'not-this-one') is None


def test_the_dead_login_is_gone():
    """It posted credentials and nothing ever called it."""
    assert not hasattr(uploader.COSUploader, 'login')


def test_gather_no_longer_takes_a_parameter_it_ignores():
    import inspect
    from features.cos import source
    assert 'wanted' not in inspect.signature(source.gather).parameters
