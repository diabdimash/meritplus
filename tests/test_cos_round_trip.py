"""
A certificate this app writes is one it can read back.

The two halves had drifted apart. The generator wrote a date as 10-Aug-26
when the joint list held a real date, and wrote whatever text was in the cell
when it held text -- which a pasted or imported column very often does. The
reader knew only 10-Aug-26. So a run could produce sixty-two certificates
saying 7/7/26, and then refuse to file a single one of them:

    WARNING - COS Letter_1002-TID-101-...pdf cannot be filed: No last
    inspection date found in the document; No next inspection date found

Both halves now name one format, and neither guesses between day first and
month first.
"""
from datetime import datetime

import pytest

from features.cos import reader
from features.cos.generator import DATE_FIELDS, DATE_FORMAT, COSGenerator


@pytest.fixture
def generator():
    return COSGenerator()


# -- what the generator writes -------------------------------------------

def test_a_real_date_is_written_the_one_way(generator):
    assert generator._format_value(datetime(2026, 7, 7), 'IssueDate') \
        == '07-Jul-26'


@pytest.mark.parametrize('field', DATE_FIELDS)
def test_a_text_date_that_says_one_thing_is_written_the_same_way(
        generator, field):
    """The cell held text, not a date. The certificate should not care."""
    assert generator._format_value('7/7/26', field) == '07-Jul-26'
    assert generator._format_value('12/12/26', field) == '12-Dec-26'


@pytest.mark.parametrize('field', DATE_FIELDS)
def test_a_numeric_text_date_is_written_out_in_full(generator, field):
    """
    The point of the whole thing: a certificate never prints 3/11/26, which
    a customer or an auditor cannot read with certainty, whatever the joint
    list happened to hold. 11 March, by the house convention.
    """
    assert generator._format_value('3/11/26', field) == '11-Mar-26'
    assert generator._format_value('2026-08-10', field) == '10-Aug-26'


@pytest.mark.parametrize('field', DATE_FIELDS)
def test_something_that_is_not_a_date_is_left_as_it_was(generator, field):
    """Not this layer's business to invent one. The sheet's check flags it."""
    assert generator._format_value('TBC', field) == 'TBC'


@pytest.mark.parametrize('field, value', [
    ('certNum', '1002-TID-003-1063016500176101-26-1'),
    ('SerialNum', '10630165-001-76101'),
    ('ProjectNo', '029-26-TID-CON-CON'),
    ('Zones', 'A, B, C, D, E'),
])
def test_nothing_but_a_date_field_is_touched(generator, field, value):
    """
    Certificate numbers and serials are digits and hyphens all the way
    through, and must not be read as dates.
    """
    assert generator._format_value(value, field) == value


def test_a_value_with_no_field_named_is_left_alone(generator):
    """The signature is optional, so an old caller cannot be changed by it."""
    assert generator._format_value('7/7/26') == '7/7/26'


# -- and the reader reads it ---------------------------------------------

@pytest.mark.parametrize('held', [
    datetime(2026, 7, 7),
    '7/7/26',
    '07-Jul-26',
    '12/12/26',
    '31/12/26',
    '3/11/26',
    '2026-08-10',
])
def test_what_the_generator_writes_the_reader_reads(generator, held):
    written = generator._format_value(held, 'IssueDate')
    assert reader.parse_date(written) is not None, \
        f'generator wrote {written!r}, which the reader cannot read'


def test_the_two_halves_name_the_same_format():
    """
    Not a style point: these are the format a certificate is written in and
    the format it is read in, and the bug was them disagreeing.
    """
    assert DATE_FORMAT == '%d-%b-%y'
    assert datetime(2026, 8, 10).strftime(DATE_FORMAT) == '10-Aug-26'
    assert reader.parse_date(datetime(2026, 8, 10).strftime(DATE_FORMAT)) \
        == datetime(2026, 8, 10)


def test_the_date_fields_are_the_ones_merit_is_told():
    assert set(DATE_FIELDS) == {'IssueDate', 'NextInspectDate'}
    labelled = {name for _, name in reader.LABELS}
    assert set(DATE_FIELDS) <= labelled
