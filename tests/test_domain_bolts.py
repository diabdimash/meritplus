"""
Bolts and inserts, read once, in the domain.

The bolt finder read the same search rows domain.bolts reads, with its own
copy of both spellings. These pin what the domain reads off the two captured
shapes of a bolt inspection, and that the finder and the asset sheet's
matcher now give the domain's answer rather than one of their own.
"""

import json
import pathlib
from datetime import datetime

from domain.bolts import BoltInsert, BoltInspection

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


SEARCH = load('search_bolts_inspections.json')['inspections']
DETAIL = load('get_bolts_inspection.json')['data']


def test_a_search_row_carries_what_the_finder_lists():
    held = BoltInspection.from_merit(SEARCH[0])
    assert held.id == '8fd8c320-4630-11f0-98a7-0242ac120002'
    assert held.serial_number == 'PE 42-015'
    assert held.rfid == 'E2004712CAA068211D490103'
    assert held.rig == 'Diamond BlackRhino - Offshore'
    assert held.site_id == 'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'
    assert (held.asset_type, held.kind) == (0, 'Bolt')
    assert (held.type, held.type_name) == ('MAJOR', 'Major')
    assert held.status == 'CONFIRMED'
    assert held.date == datetime.fromtimestamp(1733032800)
    assert (held.created_by, held.confirmed_by) == ('Reece Silverman',
                                                    'Jan Swanepoel')


def test_the_full_record_spells_the_asset_lowercase_and_reads_the_same():
    held = BoltInspection.from_merit(DETAIL)
    assert held.serial_number == 'PE-09-006'
    assert (held.asset_type, held.kind) == (0, 'Bolt')
    assert held.site_id == 'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'


def test_an_empty_camel_case_kind_does_not_hide_the_lowercase_one():
    held = BoltInspection.from_merit({'id': 'i', 'boltInsert': {
        'assetType': None, 'assettype': 1}})
    assert (held.asset_type, held.kind) == (1, 'Insert')


def test_the_finder_lists_what_the_domain_reads():
    from features.bolts import finder
    for row in SEARCH:
        held, found = BoltInspection.from_merit(row), finder.read(row)
        assert (found.id, found.serial, found.rfid, found.site,
                found.site_id, found.asset_type, found.kind, found.status,
                found.when, found.created_by, found.confirmed_by) == (
            held.id, held.serial_number, held.rfid, held.rig, held.site_id,
            held.asset_type, held.type_name, held.status, held.date,
            held.created_by, held.confirmed_by)
    assert finder.read({'no': 'id'}) is None
    assert finder.read('not a row') is None


def test_the_asset_matcher_reads_serial_and_site_the_domain_s_way():
    from features.bolts import changes
    rows = load('search_bolts_inserts.json')['boltsAndInserts']
    assert rows
    by = changes.index(rows)
    for row in rows:
        held = BoltInsert.from_merit(row)
        assert held.serial_number
        assert row in by[changes.normalise(held.serial_number)]
    # A row the domain cannot read as an asset is indexed under nothing.
    assert changes.index([{'serialNumber': 'PE 1'}]) == {}
