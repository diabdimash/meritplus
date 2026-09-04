"""
What this tool sends, beside what Merit's own screen sends.

The fixture is a real saveInspection request captured from the browser as
somebody added one NDT scan through Merit itself, and the real inspectionFiles
response that named the stored copy. It is the only ground truth available for
a write: every other test here says what this tool meant to do, and this one
says whether Merit would recognise it.

The model was originally written from the code that consumes Merit rather
than from Merit, and that guessing produced mistakes in both directions --
most recently a removal that took a file off the list without asking for it
to be deleted. So the payloads are compared whole rather than field by field.
"""

import copy
import json
import pathlib
from types import SimpleNamespace

import pytest

from core.api_client import MeritAPIClient
from features.ndt import filing

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'

#: The response inspectionFiles gave for the scan in the fixture. Capitalised
#: keys, and a Success of its own inside a request that already succeeded.
UPLOADED = {
    'success': True,
    'data': {
        'Success': True,
        'ErrorMessage': None,
        'GeneratedFilename': 'c2710fae-a881-11f1-abcb-0242ac120003.scn',
        'GeneratedThumbnailFilename': None,
        'OriginalFileName': None,
    },
}


@pytest.fixture
def merits():
    """The request Merit's own screen sent, and the record it started from."""
    sent = json.loads((FIXTURES / 'save_inspection_ndt.json').read_text())
    before = copy.deepcopy(sent)
    was = ndt_of(before['data']['inspection'])
    # Wind it back to what getInspection would have handed us: the file that
    # was being added is not on it yet.
    was['attachments'] = was['attachments'][:-1]
    was['filesToSave'] = []
    return before, sent['data']['inspection']


def ndt_of(record, part='mainTube'):
    return record['components'][part]['subComponents']['zndt']


def the_new_file(sent):
    return ndt_of(sent)['filesToSave'][0]


# -- putting the file up ---------------------------------------------------

def test_the_stored_name_is_read_off_merits_own_answer():
    """
    `GeneratedFilename`, capitalised, inside `data`. The record points at
    that name, so an attachment saved without it points at nothing.
    """
    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.example'
    api.auth = SimpleNamespace(get_session_headers=lambda: {'User-Agent': 't'},
                               cookies={})
    sent = []

    class Answered:
        status_code = 200

        def json(self):
            return UPLOADED

    def _make_request(method, url, **kw):
        body = kw.get('data')
        sent.append({'url': url, 'type': kw['headers'].get('Content-Type'),
                     'read': hasattr(body, 'read')})
        if hasattr(body, 'read'):
            body.read()
        return Answered()

    api._make_request = _make_request
    got = api.upload_inspection_file('NOB-VIK-DDS1-042-MW.scn', b'x' * 40)

    assert got == UPLOADED['data']['GeneratedFilename']
    assert sent[0]['url'].endswith('/inspectionFiles')
    assert sent[0]['type'].startswith('multipart/form-data; boundary=')
    assert sent[0]['read'], 'streamed off disk, never held whole'


# -- and putting it on the record ------------------------------------------

def test_the_filing_payload_is_the_one_merit_sends(merits):
    """
    Whole-node, not field by field. A key Merit sends and this does not is a
    key saveInspection erases from the record, and picking which fields to
    compare is how such a key goes unnoticed.
    """
    before, theirs = merits
    fresh = the_new_file(theirs)
    ours = filing.with_attachments(before, [filing.attachment(
        fresh['originalFilename'], fresh['generatedFilename'],
        fresh['sizeInBytes'])])
    assert ndt_of(ours) == ndt_of(theirs)


def test_the_new_file_is_in_both_lists_and_only_it_is_in_filestosave(merits):
    """
    `attachments` is what the inspection holds; `filesToSave` is what is new.
    Merit's own screen puts the file in both and the three already there in
    neither.
    """
    before, theirs = merits
    fresh = the_new_file(theirs)
    ours = ndt_of(filing.with_attachments(before, [filing.attachment(
        fresh['originalFilename'], fresh['generatedFilename'],
        fresh['sizeInBytes'])]))
    assert len(ours['attachments']) == 4
    assert ours['attachments'][-1] == fresh
    assert ours['filesToSave'] == [fresh]


def test_a_new_attachment_carries_no_id_of_its_own(merits):
    """
    Merit assigns it. The three already on the record have one; the one being
    added does not, and inventing one would be inventing a handle for a file
    Merit has not filed yet.
    """
    before, _theirs = merits
    ours = ndt_of(filing.with_attachments(before, [filing.attachment(
        'a.scn', 'b.scn', 12)]))
    assert 'id' not in ours['attachments'][-1]
    assert all('id' in a for a in ours['attachments'][:3])


def test_nothing_else_on_the_record_is_touched_by_a_filing(merits):
    """
    saveInspection takes the whole record and erases what is missing from it.
    The box end's own scan, the pin end's empty NDT and the buoyancy module
    all have to come back unchanged.
    """
    before, theirs = merits
    ours = filing.with_attachments(before, [filing.attachment(
        'a.scn', 'b.scn', 12)])
    assert ndt_of(ours, 'box') == ndt_of(theirs, 'box')
    assert ndt_of(ours, 'pin') == ndt_of(theirs, 'pin')
    assert (ours['components']['mainTube']['subComponents']['buoyancy']
            == theirs['components']['mainTube']['subComponents']['buoyancy'])
    assert ours['riser'] == theirs['riser']
    assert ours['status'] == theirs['status'], 'the status goes back as read'
    assert ours['action'] == 'update' == theirs['action']


def test_a_filing_asks_for_no_deletion(merits):
    """
    Merit's own screen sends no `attachmentsToDelete` when it is only adding,
    and neither does this.
    """
    before, _theirs = merits
    ours = filing.with_attachments(before, [filing.attachment(
        'a.scn', 'b.scn', 12)])
    assert 'attachmentsToDelete' not in ours


# -- and taking it back off ------------------------------------------------

def test_a_removal_asks_by_the_id_merit_gave_it(merits):
    """
    The other half of what Merit's own screen sends. Only the ones going are
    named, and only from the main tube.
    """
    _before, theirs = merits
    holds = ndt_of(theirs)['attachments']
    out = filing.without_attachments(
        theirs, [holds[0]['generatedFilename'], holds[1]['generatedFilename']])
    assert out['attachmentsToDelete'] == [holds[0]['id'], holds[1]['id']]
    assert [a['originalFilename'] for a in ndt_of(out)['attachments']] == [
        'LIO-DODI-44673-MW.CSV', 'NOB-VIK-DDS1-042-MW.scn']
    assert ndt_of(out, 'box') == ndt_of(theirs, 'box'), 'box end untouched'
