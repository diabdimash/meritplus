"""
Reading bolt and insert inspections off Merit's search, and naming the group.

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


def varied():
    """The two captured rows, and two more that differ from them."""
    a, b = rows()
    c = json.loads(json.dumps(a))
    c['id'] = 'c'
    c['boltInsert']['assetType'] = finder.INSERT
    c['boltInsert']['serialNumber'] = 'IN 10-004'
    c['status'] = {'id': 2, 'name': 'PENDING'}
    c['createdBy'] = 'Eduardo Santos'
    d = json.loads(json.dumps(b))
    d['id'] = 'd'
    d['type'] = {'id': 2, 'name': 'Annual'}
    d['boltInsert']['site']['name'] = 'Diamond BlackRhino - Onshore'
    return finder.read_all([a, b, c, d])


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
    assert one.status == 'CONFIRMED' and one.status_said == 'Confirmed'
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
    found = varied()
    assert [f.serial for f in finder.of_kind(found, finder.INSERT)] == \
        ['IN 10-004']
    assert len(finder.of_kind(found, finder.BOLT)) == 3
    assert len(finder.of_kind(found, None)) == 4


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
    assert len(finder.within(finder.read_all(rows()), None, None)) == 2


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


# -- narrowing --------------------------------------------------------------

def test_nothing_off_keeps_everything():
    found = varied()
    off = {name: set() for name in finder.FACETS}
    assert finder.narrow(found, off) == found


def test_switching_an_option_off_leaves_those_rows_out():
    found = varied()
    off = {'status': {'PENDING'}, 'kind': set(), 'type': set(),
           'person': set()}
    kept = finder.narrow(found, off)
    assert all(r.status != 'PENDING' for r in kept) and len(kept) == 3
    off = {'status': set(), 'kind': {str(finder.BOLT)}, 'type': set(),
           'person': set()}
    assert [r.serial for r in finder.narrow(found, off)] == ['IN 10-004']
    off = {'status': set(), 'kind': set(), 'type': {'Annual'},
           'person': {'Eduardo Santos'}}
    assert len(finder.narrow(found, off)) == 2


def test_a_serial_prefix_ignores_case_and_spaces():
    """"PE42" finds "PE 42-015": people type serials every way there is."""
    found = varied()
    off = {name: set() for name in finder.FACETS}
    assert [r.serial for r in finder.narrow(found, off, ['pe42'])] == \
        ['PE 42-015']
    assert len(finder.narrow(found, off, ['PE 42', 'IN'])) == 2
    assert finder.prefixes(' PE 42 , IN 10,, ') == ['PE 42', 'IN 10']


def test_facets_carry_a_count_per_option():
    """
    Statuses and kinds are the known lists, so an option with no rows still
    shows as nought; people are what the rows say.
    """
    options = finder.facets(varied())
    status = {o['key']: o['count'] for o in options['status']}
    assert status == {'DRAFT': 0, 'PENDING': 1, 'CONFIRMED': 3, 'REJECTED': 0}
    kind = {o['label']: o['count'] for o in options['kind']}
    assert kind == {'Bolt': 3, 'Insert': 1}
    assert [(o['key'], o['count']) for o in options['type']] == \
        [('Annual', 1), ('Major', 3)]
    assert options['person'][0] == {'key': 'Reece Silverman',
                                    'label': 'Reece Silverman', 'count': 3}


# -- what it comes to -------------------------------------------------------

def test_counts_by_site_and_kind_most_first():
    found = finder.read_all(rows())
    assert finder.by(found, 'site') == {'Diamond BlackRhino - Offshore': 2}
    assert finder.by(found, 'asset') == {'Bolt': 2}
    assert finder.by(found, 'status') == {'CONFIRMED': 2}


def test_a_site_has_a_short_name_for_a_narrow_row():
    assert finder.short_site('Diamond BlackRhino - Offshore') == 'BlackRhino Off'
    assert finder.short_site('Diamond BlackRhino - Onshore') == 'BlackRhino On'
    assert finder.short_site('Noble Vanguard') == 'Vanguard'
    assert finder.short_site('') == ''


def test_the_sentence_restates_every_choice():
    """
    The number alone does not say whether the right site was chosen. The
    sentence is what somebody reads, and then types the number back against.
    """
    found = finder.read_all(rows())
    said = finder.sentence(found, ['Diamond BlackRhino - Offshore'],
                           datetime(2024, 1, 1), datetime(2024, 12, 31),
                           finder.BOLT)
    assert said == ('2 bolt inspections, on Diamond BlackRhino - Offshore, '
                    'inspected between 01 Jan 2024 and 31 Dec 2024.')


def test_the_sentence_says_the_narrowing_too():
    """
    A narrowing somebody forgot they made is exactly the kind of thing that
    deletes the wrong hundred.
    """
    found = varied()
    options = finder.facets(found)
    off = {'status': {'PENDING', 'DRAFT', 'REJECTED'}, 'kind': set(),
           'type': {'Annual'}, 'person': {'Eduardo Santos'}}
    group = finder.narrow(found, off, ['PE 42'])
    said = finder.describe(group, ['A', 'B'], None, datetime(2025, 1, 31),
                           off, ['PE 42'], options)
    assert said == ('1 bolt and insert inspection, on A and B, with status '
                    'Confirmed, of type Major, created by Reece Silverman, '
                    'with serial beginning PE 42, inspected up to '
                    '31 Jan 2025.')


def test_the_sentence_says_both_kinds_and_no_range_plainly():
    found = finder.read_all(rows())
    assert finder.describe(found, ['A', 'B'], None, None) == \
        '2 bolt and insert inspections, on A and B.'
    assert 'inspected from 01 Jan 2024.' in finder.describe(
        found, ['A'], datetime(2024, 1, 1), None)


def test_the_sentence_counts_with_commas():
    found = finder.read_all(rows() * 600)
    assert finder.describe(found, ['A'], None, None).startswith('1,200 ')
