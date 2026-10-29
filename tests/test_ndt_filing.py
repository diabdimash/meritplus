"""
Putting a joint's scans onto its inspection.

This is the only part of the NDT module that writes, and it writes to the
customer's asset system. So these are less about the happy path than about
the ways a write goes wrong quietly: a field dropped on the round trip, an
attachment that replaces rather than joins, a refusal reported as a success.
"""

import copy
from datetime import datetime

from features.ndt import filing, gather


def joint(names):
    return gather.gather(names).joints[0]


#: The shape Merit actually returns, cut down to what this module touches but
#: keeping a field it has never heard of in each place it could be lost.
INSPECTION = {
    'data': {
        'inspection': {
            'id': 'f4aeacec-b0f3-11ef-b866-0242ac120002',
            'type': 1,
            'status': {'id': 3, 'name': 'CONFIRMED'},
            'preserved': False,
            'dateCreated': 1733119200,
            'riser': {'id': 'cd760dc8', 'serialnumber': '1',
                      'site': {'id': '0a596264', 'name': 'Test Facility'}},
            'components': {
                'box': {
                    'name': 'Box-End',
                    'subComponents': {
                        'mainTube': {'name': 'Main Tube',
                                     'condition': {'id': '2'},
                                     'attachments': []},
                        'zndt': {'name': 'NDT', 'notes': '',
                                 'attachments': [], 'filesToSave': []},
                    },
                },
                'mainTube': {
                    'name': 'Main-Tube',
                    'subComponents': {
                        'buoyancy': {'name': 'Buoyancy Module',
                                     'condition': {'id': '4'},
                                     'notes': 'Observed major delamination'},
                        'zndt': {'name': 'NDT', 'notes': '',
                                 'attachments': [], 'filesToSave': []},
                    },
                },
                'pin': {'name': 'Pin-End', 'subComponents': {
                    'zndt': {'name': 'NDT', 'notes': '',
                             'attachments': [], 'filesToSave': []}}},
            },
        }
    }
}


# -- what the numbers mean -------------------------------------------------

def test_the_numbers_match_the_catalog():
    """
    The codes are written out in filing.py so it reads on its own. Written
    out is written twice, and this is what stops the two drifting.
    """
    from domain import catalog
    assert catalog.inspection_type_name(filing.MAJOR) == 'MAJOR'
    assert catalog.inspection_type_name(filing.ANNUAL) == 'ANNUAL'
    assert catalog.inspection_type_name(filing.ADHOC) == 'ADHOC'
    assert catalog.name_of('InspectionStatuses', filing.DRAFT) == 'DRAFT'
    assert catalog.name_of('InspectionStatuses', filing.PENDING) == 'PENDING'
    assert catalog.name_of('InspectionStatuses', filing.CONFIRMED) == 'CONFIRMED'


def test_the_api_client_agrees_with_the_filing_module():
    from core.api_client import MeritAPIClient as api
    assert (api.MAJOR, api.ANNUAL, api.ADHOC) == \
           (filing.MAJOR, filing.ANNUAL, filing.ADHOC)
    assert (api.DRAFT, api.PENDING, api.CONFIRMED) == \
           (filing.DRAFT, filing.PENDING, filing.CONFIRMED)


# -- which inspections are on offer ----------------------------------------

def test_an_annual_is_never_offered():
    """
    Only ad hoc and major inspections take NDT files. An annual is dropped
    rather than shown greyed out: a choice that cannot be chosen is a choice
    somebody spends time reading.
    """
    rows = [{'id': 'a', 'type': {'id': filing.ANNUAL}},
            {'id': 'b', 'type': {'id': filing.MAJOR}},
            {'id': 'c', 'type': {'id': filing.ADHOC}}]
    assert [c.id for c in filing.candidates(rows)] == ['b', 'c']


def test_the_kind_is_read_however_merit_wrote_it():
    """
    A search row carries a type object; a saved inspection carries a bare
    number. Reading only one of them filters everything out and says nothing.
    """
    assert filing.candidates([{'id': 'a', 'type': {'id': 3}}])[0].kind == 3
    assert filing.candidates([{'id': 'a', 'type': 3}])[0].kind == 3
    assert filing.candidates([{'id': 'a', 'type': None}]) == []
    assert filing.candidates([{'id': '', 'type': 3}]) == []


def test_the_newest_is_first():
    rows = [{'id': 'old', 'type': 3, 'dateCreated': 1700000000},
            {'id': 'new', 'type': 3, 'dateCreated': 1733119200},
            {'id': 'undated', 'type': 3}]
    assert [c.id for c in filing.candidates(rows)] == ['new', 'old', 'undated']


def test_only_this_riser_when_one_is_named():
    rows = [{'id': 'a', 'type': 3, 'riser': {'id': 'r1'}},
            {'id': 'b', 'type': 3, 'riser': {'id': 'r2'}}]
    assert [c.id for c in filing.candidates(rows, riser_id='r2')] == ['b']
    assert len(filing.candidates(rows)) == 2


def test_a_candidate_says_what_it_already_holds():
    """
    An inspection that already has scans on it is usually the wrong one to
    add more to, and occasionally exactly the right one. So it is said, not
    acted on.
    """
    row = copy.deepcopy(INSPECTION['data']['inspection'])
    row['components']['box']['subComponents']['zndt']['attachments'] = [
        {'generatedFilename': 'x.CSV'}]
    row['components']['mainTube']['subComponents']['zndt']['attachments'] = [
        {'generatedFilename': 'y.CSV'}, {'generatedFilename': 'z.CSV'}]
    assert filing.candidates([row])[0].already == 3


def test_a_candidate_names_its_kind_in_words():
    got = filing.candidates([{'id': 'a', 'type': 1}, {'id': 'b', 'type': 3}])
    assert [c.kind_name for c in got] == ['Major', 'Ad hoc']


# -- which files go up -----------------------------------------------------

def test_every_file_the_joint_holds_goes_up():
    """
    Spares included. A second scan of the same tube is evidence, and leaving
    it behind because the first one exists is the tool deciding which of two
    readings a person gets to see.
    """
    ready = filing.to_file(joint([
        'AMS-001-MW.scn', 'AMS-001-MW.csv', 'AMS-001-MW-SCN2.scn',
        'AMS-001-BOX-GW.scn']), 'insp-1')
    names = [name for _path, name in ready.files]
    assert ready.count == 4
    assert 'AMS-001-MW-SCN2.scn' in names
    assert 'AMS-001-BOX-GW.scn' in names


def test_the_files_go_up_in_the_order_somebody_reads_them():
    """
    The tubes in their own order and then the welds, rather than whatever
    order the folder happened to be in, so two joints filed a minute apart
    read the same way in Merit.
    """
    ready = filing.to_file(joint([
        'AMS-001-BOX-GW.scn', 'AMS-001-KL.scn', 'AMS-001-MW.scn']), 'i')
    assert [n for _p, n in ready.files] == [
        'AMS-001-MW.scn', 'AMS-001-KL.scn', 'AMS-001-BOX-GW.scn']


def test_the_stored_name_is_the_leaf_not_the_path():
    """Merit shows this to a person; a folder path is not what they filed."""
    ready = filing.to_file(joint(['DAY1/AMS-001/AMS-001-MW.scn']), 'i')
    assert ready.files[0] == ('DAY1/AMS-001/AMS-001-MW.scn', 'AMS-001-MW.scn')


def test_the_same_file_is_not_sent_twice():
    ready = filing.to_file(joint(['AMS-001-MW.scn', 'AMS-001-MW.csv']), 'i')
    assert len(set(p for p, _n in ready.files)) == ready.count


# -- what is sent back -----------------------------------------------------

def test_the_files_land_on_the_main_tube():
    """
    All of them, tubes and welds alike. The welds could be split by where
    they were taken and the tubes could not be split at all, so one place for
    the lot is the rule that cannot put a file where it does not belong.
    """
    out = filing.with_attachments(INSPECTION, [
        filing.attachment('AMS-001-MW.scn', 'aaa.scn', 100)])
    ndt = out['components']['mainTube']['subComponents']['zndt']
    assert [a['originalFilename'] for a in ndt['attachments']] \
        == ['AMS-001-MW.scn']
    for other in ('box', 'pin'):
        assert out['components'][other]['subComponents']['zndt'][
            'attachments'] == []


def test_nothing_else_in_the_inspection_is_touched():
    """
    saveInspection takes a record, not a patch: anything left out of what is
    sent is left out of the inspection. A field this module has never heard
    of has to survive a round trip through it.
    """
    out = filing.with_attachments(INSPECTION, [
        filing.attachment('a.scn', 'aaa.scn', 1)])
    assert out['id'] == 'f4aeacec-b0f3-11ef-b866-0242ac120002'
    assert out['preserved'] is False
    assert out['riser']['site']['name'] == 'Test Facility'
    assert out['components']['mainTube']['subComponents']['buoyancy'] == {
        'name': 'Buoyancy Module', 'condition': {'id': '4'},
        'notes': 'Observed major delamination'}
    assert out['components']['box']['subComponents']['mainTube'][
        'condition'] == {'id': '2'}


def test_the_original_is_not_changed_underneath_the_caller():
    before = copy.deepcopy(INSPECTION)
    filing.with_attachments(INSPECTION, [filing.attachment('a', 'b', 1)])
    assert INSPECTION == before


def test_an_attachment_already_there_is_kept():
    """
    An inspection that already holds a photograph must not lose it because a
    scan arrived.
    """
    held = copy.deepcopy(INSPECTION)
    held['data']['inspection']['components']['mainTube']['subComponents'][
        'zndt']['attachments'] = [{'originalFilename': 'photo.jpg',
                                   'generatedFilename': 'old.jpg'}]
    out = filing.with_attachments(held, [
        filing.attachment('AMS-001-MW.scn', 'new.scn', 5)])
    ndt = out['components']['mainTube']['subComponents']['zndt']
    assert [a['generatedFilename'] for a in ndt['attachments']] \
        == ['old.jpg', 'new.scn']
    # Only the new one is offered as new: sending the old one again is how an
    # inspection ends up listing the same photograph twice.
    assert [a['generatedFilename'] for a in ndt['filesToSave']] == ['new.scn']


def test_the_same_stored_name_is_never_attached_twice():
    """
    Merit keys an attachment by the name it stored it under. The same name
    twice is how an inspection ends up listing one scan four times after four
    retries.
    """
    once = filing.with_attachments(INSPECTION, [
        filing.attachment('a.scn', 'aaa.scn', 1)])
    twice = filing.with_attachments({'inspection': once}, [
        filing.attachment('a.scn', 'aaa.scn', 1)])
    ndt = twice['components']['mainTube']['subComponents']['zndt']
    assert len(ndt['attachments']) == 1
    assert ndt['filesToSave'] == []


def test_the_save_says_it_is_an_update():
    out = filing.with_attachments(INSPECTION, [])
    assert out['action'] == 'update'


def test_an_inspection_with_no_ndt_section_grows_one():
    """
    Not every inspection comes back with a zndt on every component, and a
    file has to be able to go on one that does not.
    """
    bare = {'inspection': {'id': 'x', 'components': {}}}
    out = filing.with_attachments(bare, [
        filing.attachment('a.scn', 'aaa.scn', 9)])
    ndt = out['components']['mainTube']['subComponents']['zndt']
    assert ndt['name'] == 'NDT'
    assert len(ndt['attachments']) == 1
    assert len(ndt['filesToSave']) == 1


def test_the_envelope_merit_used_does_not_matter():
    plain = INSPECTION['data']['inspection']
    for shape in (INSPECTION, {'inspection': plain}, plain):
        assert filing.with_attachments(shape, [])['id'] == plain['id']


def test_an_attachment_is_the_shape_merits_own_screen_sends():
    assert filing.attachment('AMS-001-BR.CSV', '314bd53e.CSV', 1460714) == {
        'originalFilename': 'AMS-001-BR.CSV',
        'generatedFilename': '314bd53e.CSV',
        'generatedThumbnailFilename': None,
        'sizeInBytes': 1460714,
    }


# -- how a run reports itself ----------------------------------------------

def test_a_run_is_only_done_when_every_step_was():
    out = filing.Outcome(joint_id='AMS-001', inspection_id='i')
    assert not out.ok, 'nothing done is not the same as done'
    out.steps.append(filing.Step('uploaded 4 files', True))
    assert out.ok
    out.steps.append(filing.Step('confirmed', False, 'Merit said no'))
    assert not out.ok
    assert out.failed_at.said == 'Merit said no'


# -- less what is already there ---------------------------------------------

def test_a_file_the_inspection_already_holds_is_left_out():
    """
    Merit files a second upload under a second stored name, so sending a
    joint twice used to put every file on the inspection twice.
    """
    ready = filing.to_file(joint(['AMS-001-MW.scn', 'AMS-001-MW.csv']), 'i',
                           held=['AMS-001-MW.scn'])
    assert [n for _p, n in ready.files] == ['AMS-001-MW.csv']
    assert ready.skipped == ['AMS-001-MW.scn']


def test_held_names_are_matched_without_regard_to_case():
    """Merit keeps the name as uploaded; a crew types .CSV and .csv alike."""
    ready = filing.to_file(joint(['AMS-001-MW.scn', 'AMS-001-MW.CSV']), 'i',
                           held=['ams-001-mw.csv'])
    assert [n for _p, n in ready.files] == ['AMS-001-MW.scn']


def test_a_held_name_the_joint_does_not_have_changes_nothing():
    ready = filing.to_file(joint(['AMS-001-MW.scn']), 'i',
                           held=['SOMEBODY-ELSE.scn'])
    assert ready.count == 1 and ready.skipped == []


def test_a_joint_wholly_on_the_inspection_has_nothing_to_send():
    names = ['AMS-001-MW.scn', 'AMS-001-MW.csv']
    ready = filing.to_file(joint(names), 'i', held=names)
    assert ready.files == [] and ready.count == 0
    assert ready.skipped == names


def test_the_forgotten_weld_report_goes_up_on_its_own():
    """
    The case this is for: every scan is on the inspection and the campaign
    report was not chosen at the time. File the joint again and only the
    report goes.
    """
    names = ['AMS-001-MW.scn', 'AMS-001-MW.csv', 'AMS-001-BOX-GW.scn']
    ready = filing.to_file(joint(names), 'i',
                           extras=['Girth Weld Report.xls'], held=names)
    assert [n for _p, n in ready.files] == ['Girth Weld Report.xls']
    assert len(ready.skipped) == 3
