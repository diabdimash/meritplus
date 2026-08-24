"""
The two searches the wider dashboard runs on, read from real responses.

tests/fixtures/search_assessments.json and search_library.json were captured
from Merit. They pin what nothing else in the repository records: what an
assessment row carries, what it does not, and that one library endpoint answers
for certificates, data books and dispositions alike.
"""

import json
from pathlib import Path
from unittest import mock

from core.api_client import MeritAPIClient
from domain import catalog

FIXTURES = Path(__file__).parent / 'fixtures'


def load(name):
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


class FakeAuth:
    def __init__(self, body):
        self.cookies = {}
        self.session = mock.Mock()
        self.sent = []

        def request(method, url, **kw):
            self.sent.append((url, kw.get('json')))
            return mock.Mock(status_code=200, json=lambda: body)

        self.session.request.side_effect = request

    def get_session_headers(self):
        return {'Content-Type': 'application/json'}


def client(body):
    auth = FakeAuth(body)
    return MeritAPIClient(auth), auth


# -- assessments -----------------------------------------------------------

def test_the_assessments_come_back():
    api, _ = client(load('search_assessments'))
    assert len(api.search_assessments(['site-1'])) == 3


def test_the_total_is_kept_even_when_a_page_is_shorter():
    """129 assessments, three in the page. The dashboard wants the 129."""
    api, _ = client(load('search_assessments'))
    api.search_assessments(['site-1'])
    assert api._last_total == 129


def test_it_asks_the_right_endpoint_for_the_right_site():
    api, auth = client(load('search_assessments'))
    api.search_assessments(['site-1'])
    url, payload = auth.sent[0]
    assert url.endswith('/searchAssessments')
    assert payload['data']['filters']['siteids'] == ['site-1']


def test_an_assessment_row_names_the_riser_it_is_about():
    """No second call per row: the joint, serial, account and site are here."""
    riser = load('search_assessments')['assessments'][0]['riser']
    assert riser['jointNumber'] == '90'
    assert riser['serialNumber'] == '11053607-001-76200'
    assert riser['account']['name'] == 'Transocean'
    assert riser['site']['name'] == 'Deepwater Aquila'


def test_the_workflow_state_decodes_to_the_diagram():
    """DRAFT, PENDING, CONFIRMED, REJECTED -- the assessment workflow exactly."""
    first = load('search_assessments')['assessments'][0]
    assert first['status']['name'] == 'CONFIRMED'
    assert catalog.assessment_status_name(first['status']['id']) == 'CONFIRMED'
    assert catalog.assessment_status_name(1) == 'DRAFT'
    assert catalog.assessment_status_name(2) == 'PENDING'
    assert catalog.assessment_status_name(4) == 'REJECTED'


def test_the_riser_condition_and_state_are_two_different_scales():
    """
    riser.status is damage severity; riserState is where the joint is in its
    life. Read as one thing, a severe joint and a withdrawn one would land in
    the same bucket.
    """
    rows = load('search_assessments')['assessments']
    assert catalog.riser_status_name(rows[0]['riser']['status']['id']) == 'MODERATE'
    assert catalog.riser_state_name(rows[0]['riserState']) == 'Active'
    assert catalog.riser_status_name(rows[2]['riser']['status']['id']) == 'SEVERE'
    assert catalog.riser_state_name(rows[2]['riserState']) == 'Not in Program'


def test_an_assessment_may_have_no_inspection_behind_it():
    """
    Created by hand rather than confirmed off an inspection, which the
    assessment workflow allows: "(manual) Create then Save".
    """
    rows = load('search_assessments')['assessments']
    assert rows[0]['riser']['inspection']['type']['name'] == 'Annual'
    assert rows[1]['riser']['inspection']['id'] is None


def test_who_did_it_is_on_every_row():
    """A dimension Merit's own dashboard never charts."""
    rows = load('search_assessments')['assessments']
    assert {row['assessor'] for row in rows} == {'Peter Ma', 'Drew  Freeman'}
    assert all(row['approver'] for row in rows)


def test_the_next_inspection_dates_are_not_in_the_list():
    """
    They are on the assessment detail only. Anything about when an inspection
    is next due cannot be answered from this search, and assuming otherwise
    would put a due date on the page that nothing produced.
    """
    first = load('search_assessments')['assessments'][0]
    assert not [key for key in first if 'next' in key.lower()]
    assert not [key for key in first['riser'] if 'next' in key.lower()]


# -- the document library --------------------------------------------------

def test_the_documents_come_back():
    api, _ = client(load('search_library'))
    assert len(api.search_library(['site-1'])) == 3


def test_it_asks_the_library_endpoint():
    api, auth = client(load('search_library'))
    api.search_library(['site-1'], document_types=[6])
    url, payload = auth.sent[0]
    assert url.endswith('/searchLibrary')
    assert payload['data']['filters']['documentTypes'] == [6]


def test_one_endpoint_answers_for_every_kind_of_document():
    """
    Certificates, data books and dispositions are all library documents, told
    apart by documentType. Merit's dashboard shows them as three separate
    counts; they come from one place.
    """
    assert catalog.document_type_name(1) == 'Merton Riser Certificate'
    assert catalog.document_type_name(2) == 'Riser Data Book'
    assert catalog.document_type_name(6) == 'Riser Disposition Report'
    assert catalog.document_type_name(14) == 'Bolt / Insert Disposition Report'


def test_the_dispositions_captured_are_dispositions():
    for document in load('search_library')['libraryDocuments']:
        assert catalog.document_type_name(document['documentType']) \
            == 'Riser Disposition Report'


def test_a_disposition_carries_no_expiry_but_does_carry_an_issue_date():
    """A certificate expires; a disposition report does not."""
    first = load('search_library')['libraryDocuments'][0]
    assert first['certificateExpirationDate'] is None
    assert isinstance(first['certificateIssueDate'], int)


def test_a_document_is_named_by_its_title_and_its_file():
    first = load('search_library')['libraryDocuments'][0]
    assert first['certificateTitle'] == 'CVD Disposition July 2026'
    assert first['originalFilename'].endswith('.xlsx')
    assert first['sizeInBytes'] > 0


# -- what this app has been filing -----------------------------------------

def test_the_databook_uploader_files_under_the_wrong_type():
    """
    Recorded rather than fixed here, because changing it changes what is
    written into a customer's system and that is not a test's call.

    The uploader sends attachmentType 4. Merit calls 4 "Re-Manufacture Data
    Book"; a riser data book is 2. Merit's own dashboard counts the two
    separately, so every data book filed by this app is in the wrong bucket.
    """
    from core.api_client import ATTACHMENT_DATA_BOOK
    assert ATTACHMENT_DATA_BOOK == '4'
    assert catalog.document_type_name(4) == 'Re-Manufacture Data Book'
    assert catalog.document_type_name(2) == 'Riser Data Book'


def test_the_cos_generator_files_under_the_right_type():
    from core.api_client import ATTACHMENT_CERTIFICATE
    assert catalog.document_type_name(int(ATTACHMENT_CERTIFICATE)) \
        == 'Merton Riser Certificate'
