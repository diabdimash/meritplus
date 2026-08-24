"""
The paperwork: dispositions, data books and certificates.

All three are library documents told apart by a numeric type, and one endpoint
answers for all of them. The grouping is read from domain/catalog.py rather than
listed, so a type Merit adds later lands somewhere sensible on its own.

tests/fixtures/search_library.json is a real response; every row in it is a
disposition report, so the other kinds are built here.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from features.analytics import documents as d
from features.analytics.documents import (CERTIFICATES, DATA_BOOKS,
                                          DISPOSITIONS, OTHER, Document)

FIXTURES = Path(__file__).parent / 'fixtures'
NOW = datetime(2026, 8, 24)


def load(name):
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


def document(type_code=6, rig='Deepwater Aquila', expires_in=None,
             created_days_ago=10, title='A document', size=1000):
    return Document(
        document_id=f'{type_code}-{title}', title=title,
        filename=f'{title}.pdf', type_code=type_code, rig=rig,
        created=NOW - timedelta(days=created_days_ago),
        expires=None if expires_in is None else NOW + timedelta(days=expires_in),
        size=size)


# -- the grouping ----------------------------------------------------------

def test_every_document_type_merit_knows_lands_in_a_group():
    groups = d.type_groups()
    placed = sum(len(codes) for codes in groups.values())
    from domain import catalog
    known = next(c for name, c in catalog.catalogs().items()
                 if 'document' in name.lower())
    assert placed == len(known)


def test_the_groups_hold_what_they_should():
    groups = d.type_groups()
    assert 1 in groups[CERTIFICATES]       # Merton Riser Certificate
    assert 8 in groups[CERTIFICATES]       # Original Class Certificate
    assert 2 in groups[DATA_BOOKS]         # Riser Data Book
    assert 4 in groups[DATA_BOOKS]         # Re-Manufacture Data Book
    assert 6 in groups[DISPOSITIONS]       # Riser Disposition Report
    assert 14 in groups[DISPOSITIONS]      # Bolt / Insert Disposition Report
    assert 9 in groups[OTHER]              # Other


def test_a_document_knows_its_own_group():
    assert document(6).group == DISPOSITIONS
    assert document(2).group == DATA_BOOKS
    assert document(1).group == CERTIFICATES
    assert document(7).group == OTHER


# -- reading the real rows -------------------------------------------------

def test_a_real_library_row_becomes_a_document():
    row = load('search_library')['libraryDocuments'][0]
    one = d.document_from(row, 'Deepwater Corcovado - Offshore')
    assert one.title == 'CVD Disposition July 2026'
    assert one.filename.endswith('.xlsx')
    assert one.type_name == 'Riser Disposition Report'
    assert one.group == DISPOSITIONS
    assert one.rig == 'Deepwater Corcovado - Offshore'
    assert one.size == 61385


def test_a_disposition_has_an_issue_date_and_no_expiry():
    row = load('search_library')['libraryDocuments'][0]
    one = d.document_from(row, '')
    assert one.issued == datetime.fromtimestamp(1782882000)
    assert one.expires is None


def test_a_revision_is_kept_where_there_is_one():
    rows = load('search_library')['libraryDocuments']
    assert d.document_from(rows[1], '').revision == '4'
    assert d.document_from(rows[0], '').revision == ''


def test_a_row_with_no_id_is_not_a_document():
    assert d.document_from({'certificateTitle': 'x'}) is None


def test_every_row_in_the_capture_reads():
    rows = load('search_library')['libraryDocuments']
    assert all(d.document_from(row, 'r') for row in rows)


# -- counting --------------------------------------------------------------

def test_the_groups_are_counted():
    found = [document(6), document(6), document(2), document(1), document(7)]
    assert d.by_group(found) == {DISPOSITIONS: 2, DATA_BOOKS: 1,
                                 CERTIFICATES: 1, OTHER: 1}


def test_each_kind_is_counted_by_its_own_name():
    """
    Where a data book filed as Re-Manufacture shows up as one, which is the
    whole reason the type became a choice on the upload page.
    """
    found = [document(2, title='a'), document(4, title='b'),
             document(4, title='c')]
    assert d.by_type(found, DATA_BOOKS) == {'Re-Manufacture Data Book': 2,
                                            'Riser Data Book': 1}


def test_documents_are_counted_per_rig():
    found = [document(6, rig='Aquila'), document(6, rig='Aquila'),
             document(6, rig='Voyager')]
    assert d.by_rig(found) == {'Aquila': 2, 'Voyager': 1}


def test_a_document_with_no_rig_is_still_counted():
    assert d.by_rig([document(6, rig='')]) == {'Unattributed': 1}


# -- certificates in date --------------------------------------------------

def test_a_certificate_with_a_future_expiry_is_current():
    assert d.current_certificates([document(1, expires_in=30)], NOW) == 1


def test_a_lapsed_certificate_is_not():
    assert d.current_certificates([document(1, expires_in=-1)], NOW) == 0


def test_a_certificate_with_no_expiry_is_not_counted():
    """Merit's own spec filters those out; a certificate that never expires is
    not a certificate that is in date."""
    assert d.current_certificates([document(1, expires_in=None)], NOW) == 0


def test_only_certificates_count_as_certificates():
    """A disposition has no expiry and is not one however it is dated."""
    assert d.current_certificates([document(6, expires_in=30)], NOW) == 0


# -- finding one -----------------------------------------------------------

def test_the_newest_come_first():
    found = [document(6, created_days_ago=100, title='old'),
             document(6, created_days_ago=1, title='new'),
             document(6, created_days_ago=30, title='middling')]
    assert [one.label for one in d.recent(found)] == ['new', 'middling', 'old']


def test_the_list_can_be_cut_short_and_narrowed():
    found = [document(6, title=f'd{n}') for n in range(5)] + \
            [document(2, title='book')]
    assert len(d.recent(found, limit=2)) == 2
    assert [one.label for one in d.recent(found, group=DATA_BOOKS)] == ['book']


def test_a_document_with_no_date_sorts_last_rather_than_breaking():
    found = [Document('x', 'undated', 'f.pdf', 6), document(6, title='dated')]
    assert d.recent(found)[0].label == 'dated'


def test_how_much_is_held_can_be_totalled():
    found = [document(6, size=100), document(6, size=200), document(2, size=50)]
    assert d.total_size(found) == 350
    assert d.total_size(found, DISPOSITIONS) == 300


# -- reading it from Merit -------------------------------------------------

class FakeApi:
    def __init__(self, calls):
        self.calls = calls

    def search_library(self, site_ids, **kw):
        self.calls.append(tuple(site_ids))
        return load('search_library')['libraryDocuments']


def test_a_rig_is_one_request(monkeypatch):
    calls = []
    monkeypatch.setattr(d, 'MeritAPIClient', lambda auth: FakeApi(calls))
    found = d.read(None, [{'id': 's-1', 'name': 'Corcovado'}])
    assert len(calls) == 1
    assert len(found) == 3
    assert d.requests_for([{'id': 's-1'}]) == 1


def test_the_rig_is_remembered_on_each_document(monkeypatch):
    monkeypatch.setattr(d, 'MeritAPIClient', lambda auth: FakeApi([]))
    found = d.read(None, [{'id': 's-1', 'name': 'Corcovado'}])
    assert {one.rig for one in found} == {'Corcovado'}


def test_a_rig_that_cannot_be_read_does_not_stop_the_others(monkeypatch):
    class Broken:
        def search_library(self, site_ids, **kw):
            raise RuntimeError('Merit said no')

    monkeypatch.setattr(d, 'MeritAPIClient', lambda auth: Broken())
    assert d.read(None, [{'id': 's-1', 'name': 'X'}]) == []
