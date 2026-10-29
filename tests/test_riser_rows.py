"""
A riser row, read once, in the domain.

Six features each turned a riser row into an id, a joint number, a serial
and a rig, each with its own idea of which spellings Merit uses. These pin
the domain's reading of every riser shape there is a fixture for, and then
check that each of those features now gives the domain's answer rather
than one of its own.
"""

import json
import pathlib
from datetime import datetime

from domain.model import Riser

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


ROW = load('search_risers.json')['rows'][0]


# -- every shape -------------------------------------------------------------

def test_a_search_row_carries_its_certificate_and_its_next_inspection():
    riser = Riser.from_merit(ROW)
    assert riser.id == 'f73afea2-960e-11ef-850b-0242ac180002'
    assert (riser.joint_number, riser.serial_number) == ('1', '10681554-001-9')
    assert riser.site_name == 'Deepwater Corcovado - Offshore'
    assert riser.site_id == 'r-1'
    assert riser.account == 'Transocean'
    assert riser.certificate_issued == datetime.fromtimestamp(1781758800)
    assert riser.certificate_expires == datetime.fromtimestamp(1813294800)
    assert riser.next_inspection == datetime.fromtimestamp(1813294800)
    assert riser.next_inspection_type == 'Annual'


def test_a_search_row_s_status_is_a_code_with_no_name():
    """`{"id": 3}`: the code is kept, and the name comes from the catalogue."""
    riser = Riser.from_merit(ROW)
    assert riser.status_code == 3
    assert riser.status == 'MODERATE'


def test_a_search_row_s_state_is_the_one_its_assessment_left():
    riser = Riser.from_merit(ROW)
    assert riser.state_code == 3
    assert riser.state == 'Active'


def test_get_riser_sends_its_status_bare():
    riser = Riser.from_merit(load('get_riser.json')['riser'])
    assert riser.status_code == 4
    assert riser.status == 'SIGNIFICANT'
    assert riser.site_name == 'Deepwater Corcovado - Offshore'
    assert riser.site_id == '7fe0acc0'
    # Its certificate is its attachment, a library document; not read here.
    assert riser.certificate_issued is None


def test_a_riser_inside_an_inspection_row_carries_site_and_state():
    row = load('search_inspections.json')['data']['inspections'][0]
    riser = Riser.from_merit(row['riser'])
    assert (riser.joint_number, riser.serial_number) == \
        ('BVS-016', '10656566-003-56189')
    assert riser.site_name == 'Constellation Brava Star'
    assert riser.state_code == 3
    assert riser.status_code == 4


def test_a_riser_inside_an_assessment_row_names_its_site_without_an_id():
    row = load('search_assessments.json')['assessments'][0]
    riser = Riser.from_merit(row['riser'])
    assert riser.joint_number == '90'
    assert riser.site_name == 'Deepwater Aquila'
    assert riser.site_id == ''


def test_a_riser_inside_get_inspection_spells_its_serial_lowercase():
    riser = Riser.from_merit(load('get_inspection.json')['inspection']['riser'])
    assert riser.serial_number
    assert riser.joint_number == ''


def test_water_depth_is_a_number_of_feet_where_one_is_held():
    assert Riser.from_merit({'id': 'r', 'waterDepth': 4000}).water_depth_feet \
        == 4000
    assert Riser.from_merit(load('get_riser.json')['riser']).water_depth_feet \
        is None


def test_nothing_is_not_a_riser():
    assert Riser.from_merit(None) is None
    assert Riser.from_merit({}) is None
    assert Riser.from_merit('r-1') is None
    assert Riser.from_merit({'id': None, 'jointNumber': '1'}).id == ''


# -- every feature that read one ----------------------------------------------

def test_the_dashboard_reads_the_domain_s_riser():
    from features.analytics import questions
    joint = questions._joint_from(ROW, 'elsewhere')
    riser = Riser.from_merit(ROW)
    assert (joint.riser_id, joint.joint_number, joint.serial, joint.rig,
            joint.account) == (riser.id, riser.joint_number,
                               riser.serial_number, riser.site_name,
                               riser.account)
    assert (joint.condition, joint.state) == (3, 3)
    assert questions._row_site(ROW) == 'r-1'


def test_the_dashboard_falls_back_to_the_rig_it_asked_for():
    from features.analytics import questions
    joint = questions._joint_from({'id': 'r', 'jointNumber': '7'}, 'Aquila')
    assert joint.rig == 'Aquila'


def test_the_workflow_records_read_the_domain_s_riser():
    from features.analytics import workflow
    inspection = load('search_inspections.json')['data']['inspections'][0]
    record = workflow.inspection_record(inspection)
    assert (record.riser_id, record.joint, record.serial, record.rig,
            record.account) == ('5751f564-034e-11f0-8e81-0242ac120003',
                                'BVS-016', '10656566-003-56189',
                                'Constellation Brava Star', 'HMH')
    assessment = load('search_assessments.json')['assessments'][0]
    record = workflow.assessment_record(assessment)
    assert (record.joint, record.rig, record.type_name) == \
        ('90', 'Deepwater Aquila', 'Annual')


def test_a_record_with_no_riser_is_about_no_joint():
    from features.analytics import workflow
    record = workflow.inspection_record({'id': 'i'})
    assert (record.riser_id, record.joint, record.rig) == ('', '', '')


def test_the_ndt_roster_reads_the_domain_s_riser():
    from features.ndt import match
    one = match.Riser.from_row(ROW)
    assert (one.id, one.number, one.serial, one.rig) == (
        ROW['id'], '1', '10681554-001-9', 'Deepwater Corcovado - Offshore')
    assert match.Riser.from_row({}) == match.Riser(id='', number='',
                                                  serial='', rig='')


def test_the_ndt_choices_name_the_rig_once_several_are_read():
    from features.ndt import page
    from features.ndt.pagestate import Page
    other = dict(ROW, id='r-2', jointNumber='2',
                 rig={'id': 'r-9', 'name': 'Aquila'})
    said = page._riser_choices(
        Page.of(risers=[ROW, other, {'jointNumber': 'x'}]))
    assert said == {ROW['id']: '1 - 10681554-001-9   '
                               '(Deepwater Corcovado - Offshore)',
                    'r-2': '2 - 10681554-001-9   (Aquila)'}


def test_the_data_book_joints_read_the_domain_s_riser():
    from features.databook import identify
    found = identify.joints_from([ROW, {'jointNumber': 'no id'},
                                  {'id': 'r-3', 'serialnumber': 'lower'}])
    assert [(j.riser_id, j.joint_number, j.serial) for j in found] == [
        (ROW['id'], '1', '10681554-001-9'), ('r-3', '', 'lower')]


def test_the_cos_roster_reads_the_domain_s_riser():
    from features.cos import source
    risers = [Riser.from_merit(ROW),
              Riser.from_merit({'id': 'r-3', 'serialnumber': '2009-1483'})]
    assert source._asked_for(risers, ['20091483']) == {'r-3'}
    assert source._asked_for(risers, ['1']) == {ROW['id']}


def test_the_reconciliation_names_a_joint_the_domain_s_way():
    from features.analytics import reconcile
    assert reconcile.label_of(ROW) == '1'
    assert reconcile.label_of({'riser': {'id': 'abcdefghij',
                                         'serialNumber': 'S-1'}}) == 'S-1'
    assert reconcile.label_of({'riser': {'id': 'abcdefghij'}}) == 'abcdefgh'
