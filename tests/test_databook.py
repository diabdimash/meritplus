"""
Data books, and the joint each one belongs to.

This feature had no tests at all while carrying its own copy of every Merit
call, so none of the fixes made to the certificate path had reached it. It
files through the shared client now; what is tested here is what is genuinely
its own -- what kind of library document a data book is filed as. Which
joint a file belongs to is features/databook/identify.py's, and
tests/test_databook_identify.py's.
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
    held = inspect.signature(DataBookUploader.create_data_book).parameters
    assert held['issued_by'].default == ''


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


def test_nothing_chosen_falls_back_to_the_ordinary_kind(uploader, tmp_path):
    sent = {}
    uploader.merit.file_library_document =         lambda path, **kw: (sent.update(kw), (True, ''))[1]
    book = tmp_path / 'book.pdf'
    book.write_bytes(b'%PDF')
    uploader.create_data_book(riser_id='r', site_id='s', file_path=str(book),
                              document_number='book', attachment_type='')
    assert sent['attachment_type'] == '2'


# -- the tour --------------------------------------------------------------

def test_the_tour_lights_what_the_page_draws(monkeypatch):
    """Every step said to be on the page from the start is drawn by it."""
    from features.databook import page, tour
    from page_tree import drawn_page
    from tour_check import missing

    made = drawn_page(monkeypatch, page, page.create_databook_page)
    assert missing(made, tour.STEPS) == []


def test_the_tours_example_rows_are_drawn_by_the_matcher():
    """The example list is built from identify's own words for each match."""
    from features.databook import tour
    rows = next(s for s in tour.STEPS if s.sample).sample_html()
    assert rows.count('class="sheet-row"') == 5
    assert 'names more than one joint (DAQ-021, DAQ-022)' in rows
    assert 'no joint on this rig is named in the file' in rows


def test_the_tours_example_is_drawn_in_the_data_books_panel():
    """
    Drawn where the list goes, with the panel's own head and counts, and the
    list itself named as the real one is once it has files, so the step
    lights the same part on the page and in the example.
    """
    from features.databook import tour
    step = next(s for s in tour.STEPS if s.sample)
    assert step.sample_at == '[data-tour="db-books"]'
    assert step.target == '[data-tour="db-sheet"]'
    shown = step.sample_html()
    assert shown.count('data-tour="db-sheet"') == 1
    assert '5 files, 2 without a joint' in shown
    assert shown.count('class="q-checkbox ') == 6
    assert 'tabindex="0"' not in shown


def test_choosing_the_joint_a_doubtful_file_shows_accepts_it(monkeypatch):
    """
    A file naming two joints shows the first in its box. Choosing that same
    joint returned early -- "it is already that joint" -- and left the row
    unaccepted, unfileable, until another joint was picked and then this one.
    """
    from features.databook import identify, page
    monkeypatch.setattr(page, '_render_table', lambda state: None)
    monkeypatch.setattr(page, '_render_actions', lambda state, panels: None)
    one = identify.Joint('r1', 'S-1', 'J-001')
    two = identify.Joint('r2', 'S-2', 'J-002')
    state = {'joints': [one, two], 'rows': [
        {'match': identify.Match(joint=one, identifier='J-001',
                                 where='the filename', others=[two])}]}
    assert state['rows'][0]['match'].state == 'ambiguous'

    page._joint_picked(state, 0, 'r1')

    match = state['rows'][0]['match']
    assert match.state == 'matched' and match.joint is one
    assert match.where == 'what you chose'
