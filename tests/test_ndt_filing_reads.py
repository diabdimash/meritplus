"""
The NDT filing reads an inspection through the domain, and writes it alone.

filing.py walked `components` and `subComponents` itself to count what an
inspection already held. It reads through domain.model now, which keeps
Merit's keys for each part beside its name so the one place this tool writes
to can still be found; building the saveInspection payload is the only thing
left handling Merit's shape, in payload.py.
"""

import json
import pathlib

from domain.model import Inspection
from features.ndt import filing, payload

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'

#: What Merit's own screen posted: one NDT file on the box end, four on the
#: main tube, none on the pin.
SENT = json.loads((FIXTURES / 'save_inspection_ndt.json').read_text())


def test_a_part_keeps_merit_s_keys_beside_its_names():
    parts = Inspection.from_merit(SENT).sub_components
    ndt = [p for p in parts if p.key == 'zndt']
    assert sorted(p.component_key for p in ndt) == ['box', 'mainTube', 'pin']
    main = next(p for p in ndt if p.component_key == 'mainTube')
    assert (main.name, main.component) == ('NDT', 'Main-Tube')


def test_an_inspection_s_type_code_is_read_bare_or_named():
    assert Inspection.from_merit(SENT).type_code == 1
    row = json.loads((FIXTURES / 'search_inspections.json').read_text())
    assert Inspection.from_merit(
        row['data']['inspections'][0]).type_code == 3


def test_what_is_already_there_is_counted_from_the_domain():
    assert filing.count_attachments(SENT) == 5
    assert filing.count_here(SENT) == 4
    assert filing.names_here(SENT) == [
        'LIO-DODI-44673-CK.scn', 'LIO-DODI-44673-KL.scn',
        'LIO-DODI-44673-MW.CSV', 'NOB-VIK-DDS1-042-MW.scn']


def test_a_removal_would_take_only_what_is_on_the_main_tube():
    going = filing.would_go(SENT)
    assert [a['originalFilename'] for a in going] == filing.names_here(SENT)
    assert 'NOB-VAK-DDS1-017-BR.CSV' not in [a['originalFilename']
                                             for a in going]


def test_a_candidate_is_read_from_the_domain():
    one = filing.candidates([SENT['data']['inspection']])[0]
    assert (one.id, one.kind, one.already, one.already_here) == (
        'f4aeacec-b0f3-11ef-b866-0242ac120002', filing.MAJOR, 5, 4)


def test_nothing_on_the_record_is_nothing_to_count():
    for nothing in ({}, {'id': 'i'}, {'components': None},
                    {'components': {'mainTube': None}},
                    {'components': {'mainTube': {'subComponents': []}}},
                    'not a record'):
        assert filing.count_attachments(nothing) == 0
        assert filing.count_here(nothing) == 0
        assert filing.names_here(nothing) == []
        assert filing.would_go(nothing) == []


def test_the_write_half_is_the_payload_module_s():
    """Re-exported, so every caller asking filing for it gets the same one."""
    assert filing.with_attachments is payload.with_attachments
    assert filing.without_attachments is payload.without_attachments
    assert filing.attachment is payload.attachment
    assert (filing.COMPONENT, filing.NDT) == (payload.COMPONENT, payload.NDT)
