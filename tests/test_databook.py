"""
Data books, and the joint each one belongs to.

This feature had no tests at all while carrying its own copy of every Merit
call, so none of the fixes made to the certificate path had reached it. It
files through the shared client now; what is tested here is what is genuinely
its own -- reading a serial out of a filename, and how far it will go to match
a shortened one.
"""

from unittest import mock

import pytest

from features.databook.uploader import DataBookUploader


class FakeAuth:
    def __init__(self):
        self.cookies = {}
        self.session = mock.Mock()

    def is_authenticated(self):
        return True

    def get_session_headers(self):
        return {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'}


@pytest.fixture
def uploader():
    return DataBookUploader(FakeAuth())


def roster(uploader, risers):
    uploader.merit.risers_on_site = lambda site_id: risers


# -- reading the filename --------------------------------------------------

@pytest.mark.parametrize('filename, expected', [
    ('SN-11053607-001-76192 Data Book.pdf', '11053607-001-76192'),
    ('SN-11053607-001.pdf', '11053607-001'),
    ('SN-11053607-0012.pdf', '11053607-0012'),
    ('11053607-001-76192.pdf', '11053607-001-76192'),
    ('Databook 20091483-10450.pdf', '20091483-10450'),
    ('SN-20091483-10450 Data Book.pdf', '20091483-10450'),
])
def test_a_serial_is_read_out_of_the_name(uploader, filename, expected):
    assert uploader.extract_serial_from_filename(filename) == expected


def test_the_longest_form_wins(uploader):
    """
    The short patterns match inside the long ones. Tried the other way round,
    a name carrying the whole serial gives up only the first half of it.
    """
    assert uploader.extract_serial_from_filename('SN-11053607-001-76192.pdf') \
        == '11053607-001-76192'


@pytest.mark.parametrize('filename', [
    'Data Book.pdf', 'scan001.pdf', '', 'SN-.pdf'])
def test_a_name_with_no_serial_gives_nothing_rather_than_a_guess(uploader, filename):
    assert uploader.extract_serial_from_filename(filename) is None


# -- finding the joint -----------------------------------------------------

FULL = {'id': 'r-1', 'serialNumber': '11053607-001-76192', 'jointNumber': 'A-1'}
SHORT = {'id': 'r-2', 'serialNumber': '11053607', 'jointNumber': 'A-2'}
SHARES_PREFIX = {'id': 'r-3', 'serialNumber': '11053607', 'jointNumber': 'A-3'}
OTHER = {'id': 'r-4', 'serialNumber': '90000000-999', 'jointNumber': 'B-1'}


def test_an_exact_serial_is_matched(uploader):
    roster(uploader, [FULL, OTHER])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192')['id'] == 'r-1'


def test_punctuation_does_not_stop_an_exact_match(uploader):
    roster(uploader, [FULL])
    assert uploader.find_riser_by_serial('s', '1105360700176192')['id'] == 'r-1'


def test_a_serial_merit_holds_only_part_of_is_matched(uploader):
    """The filename carries the whole number; the riser carries the first part."""
    roster(uploader, [SHORT, OTHER])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192')['id'] == 'r-2'


def test_an_exact_match_is_preferred_to_a_partial_one(uploader):
    roster(uploader, [SHORT, FULL])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192')['id'] == 'r-1'


def test_two_joints_sharing_a_prefix_are_refused_not_guessed(uploader):
    """
    It took the first of however many matched. On a site where several joints
    share the first eight digits, that filed the book against whichever came
    back first, silently and permanently.
    """
    roster(uploader, [SHORT, SHARES_PREFIX])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192') is None


def test_a_serial_on_no_riser_finds_nothing(uploader):
    roster(uploader, [OTHER])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192') is None


def test_nothing_is_looked_up_for_no_serial(uploader):
    roster(uploader, [FULL])
    assert uploader.find_riser_by_serial('s', '') is None


def test_a_fragment_too_short_to_mean_anything_matches_nothing(uploader):
    """Three digits would match most of a site."""
    roster(uploader, [{'id': 'r-9', 'serialNumber': '001', 'jointNumber': 'C-1'}])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192') is None


def test_signing_out_stops_the_lookup(uploader):
    uploader.auth_manager.is_authenticated = lambda: False
    roster(uploader, [FULL])
    assert uploader.find_riser_by_serial('s', '11053607-001-76192') is None


# -- filing it -------------------------------------------------------------

def test_a_data_book_is_filed_as_one(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document = \
        lambda path, **kw: (sent.update(kw), (True, ''))[1]

    book = tmp_path / 'SN-11053607-001-76192 Data Book.pdf'
    book.write_bytes(b'%PDF')
    ok, why = uploader.create_data_book(
        riser_id='r-1', site_id='s-1', file_path=str(book),
        document_number='SN-11053607-001-76192 Data Book', issued_by='A Tester')

    assert ok and why == ''
    assert sent['attachment_type'] == '2'          # Riser Data Book
    assert sent['issued_by'] == 'A Tester'


def test_a_data_book_does_not_expire_and_supersedes_nothing(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document = \
        lambda path, **kw: (sent.update(kw), (True, ''))[1]
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    uploader.create_data_book(riser_id='r', site_id='s', file_path=str(book),
                             document_number='book')
    assert sent['expiry_date'] is None
    assert sent['is_current'] is False


def test_nobody_is_the_default_signatory(uploader):
    """It defaulted to AFG, and the page defaulted to a colleague's name."""
    import inspect
    for method in (DataBookUploader.create_data_book,
                   DataBookUploader.upload_databook):
        assert inspect.signature(method).parameters['issued_by'].default == ''


def test_the_document_number_is_the_filename(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document = \
        lambda path, **kw: (sent.update(kw), (True, ''))[1]
    roster(uploader, [FULL])
    book = tmp_path / 'SN-11053607-001-76192 Data Book.pdf'
    book.write_bytes(b'%PDF')

    ok, why, riser = uploader.upload_databook(
        str(book), '11053607-001-76192', 's-1', issued_by='A Tester')

    assert ok, why
    assert sent['number'] == 'SN-11053607-001-76192 Data Book'
    assert riser['jointNumber'] == 'A-1'


def test_a_book_for_a_joint_that_is_not_there_is_reported(uploader, tmp_path):
    roster(uploader, [OTHER])
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    ok, why, riser = uploader.upload_databook(str(book), '11053607-001', 's-1')
    assert not ok and '11053607-001' in why and riser is None


def test_merits_reason_for_refusing_is_passed_back(uploader, tmp_path):
    uploader.merit.file_library_document = \
        lambda path, **kw: (False, 'Duplicate document number')
    roster(uploader, [FULL])
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    ok, why, _ = uploader.upload_databook(str(book), '11053607-001-76192', 's-1')
    assert not ok and why == 'Duplicate document number'


# -- which kind of data book -----------------------------------------------

def test_the_ordinary_kind_is_what_it_files_as_unless_told_otherwise():
    """
    It filed every data book as 4, Re-Manufacture -- a particular kind rather
    than the usual one -- and Merit counts the three separately, so they went
    into the wrong bucket with nothing on screen to show it.
    """
    from domain import catalog
    from features.databook.uploader import DEFAULT_DATA_BOOK_TYPE
    assert DEFAULT_DATA_BOOK_TYPE == '2'
    assert catalog.document_type_name(2) == 'Riser Data Book'


def test_every_kind_merit_knows_is_offered():
    from domain import catalog
    from features.databook.uploader import DATA_BOOK_TYPES
    assert set(DATA_BOOK_TYPES) == {'2', '4', '12'}
    for code, name in DATA_BOOK_TYPES.items():
        assert catalog.document_type_name(int(code)) == name


@pytest.mark.parametrize('code', ['2', '4', '12'])
def test_the_kind_chosen_is_the_kind_filed(uploader, tmp_path, code):
    sent = {}
    uploader.merit.file_library_document =         lambda path, **kw: (sent.update(kw), (True, ''))[1]
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    uploader.create_data_book(riser_id='r', site_id='s', file_path=str(book),
                              document_number='book', attachment_type=code)
    assert sent['attachment_type'] == code


def test_the_kind_carries_through_the_whole_upload(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document =         lambda path, **kw: (sent.update(kw), (True, ''))[1]
    roster(uploader, [FULL])
    book = tmp_path / 'SN-11053607-001-76192.pdf'
    book.write_bytes(b'%PDF')
    uploader.upload_databook(str(book), '11053607-001-76192', 's-1',
                             attachment_type='12')
    assert sent['attachment_type'] == '12'


def test_nothing_chosen_falls_back_to_the_ordinary_kind(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document =         lambda path, **kw: (sent.update(kw), (True, ''))[1]
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    uploader.create_data_book(riser_id='r', site_id='s', file_path=str(book),
                              document_number='book', attachment_type='')
    assert sent['attachment_type'] == '2'
