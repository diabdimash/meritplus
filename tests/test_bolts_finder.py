"""
Reading bolt and insert inspections off Merit's search, and ranging them.

The rows are the captured ones. What the page says about a row -- its
serial, its site, its date, its kind -- is read here once, so the table, the
counts and the sentence somebody types the number back against cannot
disagree about what a row is.
"""

import json
import pathlib
from datetime import datetime, timedelta

from features.bolts import finder

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
SEARCH = json.loads((FIXTURES / 'search_bolts_inspections.json').read_text())
RECORD = json.loads((FIXTURES / 'get_bolts_inspection.json').read_text())

#: The captured rows' date, as this machine reads the stamp.
WHEN = datetime.fromtimestamp(1733032800)


def rows():
    return SEARCH['inspections']


# -- one row --------------------------------------------------------------

def test_a_search_row_is_read_whole():
    one = finder.read(rows()[0])
    assert one.id == '8fd8c320-4630-11f0-98a7-0242ac120002'
    assert one.serial == 'PE 42-015'
    assert one.rfid == 'E2004712CAA068211D490103'
    assert one.site == 'Diamond BlackRhino - Offshore'
    assert one.site_id == 'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'
    assert one.asset_type == 0 and one.asset == 'Bolt'
    assert one.kind == 'Major'
    assert one.status == 'CONFIRMED'
    assert one.when == WHEN
    assert one.created_by == 'Reece Silverman'
    assert one.confirmed_by == 'Jan Swanepoel'


def test_the_full_record_spells_the_same_things_differently():
    """
    `assettype` and `serialnumber` on the record, `assetType` and
    `serialNumber` on the row. A reader that knew one would read the other
    as blank, and blank is what a wrong choice looks like on screen.
    """
    one = finder.read(RECORD['data']['inspection'])
    assert one.serial == 'PE-09-006'
    assert one.asset_type == 0


def test_the_kind_codes_are_merits_own():
    """Pinned against the catalog so the two cannot drift."""
    from domain import catalog
    assert catalog.name_of('AssetTypes', finder.BOLT) == 'Bolt'
    assert catalog.name_of('AssetTypes', finder.INSERT) == 'Insert'
    assert finder.asset_name(finder.INSERT) == 'Insert'


def test_the_kind_is_chosen_from_what_came_back():
    """Merit is asked for both kinds; the choice is made here."""
    row = json.loads(json.dumps(rows()[1]))
    row['boltInsert']['assetType'] = finder.INSERT
    found = finder.read_all([rows()[0], row])
    assert [f.serial for f in finder.of_kind(found, finder.BOLT)] == \
        ['PE 42-015']
    assert [f.serial for f in finder.of_kind(found, finder.INSERT)] == \
        ['PE 30-018']
    assert len(finder.of_kind(found, None)) == 2


def test_an_unknown_kind_is_said_by_its_code():
    """A wrong word cannot hide a wrong choice if the code is beside it."""
    row = json.loads(json.dumps(rows()[0]))
    row['boltInsert']['assetType'] = 7
    assert finder.read(row).asset == 'kind 7'
    del row['boltInsert']['assetType']
    assert finder.read(row).asset == 'unknown kind'


def test_a_row_without_an_id_is_not_a_row():
    assert finder.read({'boltInsert': {}}) is None
    assert finder.read('nonsense') is None
    assert len(finder.read_all(rows() + [None, {}])) == 2


# -- the range ------------------------------------------------------------

def test_the_range_is_inclusive_at_both_ends():
    found = finder.read_all(rows())
    assert len(finder.within(found, WHEN, WHEN)) == 2
    assert len(finder.within(found, WHEN + timedelta(seconds=1), None)) == 0
    assert len(finder.within(found, None, WHEN - timedelta(seconds=1))) == 0


def test_no_range_means_everything_dated():
    found = finder.read_all(rows())
    assert len(finder.within(found, None, None)) == 2


def test_an_undated_inspection_is_never_inside_a_range():
    """
    A range is a decision about dates, and a record without one cannot be
    inside it. It is counted, so it is neither deleted by accident nor
    forgotten.
    """
    row = json.loads(json.dumps(rows()[0]))
    row['dateCreated'] = None
    found = finder.read_all([row] + rows()[1:])
    assert len(finder.within(found, None, None)) == 1
    assert [u.serial for u in finder.undated(found)] == ['PE 42-015']


# -- what it comes to -------------------------------------------------------

def test_counts_by_site_and_kind_most_first():
    found = finder.read_all(rows())
    assert finder.by(found, 'site') == {'Diamond BlackRhino - Offshore': 2}
    assert finder.by(found, 'asset') == {'Bolt': 2}
    assert finder.by(found, 'status') == {'CONFIRMED': 2}


def test_the_sentence_restates_every_choice():
    """
    The number alone does not say whether the right site was chosen. The
    sentence is what somebody reads, and then types the number back against.
    """
    found = finder.read_all(rows())
    said = finder.sentence(found, ['Diamond BlackRhino - Offshore'],
                           datetime(2024, 1, 1), datetime(2024, 12, 31),
                           finder.BOLT)
    assert said == ('2 bolt inspections on Diamond BlackRhino - Offshore '
                    'inspected between 01 Jan 2024 and 31 Dec 2024.')


def test_the_sentence_says_both_kinds_and_no_range_plainly():
    found = finder.read_all(rows())
    assert finder.sentence(found, ['A', 'B'], None, None, None) == \
        '2 bolt and insert inspections on A, B, whenever inspected.'
    assert 'inspected from 01 Jan 2024.' in finder.sentence(
        found, ['A'], datetime(2024, 1, 1), None, None)


# -- the page carries what it wears ------------------------------------------

def test_every_class_the_page_draws_is_in_its_own_stylesheet():
    """
    The page first borrowed class names from the NDT tool's stylesheet
    without loading it, so the busy line, the dialog and the table were
    unstyled on the real page. Features must not import each other, so
    what this page needs it carries.
    """
    import inspect
    import re
    from features.bolts import look, page
    source = inspect.getsource(page)
    assert 'ndt-' not in source
    worn = set(re.findall(r'class="(bi-[a-z-]+)', source)) | \
        set(re.findall(r"classes\('(bi-[a-z-]+)", source))
    assert worn, 'the page wears something'
    for name in worn:
        assert f'.{name}' in look.CSS, name
    assert 'ui.add_head_html(look.CSS)' in source
