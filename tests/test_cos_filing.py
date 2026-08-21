"""
What Merit is told when a certificate is filed.

Three things it records were being decided by this app on its own and shown on
no screen: who issued the certificate, what number the document goes under, and
whether it supersedes the one before it. Who issued it defaulted to a
colleague's name, so a run made by anybody who never saw the field was recorded
in the customer's system as issued by them.
"""

import datetime
import os
from unittest import mock

import pytest
from nicegui import app

from features.cos import page, uploader

D = datetime.datetime


# -- which value becomes the document number -------------------------------

def number(source, **kw):
    return page._document_number({'number_source': source}, **kw)


VALUES = dict(certificate_number='1001-DAQ-LGS045-2009148310450-26-2',
              serial='20091483-10450', reference='LGS-045')


def test_the_certificate_number_is_the_default():
    assert number('certNum', **VALUES) == VALUES['certificate_number']
    assert number('', **VALUES) == VALUES['certificate_number']
    assert number(None, **VALUES) == VALUES['certificate_number']


def test_the_serial_can_be_chosen_instead():
    assert number('SerialNum', **VALUES) == '20091483-10450'


def test_the_customer_reference_can_be_chosen_instead():
    assert number('CustomerRefNum', **VALUES) == 'LGS-045'


@pytest.mark.parametrize('source', ['SerialNum', 'CustomerRefNum'])
def test_an_empty_column_gives_nothing_rather_than_the_certificate_number(source):
    """
    The caller refuses the row on this. Falling back would file the document
    under a number nobody chose, which is only ever found by somebody searching
    for the number they expected and getting nothing back.
    """
    assert number(source, certificate_number=VALUES['certificate_number']) == ''


def test_every_offered_source_is_one_this_can_resolve():
    for name, _title in page.NUMBER_SOURCES:
        assert number(name, **VALUES), name


# -- what reaches Merit ----------------------------------------------------

def send(**kw):
    """Call create_certificate and give back the payload it posted."""
    up = uploader.COSUploader()
    up.upload_file = lambda path: 'generated.pdf'
    up.session = mock.Mock()
    up.session.post.return_value = mock.Mock(status_code=200,
                                             json=lambda: {'success': True})
    os.makedirs('outputs/temp', exist_ok=True)
    probe = 'outputs/temp/_filing_probe.pdf'
    with open(probe, 'wb') as handle:
        handle.write(b'x')
    try:
        fields = dict(riser_id='r', site_id='s', file_path=probe,
                      certificate_number='1001-DAQ-LGS045-2009148310450-26-2',
                      issue_date=D(2026, 8, 10), expiry_date=D(2027, 8, 10))
        fields.update(kw)
        up.create_certificate(**fields)
    finally:
        os.remove(probe)
    return up.session.post.call_args.kwargs['json']['data']['librarydocument']


def test_the_name_given_is_the_name_recorded():
    assert send(issued_by='A Tester')['certificateIssuedBy'] == 'A Tester'


def test_nobody_is_recorded_when_nobody_is_given():
    """Rather than a colleague, which is what it used to be."""
    assert send()['certificateIssuedBy'] == ''


def test_a_certificate_is_current_by_default():
    assert send()['isCurrentCertificate'] is True


def test_it_can_be_filed_without_standing_the_last_one_down():
    document = send(is_current=False)
    assert document['isCurrentCertificate'] is False
    # the same answer on the joint's own link to it, or Merit shows the
    # document as superseded while the joint still points at it as current
    assert document['riserLibraryDocuments'][0]['iscurrentcertificate'] is False


def test_the_number_filed_is_the_one_the_caller_chose():
    assert send(certificate_number='20091483-10450')['certificateNumber'] \
        == '20091483-10450'


def test_the_revision_is_read_from_the_number_when_none_is_given():
    assert send()['revision'] == 2


def test_an_explicit_revision_wins_over_the_number():
    """
    Filed under a serial, the number carries no revision to read. The caller
    knows it from the certificate and says so.
    """
    assert send(certificate_number='20091483-10450', revision=2)['revision'] == 2


def test_a_number_with_no_revision_in_it_falls_back_to_one():
    assert send(certificate_number='20091483-10450')['revision'] == 1


# -- remembering it --------------------------------------------------------

@pytest.fixture
def store():
    held = {}
    with mock.patch.object(type(app.storage), 'user',
                           property(lambda self: held)):
        yield held


def test_nothing_remembered_yet_asks_for_a_name_and_assumes_the_rest(store):
    assert page._filing_defaults() == {'issued_by': '',
                                       'number_source': 'certNum',
                                       'is_current': True}


def test_what_was_filed_with_last_time_comes_back(store):
    page._remember_filing({'issued_by': 'A Tester',
                           'number_source': 'SerialNum',
                           'is_current': False})
    assert page._filing_defaults() == {'issued_by': 'A Tester',
                                       'number_source': 'SerialNum',
                                       'is_current': False}


def test_off_is_remembered_as_off_and_not_as_nothing(store):
    """A switch turned off reads as absent unless the default is asked for."""
    page._remember_filing({'issued_by': 'A Tester',
                           'number_source': 'certNum', 'is_current': False})
    assert page._filing_defaults()['is_current'] is False


def test_the_details_survive_without_a_browser_to_remember_them():
    """
    Read outside a request, app.storage.user raises. The dialog still opens.
    """
    assert page._filing_defaults()['number_source'] == 'certNum'
    page._remember_filing({'issued_by': 'x', 'number_source': 'certNum',
                           'is_current': True})
