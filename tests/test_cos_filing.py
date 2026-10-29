"""
What Merit is told when a certificate is filed.

Three things it records were being decided by this app on its own and shown on
no screen: who issued the certificate, what number the document goes under, and
whether it supersedes the one before it. Who issued it defaulted to a
colleague's name, so a run made by anybody who never saw the field was recorded
in the customer's system as issued by them.
"""

import datetime
from unittest import mock

import pytest
from nicegui import app

from features.cos import filing_details, results
from features.cos.state import CosState

D = datetime.datetime


# -- which value becomes the document number -------------------------------

def number(source, **kw):
    return filing_details._document_number({'number_source': source}, **kw)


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
    for name, _title in filing_details.NUMBER_SOURCES:
        assert number(name, **VALUES), name


# What reaches Merit from these choices is covered in test_merit_client.py,
# which owns the payload now that both features build it the one way.

# -- remembering it --------------------------------------------------------

@pytest.fixture
def store():
    held = {}
    with mock.patch.object(type(app.storage), 'user',
                           property(lambda self: held)):
        yield held


def test_nothing_remembered_yet_asks_for_a_name_and_assumes_the_rest(store):
    assert filing_details._filing_defaults() == {'issued_by': '',
                                       'number_source': 'certNum',
                                       'is_current': True}


def test_what_was_filed_with_last_time_comes_back(store):
    filing_details._remember_filing({'issued_by': 'A Tester',
                           'number_source': 'SerialNum',
                           'is_current': False})
    assert filing_details._filing_defaults() == {'issued_by': 'A Tester',
                                       'number_source': 'SerialNum',
                                       'is_current': False}


def test_off_is_remembered_as_off_and_not_as_nothing(store):
    """A switch turned off reads as absent unless the default is asked for."""
    filing_details._remember_filing({'issued_by': 'A Tester',
                           'number_source': 'certNum', 'is_current': False})
    assert filing_details._filing_defaults()['is_current'] is False


def test_the_details_survive_without_a_browser_to_remember_them():
    """
    Read outside a request, app.storage.user raises. The dialog still opens.
    """
    assert filing_details._filing_defaults()['number_source'] == 'certNum'
    filing_details._remember_filing({'issued_by': 'x', 'number_source': 'certNum',
                           'is_current': True})


# -- filing a run a few at a time ------------------------------------------

class FakeJob:
    """Enough of a job to hold what a run knows about itself."""

    def __init__(self):
        self.payload = {'rows': [{}, {}, {}]}


def named(*names):
    from pathlib import Path
    return [Path(n) for n in names]


def test_everything_is_ticked_to_begin_with():
    """A run is generated to be filed; empty boxes over a button that files
    them all anyway say two different things about the same state."""
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf', 'c.pdf')
    assert results._picked_names(job, documents) == {'a.pdf', 'b.pdf', 'c.pdf'}


def test_one_can_be_taken_out():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf', 'c.pdf')
    results._picked_names(job, documents)
    results._toggle_document(CosState(), job, 'b.pdf', False)
    assert results._picked_names(job, documents) == {'a.pdf', 'c.pdf'}


def test_one_can_be_put_back():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf')
    results._picked_names(job, documents)
    results._toggle_document(CosState(), job, 'b.pdf', False)
    results._toggle_document(CosState(), job, 'b.pdf', True)
    assert results._picked_names(job, documents) == {'a.pdf', 'b.pdf'}


def test_all_of_them_can_be_cleared_at_once():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf')
    results._pick_all_documents(CosState(), job, documents, False)
    assert results._picked_names(job, documents) == set()


def test_a_certificate_already_in_merit_is_never_picked_again():
    """Filing it twice puts two of the same certificate on the joint."""
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf')
    job.payload['filed_names'] = ['a.pdf']
    assert results._picked_names(job, documents) == {'b.pdf'}


def test_selecting_everything_still_skips_what_is_filed():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf', 'c.pdf')
    job.payload['filed_names'] = ['b.pdf']
    results._pick_all_documents(CosState(), job, documents, True)
    assert results._picked_names(job, documents) == {'a.pdf', 'c.pdf'}


def test_a_run_filed_in_two_goes_knows_what_it_has_sent():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf', 'c.pdf')
    results._pick_all_documents(CosState(), job, documents, False)
    results._toggle_document(CosState(), job, 'a.pdf', True)
    job.payload['filed_names'] = ['a.pdf']

    # the rest are still there to send
    job.payload.pop('to_file')
    assert results._picked_names(job, documents) == {'b.pdf', 'c.pdf'}


def test_a_fully_filed_run_has_nothing_left_to_pick():
    job = FakeJob()
    documents = named('a.pdf', 'b.pdf')
    job.payload['filed_names'] = ['a.pdf', 'b.pdf']
    assert results._picked_names(job, documents) == set()
    assert results._filed_names(job) == {'a.pdf', 'b.pdf'}
