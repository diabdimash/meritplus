"""
What gets written into the customer's system of record.

None of this could be tested before. The rules lived in a closure inside an
async handler in features/cos/page.py, twice over -- once for certificates
somebody uploaded and once for ones the app had just generated -- and the
only way to reach either was to create a job first.

So `find_riser_by_serial` had tests, `file_library_document` had tests, and
the part deciding *which riser gets which document* had none, which is the
part features/cos/reader.py opens by calling silent, permanent, and
discovered by a customer.
"""
from datetime import datetime
from pathlib import Path

import pytest

from domain.model import Riser
from features.cos import filing

JULY = datetime(2026, 7, 7)
NEXT = datetime(2027, 7, 7)

CHOICES = {'number_source': 'certNum', 'issued_by': 'D Abdimash',
           'is_current': True}


class FakeMerit:
    """Merit, as far as a filing run can tell."""

    def __init__(self, risers=None, refuse=None):
        #: serial -> the riser record Merit returns
        self.risers = risers or {}
        #: document name -> why Merit would not take it
        self.refuse = refuse or {}
        self.filed = []

    def find_riser_by_serial(self, site_id, serial):
        self.site_asked = site_id
        return self.risers.get(serial)

    def file_library_document(self, file_path, **fields):
        name = Path(file_path).name
        if name in self.refuse:
            return False, self.refuse[name]
        self.filed.append({'file': name, **fields})
        return True, ''


A_NUMBER = '1002-TID-003-1063016500176101-26-1'


def an_item(name='COS Letter_A.pdf', serial='S-1', number=A_NUMBER, **kw):
    fields = {'issue_date': JULY, 'expiry_date': NEXT, **kw}
    return filing.ToFile(
        name=name, document=Path(f'/tmp/{name}'), serial=serial,
        certificate_number=number, **fields)


def a_riser(riser_id='r-1', joint='TID-003'):
    return Riser(id=riser_id, joint_number=joint)


# -- which riser gets the document ---------------------------------------

def test_a_certificate_is_filed_against_the_riser_with_its_serial():
    merit = FakeMerit({'S-1': a_riser('r-9')})
    done = filing.file_all(merit, [an_item()], site_id='site-4',
                           choices=CHOICES)
    assert done.filed == 1 and done.refused == 0
    assert merit.filed[0]['riser_id'] == 'r-9'
    assert merit.filed[0]['site_id'] == 'site-4'
    assert merit.site_asked == 'site-4', 'looked up on the site being filed to'


def test_a_serial_not_on_that_site_is_refused_and_files_nothing():
    """
    The failure that matters. Filing it anywhere else would put a customer's
    certificate on the wrong joint, which nothing downstream would query.
    """
    merit = FakeMerit({})
    done = filing.file_all(merit, [an_item(serial='S-404')], site_id='s',
                           choices=CHOICES)
    assert done.filed == 0 and done.refused == 1
    assert merit.filed == []
    assert 'No riser S-404 on that site' in done.outcomes[0].said


def test_one_refusal_does_not_stop_the_rest():
    """A run of sixty with one bad serial should file the fifty-nine."""
    merit = FakeMerit({'S-1': a_riser(), 'S-3': a_riser('r-3')})
    items = [an_item(name='a.pdf', serial='S-1'),
             an_item(name='b.pdf', serial='S-2'),
             an_item(name='c.pdf', serial='S-3')]
    done = filing.file_all(merit, items, site_id='s', choices=CHOICES)
    assert done.filed == 2 and done.refused == 1
    assert done.filed_names == ['a.pdf', 'c.pdf']
    assert done.reasons == ['b.pdf: No riser S-2 on that site. Check the site '
                            'is the one this joint belongs to.']


# -- what number Merit records it under ----------------------------------

@pytest.mark.parametrize('source, expected', [
    ('certNum', A_NUMBER),
    ('SerialNum', 'S-1'),
    ('CustomerRefNum', 'REF-7'),
])
def test_the_document_number_comes_from_the_column_chosen(source, expected):
    merit = FakeMerit({'S-1': a_riser()})
    done = filing.file_all(
        merit, [an_item(reference='REF-7')], site_id='s',
        choices={**CHOICES, 'number_source': source})
    assert done.filed == 1
    assert merit.filed[0]['number'] == expected


def test_an_empty_column_refuses_rather_than_falling_back():
    """
    A document filed under a number nobody chose is only ever found by
    somebody searching for the number they expected and getting nothing.
    """
    merit = FakeMerit({'S-1': a_riser()})
    done = filing.file_all(merit, [an_item(reference='')], site_id='s',
                           choices={**CHOICES, 'number_source': 'CustomerRefNum'})
    assert done.refused == 1
    assert merit.filed == []
    assert 'Nothing to file it under' in done.outcomes[0].said


def test_the_reference_can_be_read_from_merits_own_riser_record():
    """
    Which is what the upload route does, because reader.Certificate reads
    the customer reference off the document and then does not keep it.

    Same number either way: the customer reference and the joint number are
    one field. fill.py declares `SERIAL, JOINT = 'SerialNum',
    'CustomerRefNum'` and puts Merit's jointNumber in that column, so a
    joint Merit calls 3 reaches the sheet as 3 and prints as 3.
    """
    merit = FakeMerit({'S-1': a_riser(joint='3')})
    done = filing.file_all(
        merit, [an_item(reference_from_riser='joint_number')], site_id='s',
        choices={**CHOICES, 'number_source': 'CustomerRefNum'})
    assert done.filed == 1
    assert merit.filed[0]['number'] == '3'


def test_a_sheet_row_and_an_uploaded_certificate_file_the_same_number():
    """
    The two routes, one joint, one answer. They are separate code paths
    reaching the same field by different names, which is exactly the kind of
    pair that drifts once nothing checks it.
    """
    choices = {**CHOICES, 'number_source': 'CustomerRefNum'}

    from_sheet = FakeMerit({'S-1': a_riser(joint='3')})
    filing.file_all(from_sheet, [an_item(reference='3')], site_id='s',
                    choices=choices)

    uploaded = FakeMerit({'S-1': a_riser(joint='3')})
    filing.file_all(uploaded, [an_item(reference_from_riser='joint_number')],
                    site_id='s', choices=choices)

    assert from_sheet.filed[0]['number'] == uploaded.filed[0]['number'] == '3'


def test_the_page_s_older_spelling_of_the_field_still_reads_the_joint_number():
    """
    features/cos/page.py names the field as Merit's row spells it, from when
    find_riser_by_serial handed back that row. The riser is a domain.Riser
    now; until the page says joint_number, its spelling is translated.
    """
    merit = FakeMerit({'S-1': a_riser(joint='3')})
    done = filing.file_all(
        merit, [an_item(reference_from_riser='jointNumber')], site_id='s',
        choices={**CHOICES, 'number_source': 'CustomerRefNum'})
    assert done.filed == 1
    assert merit.filed[0]['number'] == '3'


def test_an_item_carrying_its_own_reference_does_not_ask_the_riser():
    merit = FakeMerit({'S-1': a_riser(joint='3')})
    filing.file_all(
        merit, [an_item(reference='7', reference_from_riser='joint_number')],
        site_id='s', choices={**CHOICES, 'number_source': 'CustomerRefNum'})
    assert merit.filed[0]['number'] == '7'


# -- the rest of what Merit is told --------------------------------------

def test_the_revision_is_read_out_of_the_certificate_number():
    merit = FakeMerit({'S-1': a_riser()})
    filing.file_all(
        merit, [an_item(number='1002-TID-003-1063016500176101-26-3')],
        site_id='s', choices=CHOICES)
    assert merit.filed[0]['revision'] == 3


def test_a_number_with_no_revision_in_it_files_as_the_first():
    merit = FakeMerit({'S-1': a_riser()})
    filing.file_all(merit, [an_item(number='not a certificate number')],
                    site_id='s', choices=CHOICES)
    assert merit.filed[0]['revision'] == 1


def test_the_dates_and_the_person_filing_reach_merit():
    merit = FakeMerit({'S-1': a_riser()})
    filing.file_all(merit, [an_item()], site_id='s', choices=CHOICES)
    sent = merit.filed[0]
    assert sent['issue_date'] == JULY
    assert sent['expiry_date'] == NEXT
    assert sent['issued_by'] == 'D Abdimash'
    assert sent['is_current'] is True


@pytest.mark.parametrize('missing', ['issue_date', 'expiry_date'])
def test_a_certificate_without_both_dates_is_refused(missing):
    """
    The gate upstream stops this. Checked again because the cost of being
    wrong is a certificate dated today on a customer's joint.
    """
    merit = FakeMerit({'S-1': a_riser()})
    done = filing.file_all(merit, [an_item(**{missing: None})], site_id='s',
                           choices=CHOICES)
    assert done.refused == 1
    assert merit.filed == []
    assert 'dates do not read as dates' in done.outcomes[0].said


# -- what it says happened -----------------------------------------------

def test_merits_own_words_are_kept_when_it_refuses():
    """
    Rather than that it refused. A run that turned everything down for one
    reason read as a run that turned everything down.
    """
    merit = FakeMerit({'S-1': a_riser()},
                      refuse={'a.pdf': 'That document number already exists'})
    done = filing.file_all(merit, [an_item(name='a.pdf')], site_id='s',
                           choices=CHOICES)
    assert done.outcomes[0].said == 'That document number already exists'


def test_a_run_reports_how_far_along_it_is():
    merit = FakeMerit({'S-1': a_riser()})
    seen = []
    filing.file_all(merit, [an_item(name='a.pdf'), an_item(name='b.pdf')],
                    site_id='s', choices=CHOICES,
                    told=lambda at, total, name: seen.append((at, total, name)))
    assert seen == [(1, 2, 'a.pdf'), (2, 2, 'b.pdf')]


def test_it_runs_without_being_told_anything():
    """The progress callback is the page's business, not this module's."""
    merit = FakeMerit({'S-1': a_riser()})
    assert filing.file_all(merit, [an_item()], site_id='s',
                           choices=CHOICES).filed == 1


def test_nothing_to_file_is_not_an_error():
    assert filing.file_all(FakeMerit(), [], site_id='s',
                           choices=CHOICES).outcomes == []
