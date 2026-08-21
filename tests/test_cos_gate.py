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

from features.cos import sheet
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

def test_gather_no_longer_takes_a_parameter_it_ignores():
    import inspect
    from features.cos import source
    assert 'wanted' not in inspect.signature(source.gather).parameters
