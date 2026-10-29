"""
One reading of when something happened, whatever Merit wrote it as.

There were a dozen before this, and they disagreed: some read milliseconds
and some read them as no date, some turned "...Z" into a timezone-aware
datetime that cannot be compared with any other date the app holds. These
pin the one that replaced them, and then check the places that used to
carry their own copy now give the same answer.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from domain.moments import first_moment, moment

SECONDS = 1785992400          # dateCreated on the search_inspections capture
WHEN = datetime.fromtimestamp(SECONDS)


# -- epochs ----------------------------------------------------------------

def test_epoch_seconds_are_local_time():
    assert moment(SECONDS) == WHEN


def test_epoch_milliseconds_are_the_same_moment():
    """The older endpoints send milliseconds. Read as seconds, that is no date."""
    assert moment(SECONDS * 1000) == WHEN


def test_a_fractional_epoch_keeps_its_fraction():
    assert moment(SECONDS + 0.5) == WHEN + timedelta(milliseconds=500)


@pytest.mark.parametrize('text', [str(SECONDS), f' {SECONDS} ',
                                  str(SECONDS * 1000), f'{SECONDS}.0'])
def test_an_epoch_written_as_a_string_is_still_an_epoch(text):
    assert moment(text) == WHEN


@pytest.mark.parametrize('nothing', [0, -1, 0.0, '0', '-5', float('nan'),
                                     float('inf'), 10 ** 30])
def test_nought_negative_and_impossible_epochs_are_no_date(nothing):
    """Nought is what Merit sends for a date nobody set, not 1 January 1970."""
    assert moment(nothing) is None


def test_a_bool_is_not_an_epoch():
    """Python counts True as 1; Merit's flags are not the first second of 1970."""
    assert moment(True) is None
    assert moment(False) is None


# -- ISO strings -----------------------------------------------------------

def test_a_plain_iso_date_is_midnight():
    assert moment('2026-03-01') == datetime(2026, 3, 1)


def test_a_plain_iso_moment_is_taken_as_written():
    assert moment('2026-03-01T14:30:00') == datetime(2026, 3, 1, 14, 30)


@pytest.mark.parametrize('text', ['2026-02-12T09:00:00Z',
                                  '2026-02-12T09:00:00z',
                                  '2026-02-12T09:00:00+00:00',
                                  '2026-02-12T11:00:00+02:00',
                                  '2026-02-12T04:00:00-05:00'])
def test_a_zoned_iso_moment_is_the_same_instant_in_local_time(text):
    instant = datetime(2026, 2, 12, 9, tzinfo=timezone.utc)
    assert moment(text) == instant.astimezone().replace(tzinfo=None)


def test_what_comes_out_of_a_zoned_string_is_naive():
    """
    Aware and naive datetimes cannot be compared: a sort over a mix of them
    raises, and openpyxl will not write an aware one into a cell.
    """
    found = moment('2026-02-12T09:00:00Z')
    assert found.tzinfo is None
    assert found < datetime(2100, 1, 1)                   # does not raise
    assert sorted([found, datetime(2026, 1, 1)])[0] == datetime(2026, 1, 1)


# -- what is passed through, and what is not a date --------------------------

def test_a_naive_datetime_is_returned_as_it_is():
    held = datetime(2026, 5, 4, 3, 2, 1)
    assert moment(held) is held


def test_an_aware_datetime_is_made_naive_local():
    held = datetime(2026, 5, 4, 3, 2, 1, tzinfo=timezone.utc)
    found = moment(held)
    assert found.tzinfo is None
    assert found == held.astimezone().replace(tzinfo=None)


def test_a_date_is_its_midnight():
    assert moment(date(2026, 7, 7)) == datetime(2026, 7, 7)


@pytest.mark.parametrize('garbage', [None, '', '   ', 'not a date', 'N/A',
                                     '2026-13-45', {}, [], {'id': 3},
                                     object()])
def test_anything_else_is_no_date(garbage):
    assert moment(garbage) is None


# -- the first of several keys -------------------------------------------------

def test_the_first_readable_key_wins():
    row = {'date': None, 'dateCreated': SECONDS, 'inspectionDate': 1}
    assert first_moment(row, ('date', 'dateCreated', 'inspectionDate')) == WHEN


def test_an_unreadable_key_does_not_hide_a_good_one_after_it():
    row = {'dateCreated': 'not a date', 'date': SECONDS}
    assert first_moment(row, ('dateCreated', 'date')) == WHEN


def test_no_readable_key_is_no_date():
    assert first_moment({'date': ''}, ('date', 'dateCreated')) is None
    assert first_moment(None, ('date',)) is None
    assert first_moment('not a row', ('date',)) is None


# -- the places that used to carry their own ----------------------------------

def test_an_inspection_dated_in_milliseconds_has_a_date():
    """Inspection._date handed raw milliseconds to fromtimestamp: no date."""
    from domain.model import Inspection
    held = Inspection.from_merit({'id': 'i', 'dateCreated': SECONDS * 1000})
    assert held.date == WHEN


def test_an_inspection_dated_with_a_z_compares_with_naive_dates():
    from domain.model import Inspection
    held = Inspection.from_merit({'id': 'i',
                                  'inspectionDate': '2026-02-12T00:00:00Z'})
    assert held.date.tzinfo is None
    assert held.date > datetime(2020, 1, 1)


def test_every_reader_agrees_with_this_one():
    """Each of these had its own copy, and not all of them read milliseconds."""
    from core import api_client
    from domain import assessment, bolts, comparison, library, model
    from features.analytics import documents, questions, workflow
    from features.bolts import finder
    from features.disposition import filters, statistics
    from features.ndt import filing

    for raw in (SECONDS, SECONDS * 1000, str(SECONDS),
                WHEN.isoformat()):
        row = {'dateCreated': raw}
        assert model.Inspection.from_merit({'id': 'i', **row}).date == WHEN
        assert model.Inspection.date_of(row) == WHEN
        assert api_client._when(row) == WHEN
        assert comparison._when_of(row) == WHEN
        assert filing.candidates([{'id': 'i', 'type': 3, **row}])[0].when \
            == WHEN
        assert filters.timestamp_to_datetime(raw) == WHEN
        assert filters.filter_by_date_range(
            [row], WHEN, WHEN) == [row]
        counted = statistics.ReportStatistics()
        counted.add_inspection(row)
        assert counted.first == WHEN
        assert finder.read({'id': 'i', **row}).when == WHEN
        assert bolts.BoltInspection.from_merit({'id': 'i', **row}).date \
            == WHEN
        assert documents.document_from(
            {'id': 'd', 'createdDate': raw}).created == WHEN
        assert workflow.inspection_record({'id': 'i', **row}).started == WHEN
        assert questions._joint_from(
            {'id': 'r', 'certificateIssueDate': raw}, '').issued == WHEN
        assert library.LibraryDocument.from_merit(
            {'id': 'd', 'createdDate': raw}).created == WHEN
        assert assessment.Assessment.from_merit(
            {'id': 'a', 'assessedDate': raw}).assessed_date == WHEN
