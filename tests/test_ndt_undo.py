"""
Taking NDT files back off an inspection.

The undo for a campaign filed onto the wrong joints. Two scopes, and the
tests hold them apart, because they are different in kind: removing what this
tool put there is reversible work, and emptying the section can take away a
scan somebody uploaded years ago.

What every test here is really watching is the blast radius. `saveInspection`
takes a whole record and erases what is missing from it, so a removal that is
careless about the rest of the record does far more damage than the file it
was asked to take off.
"""

import copy
import pathlib

import pytest

from datetime import datetime, timedelta
from types import SimpleNamespace

from features.ndt import filing, gather, match, sending, tofile


HELD = {
    'data': {
        'inspection': {
            'id': '5001',
            'inspectionTypeId': '3',
            'notes': 'Diver reported scoring at the box end',
            'components': {
                'mainTube': {
                    'name': 'Main Tube',
                    'condition': {'id': '2'},
                    'notes': 'Light pitting',
                    'subComponents': {
                        'zndt': {
                            'name': 'NDT',
                            'condition': {'id': '3'},
                            'notes': 'Wall loss at 4 o clock',
                            'attachments': [
                                {'originalFilename': 'LAST-YEAR.scn',
                                 'generatedFilename': 'old-1.scn',
                                 'fileSize': 900},
                                {'originalFilename': 'AMS-001-MW.scn',
                                 'generatedFilename': 'mine-1.scn',
                                 'fileSize': 1200},
                                {'originalFilename': 'AMS-001-MW.CSV',
                                 'generatedFilename': 'mine-2.csv',
                                 'fileSize': 300},
                            ],
                        },
                        'buoyancy': {'name': 'Buoyancy', 'notes': 'Intact'},
                    },
                },
                'box': {
                    'name': 'Box End',
                    'subComponents': {
                        'zndt': {
                            'name': 'NDT',
                            'attachments': [
                                {'originalFilename': 'BOX-END.scn',
                                 'generatedFilename': 'box-1.scn'},
                            ],
                        },
                    },
                },
            },
        },
    },
}

MINE = ['mine-1.scn', 'mine-2.csv']


@pytest.fixture
def held():
    return copy.deepcopy(HELD)


def ndt_of(record, part='mainTube'):
    return record['components'][part]['subComponents']['zndt']


# --------------------------------------------------------- what would go

def test_names_what_this_tool_filed(held):
    """The screen has to say which files, not how many."""
    going = filing.would_go(held, MINE)
    assert [a['originalFilename'] for a in going] == ['AMS-001-MW.scn',
                                                      'AMS-001-MW.CSV']


def test_names_everything_when_asked_for_everything(held):
    going = filing.would_go(held, None)
    assert [a['originalFilename'] for a in going] == ['LAST-YEAR.scn',
                                                      'AMS-001-MW.scn',
                                                      'AMS-001-MW.CSV']


def test_names_nothing_when_the_files_are_not_there(held):
    assert filing.would_go(held, ['never-uploaded.scn']) == []


def test_asking_does_not_change_the_record(held):
    before = copy.deepcopy(held)
    filing.would_go(held, MINE)
    filing.would_go(held, None)
    assert held == before


# ------------------------------------------------------ the removal itself

def test_takes_off_only_what_was_named(held):
    out = filing.without_attachments(held, MINE)
    left = ndt_of(out)['attachments']
    assert [a['originalFilename'] for a in left] == ['LAST-YEAR.scn']


def test_empties_the_section_when_nothing_is_named(held):
    out = filing.without_attachments(held, None)
    assert ndt_of(out)['attachments'] == []


def test_leaves_the_other_ends_alone(held):
    """
    A scan under the box end was put there by somebody working differently.
    This tool only ever writes to the main tube, so that is the only place it
    is entitled to take anything away from.
    """
    for scope in (MINE, None):
        out = filing.without_attachments(held, scope)
        assert [a['originalFilename'] for a in ndt_of(out, 'box')['attachments']
                ] == ['BOX-END.scn']


def test_keeps_the_rest_of_the_record(held):
    """
    saveInspection erases what is missing, so everything the inspection said
    has to go back with it.
    """
    out = filing.without_attachments(held, MINE)
    assert out['notes'] == 'Diver reported scoring at the box end'
    assert out['components']['mainTube']['condition'] == {'id': '2'}
    assert out['components']['mainTube']['notes'] == 'Light pitting'
    assert (out['components']['mainTube']['subComponents']['buoyancy']
            == {'name': 'Buoyancy', 'notes': 'Intact'})


def test_keeps_what_the_ndt_section_itself_said(held):
    """The condition and the reading are not attachments and do not go."""
    out = filing.without_attachments(held, None)
    assert ndt_of(out)['condition'] == {'id': '3'}
    assert ndt_of(out)['notes'] == 'Wall loss at 4 o clock'


def test_asks_nothing_to_be_uploaded(held):
    """`filesToSave` is what Merit takes as new. A removal adds nothing."""
    assert ndt_of(filing.without_attachments(held, MINE))['filesToSave'] == []


def test_says_it_is_an_update(held):
    assert filing.without_attachments(held, MINE)['action'] == 'update'


def test_does_not_touch_what_merit_gave_us(held):
    """
    The copy is deep. A removal that edited the held record in place would
    quietly change what every other screen thinks is on the inspection.
    """
    before = copy.deepcopy(held)
    filing.without_attachments(held, None)
    assert held == before


def test_survives_an_inspection_with_no_ndt_section():
    bare = {'data': {'inspection': {'id': '9', 'components': {'mainTube': {}}}}}
    out = filing.without_attachments(bare, None)
    assert out['action'] == 'update'


# ------------------------------------------------------------- the sending

class Merit:
    """Enough of Merit to watch what a removal sends it."""

    def __init__(self, save=(True, ''), status=filing.DRAFT, submit=(True, '')):
        self.save, self.status, self.submit = save, status, submit
        self.saved, self.moved = [], []

    def save_inspection(self, payload):
        self.saved.append(payload)
        return self.save

    def get_inspection_detail(self, ident):
        return {'data': {'inspection': {'status': {'id': str(self.status)}}}}

    def change_inspection_status(self, ident, to):
        self.moved.append((ident, to))
        return self.submit


def test_saves_then_submits_for_somebody_else_to_confirm(held):
    """
    A removal is a change to the record like any other and gets the same
    second pair of eyes.
    """
    api = Merit()
    out = sending.take_off(api, held, '5001', MINE)
    assert out.ok
    assert len(api.saved) == 1
    assert api.moved == [('5001', filing.PENDING)]


def test_sends_the_record_with_the_files_gone(held):
    api = Merit()
    sending.take_off(api, held, '5001', MINE)
    sent = ndt_of(api.saved[0])
    assert [a['generatedFilename'] for a in sent['attachments']] == ['old-1.scn']


def test_says_how_many_went(held):
    out = sending.take_off(api := Merit(), held, '5001', MINE)
    assert api.saved
    assert 'took off 2 files' in [s.what for s in out.steps][0]


def test_does_not_submit_an_inspection_merit_refused_to_save(held):
    api = Merit(save=(False, 'Inspection is locked'))
    out = sending.take_off(api, held, '5001', MINE)
    assert not out.ok
    assert out.failed_at.said == 'Inspection is locked'
    assert api.moved == []


def test_leaves_an_already_confirmed_inspection_where_it_is(held):
    """Submitting a confirmed inspection is an invalid transition."""
    api = Merit(status=filing.CONFIRMED)
    out = sending.take_off(api, held, '5001', MINE)
    assert out.ok
    assert api.moved == []


def test_refuses_when_there_is_nothing_to_take_off(held):
    """
    Better a refusal than a save that rewrites the whole record to no
    purpose.
    """
    api = Merit()
    out = sending.take_off(api, held, '5001', ['not-here.scn'])
    assert not out.ok
    assert api.saved == []
    assert 'nothing' in out.failed_at.said


# ------------------------------------------- which joints have anything to
#                                              take off, and whose files

WHOLE = [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]


def placed(names, number='026'):
    joint = gather.gather(names).joints[0]
    return SimpleNamespace(
        joint=joint, placed=True,
        riser=match.Riser(id='r-1', number=number, serial='s', rig='Rig'))


def summary(ident='i-1'):
    return {'id': ident, 'type': {'id': filing.ADHOC}, 'riser': {'id': 'r-1'},
            'dateCreated': (datetime.now() - timedelta(days=1)).timestamp(),
            'status': {'name': 'CONFIRMED'}}


def a_state(**more):
    state = {'shown': [placed(WHOLE)], 'inspections': [summary()],
             'detail': {'i-1': copy.deepcopy(HELD)}}
    state.update(more)
    return state


def test_offers_only_what_this_session_filed():
    """
    The undo somebody asked for: the campaign that went to the wrong joints,
    not the scan that was already on the inspection.
    """
    done = filing.Outcome('AMS-001', 'i-1', stored=list(MINE))
    done.steps.append(filing.Step('filed', True))
    jobs = tofile.to_remove(a_state(filed={'AMS-001': done}), mine_only=True)
    assert [j['names'] for j in jobs] == [['AMS-001-MW.scn', 'AMS-001-MW.CSV']]
    assert jobs[0]['stored'] == MINE


def test_offers_the_whole_section_when_asked():
    """
    What was literally asked for, and a larger thing: it can take away a scan
    somebody uploaded years ago. Offered second, and named file by file.
    """
    jobs = tofile.to_remove(a_state(), mine_only=False)
    assert jobs[0]['names'] == ['LAST-YEAR.scn', 'AMS-001-MW.scn',
                                'AMS-001-MW.CSV']
    assert jobs[0]['stored'] is None


def test_the_narrow_scope_offers_nothing_when_this_session_filed_nothing():
    """Opening the dialog after a fresh start is not an invitation to clear."""
    assert tofile.to_remove(a_state(), mine_only=True) == []


def test_a_run_that_failed_is_not_treated_as_filed():
    """Its files did not land, so there is nothing of ours to take back."""
    bad = filing.Outcome('AMS-001', 'i-1', stored=list(MINE))
    bad.steps.append(filing.Step('filed', False, 'Merit refused'))
    assert tofile.to_remove(a_state(filed={'AMS-001': bad}),
                            mine_only=True) == []


def test_says_nothing_about_an_inspection_that_was_never_read():
    """
    Without the record there is no telling what is on it, and a removal is
    not something to guess at.
    """
    state = a_state()
    state['detail'] = {}
    assert tofile.to_remove(state, mine_only=False) == []


def test_says_nothing_about_an_empty_ndt_section():
    state = a_state()
    (state['detail']['i-1']['data']['inspection']['components']['mainTube']
     ['subComponents']['zndt']['attachments']) = []
    assert tofile.to_remove(state, mine_only=False) == []


# ------------------------------------------------------------ what it says

def test_the_two_empty_scopes_do_not_say_the_same_thing():
    """
    An empty narrow scope means this session has filed nothing here. An empty
    wide one means the inspections are bare. The same words for both would
    leave somebody thinking the wide scope had already been looked at.
    """
    from features.ndt import page
    narrow = page._remove_words([], 0, wide=False)
    whole = page._remove_words([], 0, wide=True)
    assert narrow != whole
    assert 'this session put there' in narrow
    assert 'anything in its NDT section' in whole


def test_says_how_many_and_warns_it_is_one_way():
    from features.ndt import page
    said = page._remove_words([{'names': ['a', 'b']}, {'names': ['c']}], 3,
                              wide=False)
    assert '3 files' in said and '2 inspections' in said
    assert 'cannot be undone' in said


def test_names_every_file_under_its_joint():
    """A count is not enough: these are somebody's files, by name."""
    from features.ndt import page
    out = page._remove_list([{'joint': 'AMS-001', 'inspection': 'i-1',
                              'stored': None,
                              'names': ['A.scn', 'B <2>.csv']}])
    assert 'AMS-001' in out
    assert '<li>A.scn</li>' in out
    assert '&lt;2&gt;' in out          # and escaped on the way in


def test_every_button_the_dialog_draws_is_listened_for():
    """
    A button wired at one end only is a button that does nothing, and this is
    not the screen to find that out on.
    """
    import re
    from features.ndt import page, report
    drawn = set(re.findall(r'data-ndt-(takeoff|widen|narrow|doremove)',
                           pathlib.Path(page.__file__).read_text('utf-8')))
    assert drawn == {'takeoff', 'widen', 'narrow', 'doremove'}
    for name in drawn:
        assert f"ndt_{name}'" in pathlib.Path(
            page.__file__).read_text('utf-8')
        assert f"'{name}'" in report.WIRING
