"""
What a sheet asks for, against what Merit holds, and the check after.

The check is the half that makes this safe to try live: whether
saveBoltInsert patches or replaces is not known from the outside, and a
replacement built from a partial understanding erases fields nobody meant
to touch. Every save is followed by a read, and the record after is held
against the record before.
"""

import copy
import json
import pathlib

from features.bolts import changes, fields
from features.bolts.sheet import Row

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
ASSETS = json.loads((FIXTURES / 'search_bolts_inserts.json').read_text())
RECORD = json.loads((FIXTURES / 'get_bolt_insert.json').read_text())['boltInsert']


def rows():
    return ASSETS['boltsAndInserts']


# -- matching ---------------------------------------------------------------

def test_serials_match_spaces_and_case_aside():
    plan = changes.match([Row(2, 'ne42-12', {'rfid': 'X'}),
                          Row(3, 'NE 25-15', {'rfid': 'Y'}),
                          Row(4, 'NE 99-99', {'rfid': 'Z'})], rows())
    assert [p.serial for p in plan.matched] == ['NE 42-12', 'NE 25-15']
    assert plan.matched[0].asset_id == 'a3b9a936-efcd-11ef-9dd2-0242ac130003'
    assert plan.matched[0].site == 'Diamond BlackRhino - Offshore'
    assert [r.serial for r in plan.unmatched] == ['NE 99-99']


def test_a_serial_naming_two_assets_on_one_site_says_that():
    """
    The message used to say "on more than one site", which was a guess about
    the cause rather than the fact, and it was wrong the first time somebody
    met it: two assets, one site.
    """
    twin = copy.deepcopy(rows()[0])
    twin['id'] = 'other'
    plan = changes.match([Row(2, 'NE 42-12', {'rfid': 'X'})], rows() + [twin])
    assert plan.matched == []
    doubt = plan.ambiguous[0]
    assert doubt.row.serial == 'NE 42-12'
    assert doubt.why == ('NE 42-12 is the serial of 2 assets, all on Diamond '
                         'BlackRhino - Offshore. A sheet keyed by serial '
                         'cannot say which one, so this row is left alone.')


def test_a_serial_naming_assets_on_two_sites_names_both():
    twin = copy.deepcopy(rows()[0])
    twin['id'] = 'other'
    twin['rig'] = {'id': 'c220e420', 'name': 'Diamond BlackRhino - Onshore'}
    plan = changes.match([Row(2, 'NE 42-12', {'rfid': 'X'})], rows() + [twin])
    assert plan.ambiguous[0].why == (
        'NE 42-12 is the serial of 2 assets, on Diamond BlackRhino - '
        'Offshore and Diamond BlackRhino - Onshore. A sheet keyed by serial '
        'cannot say which one, so this row is left alone.')


def test_the_index_keeps_every_asset_a_serial_names():
    twin = copy.deepcopy(rows()[0])
    twin['id'] = 'other'
    by = changes.index(rows() + [twin])
    assert len(by['NE42-12']) == 2
    assert len(by['NE25-15']) == 1


# -- diffing ------------------------------------------------------------------

def test_a_value_already_so_is_not_a_change():
    got = changes.diff(RECORD, {'risermodel': 'HMF-H',
                                'markinginformation': 'NE 42-13',
                                'rfid': None})
    assert [c.field.key for c in got] == ['markinginformation']
    assert got[0].before == 'NE 42-12' and got[0].after == 'NE 42-13'
    # Plain characters: this line goes to a console whose encoding is
    # whatever the machine's is.
    assert got[0].said == 'Marking: NE 42-12 -> NE 42-13'


def test_clearing_a_field_that_is_empty_is_not_a_change_either():
    assert changes.diff(RECORD, {'rfid': None}) == []
    assert len(changes.diff(RECORD, {'partnumber': None})) == 1


def test_the_plan_knows_what_it_will_do_and_what_it_will_not():
    plan = changes.match([Row(2, 'NE 42-12', {'markinginformation': 'NE 42-13',
                                              'risermodel': 'HMF-H'}),
                          Row(3, 'NE 25-15', {'risermodel': 'HMF-H'})], rows())
    changes.settle(plan.matched[0], RECORD)
    same = copy.deepcopy(RECORD)
    same['id'] = 'a3b9a954-efcd-11ef-9dd2-0242ac130003'
    changes.settle(plan.matched[1], same)
    assert [p.serial for p in plan.to_do] == ['NE 42-12']
    assert [p.serial for p in plan.already_so] == ['NE 25-15']
    assert plan.change_count == 1
    assert [f.label for f in plan.fields_touched] == ['Marking']


# -- the sentence ------------------------------------------------------------

def test_the_sentence_says_changes_assets_fields_and_what_was_not_used():
    plan = changes.match([Row(2, 'NE 42-12', {'markinginformation': 'a',
                                              'rfid': 'b'}),
                          Row(3, 'NE 25-15', {'risermodel': 'HMF-H'}),
                          Row(4, 'NE 99-99', {'rfid': 'c'})], rows())
    changes.settle(plan.matched[0], RECORD)
    same = copy.deepcopy(RECORD)
    changes.settle(plan.matched[1], same)
    said = changes.sentence(plan, ['Diamond BlackRhino - Offshore'])
    assert said == ('2 changes on 1 asset, to Marking and RFID, on '
                    'Diamond BlackRhino - Offshore.')
    assert changes.asides(plan) == [
        '1 row already says what Merit holds, so nothing changes there.',
        '1 serial on the sheet is not an asset on these sites.']


def test_the_sentence_says_a_doubtful_serial_as_a_fact_about_assets():
    twin = copy.deepcopy(rows()[0])
    twin['id'] = 'other'
    plan = changes.match([Row(2, 'NE 42-12', {'rfid': 'X'})], rows() + [twin])
    assert changes.asides(plan) == [
        '1 serial names more than one asset, so it cannot be used.']
    assert 'more than one site' not in changes.sentence(plan, ['A'])


# -- the check after ----------------------------------------------------------

def asked(**values):
    return [changes.Change(fields.by_key()[k], fields.current(RECORD, fields.by_key()[k]), v)
            for k, v in values.items()]


def test_a_save_that_did_what_was_asked_and_nothing_else_passes():
    after = copy.deepcopy(RECORD)
    after['markingInformation'] = 'NE 42-13'
    assert changes.verify(RECORD, after, asked(markinginformation='NE 42-13')) == []


def test_a_change_that_did_not_land_is_named():
    """A key Merit ignored -- most likely one this tool derived."""
    wrong = changes.verify(RECORD, copy.deepcopy(RECORD),
                           asked(partnumber='H999'))
    assert wrong == ['Part number did not change: still H460-13-303, asked '
                     'for H999']


def test_a_field_that_moved_unasked_is_named_and_is_the_thing_that_stops_a_run():
    """
    Merit treating the save as a replacement and erasing what the save did
    not carry. The one outcome that must stop the run on the first asset.
    """
    after = copy.deepcopy(RECORD)
    after['markingInformation'] = 'NE 42-13'
    after['partNumber'] = None
    after['maximumHardnessRequired'] = None
    wrong = changes.verify(RECORD, after, asked(markinginformation='NE 42-13'))
    assert wrong == [
        'Part number moved without being asked: H460-13-303 became empty',
        'Max hardness moved without being asked: 334 became empty']


def test_a_lost_riser_link_is_named_too():
    after = copy.deepcopy(RECORD)
    after['riser'] = None
    assert 'riser moved without being asked' in \
        changes.verify(RECORD, after, [])


def test_merits_spellings_of_the_same_value_do_not_count_as_movement():
    after = copy.deepcopy(RECORD)
    after['maximumHardnessRequired'] = 334          # was '334'
    after['nominalDiameter'] = '3.731'              # was 3.731
    assert changes.verify(RECORD, after, []) == []


def test_the_caveats_are_plural_when_there_are_several():
    twin = copy.deepcopy(rows()[0])
    twin['id'] = 'other'
    plan = changes.match([Row(2, 'NE 42-12', {'rfid': 'X'}),
                          Row(3, 'NE 99-99', {'rfid': 'Y'}),
                          Row(4, 'NE 98-98', {'rfid': 'Z'})], rows() + [twin])
    said = changes.asides(plan)
    assert said == ['2 serials on the sheet are not an asset on these sites.',
                    '1 serial names more than one asset, so it cannot be '
                    'used.']
