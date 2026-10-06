"""
Reading a finished certificate back out of its own file.

The round trip is the real test: take a row from the completed Laguna Star
workbook, put it through the Word template the generator uses, then read the
result back and check every field returns unchanged. That exercises the
template's labels, the generator's placeholder replacement and this reader
against each other, which is the only way to know they still agree.
"""

from datetime import datetime
from pathlib import Path

import pytest

from config.settings import settings
from features.cos import reader, sheet
from features.cos.generator import COSGenerator

WORKBOOK = settings.BASE_DIR / 'cos_templates' / 'Test1.xlsx'
TEMPLATE = settings.BASE_DIR / 'cos_templates' / 'COS.docx'

needs_files = pytest.mark.skipif(
    not (WORKBOOK.exists() and TEMPLATE.exists()),
    reason='the sample COS workbook and template are not present')


@pytest.fixture(scope='module')
def certificate(tmp_path_factory):
    """A real row, run through the real template, saved under its real name."""
    row = sheet.read(WORKBOOK).rows[0]
    document = __import__('docx').Document(str(TEMPLATE))

    generator = COSGenerator()
    generator._replace_in_document(document, {
        **row,
        'Customer': 'Constellation',
        'Rig': 'Laguna Star',
        'RiserType': 'MR6H',
        'ProjectNo': '1234',
    })

    out = tmp_path_factory.mktemp('cos') / f"COS Letter_{row['certNum']}.docx"
    document.save(str(out))
    return out, row


# -- the round trip --------------------------------------------------------

@needs_files
def test_a_generated_certificate_reads_back_completely(certificate):
    path, row = certificate
    found = reader.read(path)

    assert found.ok, found.problems
    assert found.certificate_number == row['certNum']
    assert found.issue_date == row['IssueDate']
    assert found.expiry_date == row['NextInspectDate']


@needs_files
def test_the_serial_from_inside_keeps_merits_punctuation(certificate):
    """The filename has 20092487105 43 stripped; Merit is searched by the real one."""
    path, row = certificate
    assert reader.read(path).serial == row['SerialNum']


@needs_files
def test_the_labelled_fields_come_back_as_written(certificate):
    path, row = certificate
    fields = reader.read_fields(reader.extract_text(path))

    assert fields['BuoyRating'] == row['BuoyRating']
    assert fields['Zones'] == row['Zones']
    assert fields['CustomerRefNum'] == row['CustomerRefNum']
    assert fields['Customer'] == 'Constellation'
    assert fields['Rig'] == 'Laguna Star'


# -- files that must be refused -------------------------------------------

def test_a_file_whose_name_is_not_a_certificate_number_is_refused(tmp_path):
    """There is no way to tell which joint it belongs to, so it is not guessed."""
    stray = tmp_path / 'scan_0001.pdf'
    stray.write_bytes(b'%PDF-1.4\n')
    found = reader.read(stray)
    assert not found.ok
    assert 'not a certificate number' in found.problems[0]


def test_a_file_that_yields_no_text_is_refused(tmp_path):
    empty = tmp_path / 'COS Letter_1003-LGS-LGS017-2009248710543-25-1.pdf'
    empty.write_bytes(b'not really a pdf')
    found = reader.read(empty)
    assert not found.ok
    assert any('text' in problem for problem in found.problems)


# -- dates -----------------------------------------------------------------

@pytest.mark.parametrize('text, expected', [
    ('27-Aug-25', datetime(2025, 8, 27)),
    ('10-Aug-26', datetime(2026, 8, 10)),
    ('1-Jan-26', datetime(2026, 1, 1)),
    ('12-Feb-2026', datetime(2026, 2, 12)),
])
def test_the_templates_own_date_format_is_read(text, expected):
    assert reader.parse_date(text) == expected


@pytest.mark.parametrize('text', ['', None, 'N/A', 'TBC', 'see attached',
                                  'next year', '--'])
def test_something_that_is_not_a_date_is_left_alone(text):
    """A cell nobody filled in, and a cell somebody filled in with words."""
    assert reader.parse_date(text) is None


# -- the numeric date, which the generator can produce and could not read ---

@pytest.mark.parametrize('text, expected', [
    # Both ways of reading these land on the same day, so there is nothing
    # to guess. Sixty-two Hanwha certificates were refused over 7/7/26.
    ('7/7/26', datetime(2026, 7, 7)),
    ('7/7/27', datetime(2027, 7, 7)),
    ('12/12/26', datetime(2026, 12, 12)),
    ('1/1/2026', datetime(2026, 1, 1)),
    ('7-7-26', datetime(2026, 7, 7)),
    # And these only read one way at all, because the other is not a date:
    # there is no month 31, and no month 13.
    ('31/12/26', datetime(2026, 12, 31)),
    ('13/7/26', datetime(2026, 7, 13)),
    ('7/13/26', datetime(2026, 7, 13)),
])
def test_a_numeric_date_is_read_when_it_says_only_one_thing(text, expected):
    assert reader.parse_date(text) == expected


#: Each written the way a Texas office writes it, and what that means.
MONTH_FIRST_READINGS = {
    '3/11/26': datetime(2026, 3, 11),
    '08/10/2026': datetime(2026, 8, 10),
    '1/2/26': datetime(2026, 1, 2),
    '4/9/27': datetime(2027, 4, 9),
}


@pytest.mark.parametrize('text', sorted(MONTH_FIRST_READINGS))
def test_a_numeric_date_is_read_month_first(text):
    """
    These are Merton Riser's own documents, written in Texas from joint lists
    typed in the same office, where 3/11/26 means 11 March. Refusing it meant
    somebody filing the certificate by hand instead.
    """
    assert reader.parse_date(text) == MONTH_FIRST_READINGS[text]


def test_the_convention_is_one_line_and_says_which_way():
    """
    Not scattered through the parsing: it is a fact about where these
    documents come from, and it may one day stop being true.
    """
    assert reader.MONTH_FIRST is True


def test_the_other_order_is_used_only_when_month_first_is_not_a_date():
    """There is no month 13, so this is not a choice between two dates."""
    assert reader.parse_date('13/7/26') == datetime(2026, 7, 13)
    assert reader.parse_date('31/12/26') == datetime(2026, 12, 31)
    assert reader.parse_date('13/13/26') is None


def test_an_iso_date_is_read_and_has_no_order_to_decide():
    """The year comes first, so the other two cannot be swapped."""
    assert reader.parse_date('2026-08-10') == datetime(2026, 8, 10)


def test_a_date_that_reads_has_nothing_to_report():
    assert reader.date_trouble('7/7/26') is None
    assert reader.date_trouble('3/11/26') is None
    assert reader.date_trouble('10-Aug-26') is None
    assert reader.date_trouble('') is None


def test_the_trouble_is_reported_for_something_that_is_not_a_date():
    said = reader.date_trouble('TBC')
    assert 'TBC' in said
    assert '10-Aug-26' in said, 'and says what one looks like'


@pytest.mark.parametrize('text', [
    '1002-TID-003-1063016500176101-26-1',
    '10630165-001-76101',
    '029-26-TID-CON-CON',
])
def test_a_number_full_of_hyphens_is_not_mistaken_for_a_date(text):
    """Certificate numbers, serials and project numbers all look like this."""
    assert reader.parse_date(text) is None


def test_a_document_whose_dates_are_numeric_is_read_right_through():
    text = ('Certificate Number: 1002-TID-003-1063016500176101-26-1 \n'
            'Serial Number: 10630165-001-76101 \n'
            'Last Inspection Date: 3/11/26 Customer Reference: 3 \n'
            'Next Recommended Inspection By: 3/11/27 Buoyancy rating: PUP \n')
    fields = reader.read_fields(text)
    assert fields['IssueDate'] == '3/11/26'
    assert reader.parse_date(fields['IssueDate']) == datetime(2026, 3, 11)
    assert reader.parse_date(fields['NextInspectDate']) == datetime(2027, 3, 11)


# -- what a PDF actually looks like ----------------------------------------

#: Extracted from a real Deepwater Aquila certificate. Nothing here is tidied:
#: the certificate number is broken across three lines after its hyphens, the
#: label "Next Recommended Inspection By" is broken after "Recommended", two
#: fields share a line, and every line carries trailing spaces.
PDF_TEXT = """ 
 
MERTON RISER 
CERTIFICATE of SERVICE 
Certificate Number: 
1001-DAQ-10-
1062992700176217-
26-1 
Serial Number: 10629927-001-76217 
Riser Type: 2025-11-01 RFID Number: N/A 
 Last Inspection Date: 09-Aug-26 Customer Reference: 10 
Next Recommended 
Inspection By:  09-Aug-27 Buoyancy rating: Slick 
Customer: Transocean Assigned Rig: Deepwater Aquila 
Merton Riser Project No.: 013-LAG Zones of use: A, B, C, D, E 
This certificate confirms that the above Drilling Riser Joint has been inspected 
and found to be fit for service per API-RP-16Q and between Merton Riser and Customer. 
"""


def test_a_certificate_number_broken_across_lines_is_rejoined():
    """A PDF breaks a long number after its hyphens; it is still one number."""
    assert reader.read_fields(PDF_TEXT)['certNum'] == \
        '1001-DAQ-10-1062992700176217-26-1'


def test_a_label_broken_across_lines_still_matches():
    """"Next Recommended Inspection By" does not fit its cell."""
    assert reader.read_fields(PDF_TEXT)['NextInspectDate'] == '09-Aug-27'


def test_two_fields_sharing_a_line_are_read_separately():
    fields = reader.read_fields(PDF_TEXT)
    assert fields['IssueDate'] == '09-Aug-26'
    assert fields['CustomerRefNum'] == '10'


def test_a_value_does_not_swallow_the_body_of_the_certificate():
    """Zones is the last labelled field; prose follows it."""
    assert reader.read_fields(PDF_TEXT)['Zones'] == 'A, B, C, D, E'


def test_every_field_of_a_real_certificate_is_found():
    fields = reader.read_fields(PDF_TEXT)
    assert fields['SerialNum'] == '10629927-001-76217'
    assert fields['Customer'] == 'Transocean'
    assert fields['Rig'] == 'Deepwater Aquila'
    assert fields['ProjectNo'] == '013-LAG'
    assert 'RFID' not in fields          # N/A is not a value


def test_a_pdf_shaped_certificate_is_ready_to_file(tmp_path, monkeypatch):
    """The whole point: this is what decides whether Merit can be told."""
    monkeypatch.setattr(reader, 'extract_text', lambda _path: PDF_TEXT)
    stray = tmp_path / 'COS Letter_1001-DAQ-10-1062992700176217-26-1.pdf'
    stray.write_bytes(b'%PDF-1.4\n')

    found = reader.read(stray)
    assert found.ok, found.problems
    assert found.serial == '10629927-001-76217'
    assert found.issue_date == datetime(2026, 8, 9)
    assert found.expiry_date == datetime(2027, 8, 9)


# -- the date on the signature line ----------------------------------------

def test_the_signature_line_is_dated_the_day_it_is_generated():
    """
    The template's own date is typed in, not a placeholder.

    Every certificate generated from it carried whatever day the template was
    last edited, so a certificate issued in August went out signed 10-Oct-2025.
    """
    from docx import Document as _Document
    from features.cos.generator import COSGenerator

    generator = COSGenerator()
    if not TEMPLATE.exists():
        pytest.skip('the COS template is not present')

    document = _Document(str(TEMPLATE))
    generator._stamp_signature_date(document, datetime(2026, 8, 20))

    signature = [cell.text for table in document.tables for row in table.rows
                 for cell in row.cells if 'Merton Riser' in cell.text
                 and 'PE#' in cell.text]
    assert signature, 'the signature line was not found'
    assert '20-Aug-2026' in signature[0]
    assert '10-Oct-2025' not in signature[0]


def test_stamping_leaves_every_other_mention_of_merton_riser_alone():
    """The body names "Merton Riser Document OPS-570-PQ-1001-12"."""
    from docx import Document as _Document
    from features.cos.generator import COSGenerator

    if not TEMPLATE.exists():
        pytest.skip('the COS template is not present')

    document = _Document(str(TEMPLATE))
    COSGenerator()._stamp_signature_date(document, datetime(2026, 8, 20))

    body = ' '.join(cell.text for table in document.tables for row in table.rows
                    for cell in row.cells)
    assert 'OPS-570-PQ-1001-12' in body
