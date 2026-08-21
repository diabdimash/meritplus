"""
One implementation of Merit's library-document endpoints.

A certificate and a data book are the same record to Merit, told apart by an
attachment type. They were built and posted in two features that each had their
own copy of the endpoint, the envelope and the headers, and `searchRisers` had
a third copy here -- so a fix to one was a fix to one, and the fixes made to
the certificate path had never reached the data book path.
"""

import json
from datetime import datetime
from unittest import mock

import pytest

from core.api_client import (ATTACHMENT_CERTIFICATE, ATTACHMENT_DATA_BOOK,
                             MeritAPIClient)

D = datetime


class FakeAuth:
    """Enough of an AuthManager for the client to make a request through."""

    def __init__(self):
        self.cookies = {'session': 'abc'}
        self.session = mock.Mock()
        self.sent = []

    def get_session_headers(self):
        return {'Content-Type': 'application/json', 'Accept': '*/*',
                'User-Agent': 'Mozilla/5.0', 'X-Requested-With': 'XMLHttpRequest'}

    def answer(self, status=200, body=None):
        response = mock.Mock(status_code=status)
        response.json = lambda: (body if body is not None else {'success': True})
        self.session.request.return_value = response
        return response


@pytest.fixture
def auth():
    return FakeAuth()


@pytest.fixture
def client(auth):
    return MeritAPIClient(auth)


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / 'COS Letter_1001-DAQ-a-b-26-1.pdf'
    path.write_bytes(b'%PDF-1.4 nine bytes')
    return path


def call(auth):
    """The keyword arguments of the last request the client made."""
    return auth.session.request.call_args.kwargs


def document(auth):
    """The library document of the last request."""
    return call(auth)['json']['data']['librarydocument']


# -- uploading the file ----------------------------------------------------

def test_the_stored_name_comes_back(client, auth, pdf):
    auth.answer(201, {'data': {'GeneratedFilename': 'stored-123.pdf'}})
    assert client.upload_library_file(pdf) == 'stored-123.pdf'


def test_a_file_upload_does_not_declare_itself_json(client, auth, pdf):
    """
    The session headers say application/json. Sent with a file, requests cannot
    set the multipart boundary and Merit stores something it cannot read.
    """
    auth.answer(201, {'data': {'GeneratedFilename': 'stored-123.pdf'}})
    client.upload_library_file(pdf)
    headers = call(auth)['headers']
    assert 'Content-Type' not in headers
    assert 'files' in call(auth)


def test_a_file_that_is_not_there_is_not_uploaded(client, auth, tmp_path):
    assert client.upload_library_file(tmp_path / 'absent.pdf') is None
    assert not auth.session.request.called


def test_merit_refusing_the_file_gives_nothing_back(client, auth, pdf):
    auth.answer(500, {})
    assert client.upload_library_file(pdf) is None


def test_merit_accepting_the_file_but_naming_nothing_gives_nothing_back(
        client, auth, pdf):
    """A document saved against no stored name points at nothing."""
    auth.answer(201, {'data': {}})
    assert client.upload_library_file(pdf) is None


# -- recording the document ------------------------------------------------

FIELDS = dict(riser_id='r-1', site_id='s-1', generated_filename='stored.pdf',
              original_filename='COS Letter.pdf', size_in_bytes=9,
              number='1001-DAQ-a-b-26-2')


def test_a_certificate_is_recorded_as_one(client, auth):
    auth.answer(200, {'success': True})
    ok, why = client.save_library_document(
        attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    assert ok and why == ''
    assert document(auth)['attachmentType'] == '1'


def test_a_data_book_is_recorded_as_one(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_DATA_BOOK, **FIELDS)
    assert document(auth)['attachmentType'] == '4'


def test_the_number_and_the_file_are_carried_through(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    body = document(auth)
    assert body['certificateNumber'] == '1001-DAQ-a-b-26-2'
    assert body['generatedFilename'] == 'stored.pdf'
    assert body['originalFilename'] == 'COS Letter.pdf'
    assert body['sizeInBytes'] == 9


def test_the_joint_and_the_site_both_point_at_the_one_document(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    body = document(auth)
    document_id = body['id']
    assert body['riserLibraryDocuments'][0] == {
        'riserid': 'r-1', 'librarydocumentid': document_id,
        'iscurrentcertificate': False}
    assert body['siteLibraryDocuments'][0] == {
        'siteid': 's-1', 'librarydocumentid': document_id}


def test_current_is_said_the_same_way_in_both_places(client, auth):
    """
    Set apart, Merit shows the document as superseded while the joint still
    points at it as the one in force.
    """
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE,
                                 is_current=True, **FIELDS)
    body = document(auth)
    assert body['isCurrentCertificate'] is True
    assert body['riserLibraryDocuments'][0]['iscurrentcertificate'] is True


def test_no_expiry_is_sent_as_nothing(client, auth):
    """A data book does not expire; Merit takes null and not a zero."""
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_DATA_BOOK,
                                 issue_date=D(2026, 8, 10), **FIELDS)
    assert document(auth)['certificateExpirationDate'] is None


def test_dates_are_sent_as_whole_seconds(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(
        attachment_type=ATTACHMENT_CERTIFICATE, issue_date=D(2026, 8, 10),
        expiry_date=D(2027, 8, 10), **FIELDS)
    body = document(auth)
    assert body['certificateIssueDate'] == int(D(2026, 8, 10).timestamp())
    assert body['certificateExpirationDate'] == int(D(2027, 8, 10).timestamp())


def test_the_revision_given_is_the_revision_sent(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE,
                                 revision=3, **FIELDS)
    assert document(auth)['revision'] == 3


def test_the_request_says_which_riser_it_is_about(client, auth):
    """Merit's own screens send a Referer, so this one does too."""
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    assert 'riserid=r-1' in call(auth)['headers']['Referer']


def test_the_payload_is_json_merit_can_read(client, auth):
    auth.answer(200, {'success': True})
    client.save_library_document(attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    json.dumps(call(auth)['json'])  # raises if anything in it is not encodable


@pytest.mark.parametrize('status, body, expected', [
    (200, {'success': False, 'message': 'Duplicate number'}, 'Duplicate number'),
    (200, {'success': False}, 'Merit refused it'),
    (403, {}, 'Merit answered 403'),
])
def test_a_refusal_says_what_merit_said(client, auth, status, body, expected):
    auth.answer(status, body)
    ok, why = client.save_library_document(
        attachment_type=ATTACHMENT_CERTIFICATE, **FIELDS)
    assert not ok and why == expected


# -- the two together ------------------------------------------------------

def test_the_file_goes_up_before_the_record_points_at_it(client, auth, pdf):
    auth.answer(201, {'data': {'GeneratedFilename': 'stored-123.pdf'}})

    posted = []

    def record(method, url, **kw):
        posted.append(url)
        if url.endswith('/libraryFiles'):
            return mock.Mock(status_code=201,
                             json=lambda: {'data': {'GeneratedFilename': 'stored-123.pdf'}})
        return mock.Mock(status_code=200, json=lambda: {'success': True})

    auth.session.request.side_effect = record
    ok, why = client.file_library_document(
        pdf, riser_id='r-1', site_id='s-1', number='N-1',
        attachment_type=ATTACHMENT_CERTIFICATE)
    assert ok, why
    assert [u.rsplit('/', 1)[-1] for u in posted] == \
        ['libraryFiles', 'saveLibraryDocument']


def test_nothing_is_recorded_when_the_file_will_not_upload(client, auth, pdf):
    auth.answer(500, {})
    ok, why = client.file_library_document(
        pdf, riser_id='r-1', site_id='s-1', number='N-1',
        attachment_type=ATTACHMENT_CERTIFICATE)
    assert not ok and 'upload' in why
    assert all('saveLibraryDocument' not in str(c)
               for c in auth.session.request.call_args_list)


def test_the_size_recorded_is_the_size_on_disk(client, auth, pdf):
    def record(method, url, **kw):
        if url.endswith('/libraryFiles'):
            return mock.Mock(status_code=201,
                             json=lambda: {'data': {'GeneratedFilename': 'g.pdf'}})
        return mock.Mock(status_code=200, json=lambda: {'success': True})

    auth.session.request.side_effect = record
    client.file_library_document(pdf, riser_id='r', site_id='s', number='N',
                                 attachment_type=ATTACHMENT_CERTIFICATE)
    assert document(auth)['sizeInBytes'] == pdf.stat().st_size


# -- finding the joint -----------------------------------------------------

ROSTER = {'success': True, 'data': {'risers': [
    {'id': 'r-1', 'serialNumber': '11053607-001-76192', 'jointNumber': 'LGS-045',
     'status': {'id': 3}, 'rig': {'name': 'Deepwater Aquila'}},
    {'id': 'r-2', 'serialNumber': '20091483-10450', 'jointNumber': 'LGS-046'},
]}}


def test_a_serial_is_matched_however_it_is_punctuated(client, auth):
    """Merit holds 11053607-001-76192; a filename holds 1105360700176192."""
    auth.answer(200, ROSTER)
    assert client.find_riser_by_serial('s-1', '1105360700176192')['id'] == 'r-1'
    assert client.find_riser_by_serial('s-1', '11053607-001-76192')['id'] == 'r-1'


def test_a_serial_not_on_the_site_finds_nothing(client, auth):
    auth.answer(200, ROSTER)
    assert client.find_riser_by_serial('s-1', '99999999') is None


def test_a_riser_with_no_serial_matches_no_document(client, auth):
    auth.answer(200, {'success': True,
                      'data': {'risers': [{'id': 'r-3', 'serialNumber': ''}]}})
    assert client.find_riser_by_serial('s-1', '') is None


def test_the_joint_number_comes_back_with_it(client, auth):
    auth.answer(200, ROSTER)
    assert client.find_riser_by_serial('s-1', '20091483-10450')['jointNumber'] \
        == 'LGS-046'


def test_a_site_is_read_once_however_many_serials_are_looked_up(client, auth):
    """Fifty documents fetched the same roster fifty times."""
    auth.answer(200, ROSTER)
    for _ in range(50):
        client.find_riser_by_serial('s-1', '20091483-10450')
    assert auth.session.request.call_count == 1


def test_two_sites_are_two_reads(client, auth):
    auth.answer(200, ROSTER)
    client.find_riser_by_serial('s-1', '20091483-10450')
    client.find_riser_by_serial('s-2', '20091483-10450')
    assert auth.session.request.call_count == 2
