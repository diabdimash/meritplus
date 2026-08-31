"""
Photographs: fetched once, by the id that works, and shrunk here.

Merit records a `generatedThumbnailFilename` beside every photograph, and the
first version of this asked `getInspectionFiles` for that name. Merit answers
500 to those, and a 500 reads as a server fault, so it was retried three times
with backoff -- three failed requests and about three seconds per photograph,
on a page that shows a strip of them. These tests hold both halves of the fix:
nothing is guessed at, and a file is asked for once.
"""

import asyncio
import io
from unittest import mock

import pytest
from PIL import Image

from core.api_client import MeritAPIClient
from features.analytics import prototype


class FakeAuth:
    def __init__(self):
        self.cookies = {}
        self.session = mock.Mock()

    def get_session_headers(self):
        return {}


def photograph(width=900, height=600) -> bytes:
    out = io.BytesIO()
    Image.new('RGB', (width, height), (120, 140, 165)).save(out, 'JPEG')
    return out.getvalue()


@pytest.fixture(autouse=True)
def empty_cache():
    prototype._PHOTOS.clear()
    prototype._PHOTO_IDS.clear()
    prototype._THUMB_BY = None
    yield
    prototype._PHOTOS.clear()
    prototype._PHOTO_IDS.clear()
    prototype._THUMB_BY = None


#: "not given", so a test can say the full photograph is missing without that
#: reading as "use the default one".
UNSAID = object()


def merit(thumb=None, full=UNSAID):
    """An api that answers the two file endpoints separately."""
    api = mock.Mock()
    api.fetch_file_thumb.return_value = thumb
    api.fetch_file.return_value = photograph() if full is UNSAID else full
    return api


# -- the client ------------------------------------------------------------

def test_the_thumbnail_endpoint_is_asked_for_once():
    auth = FakeAuth()
    auth.session.request.return_value = mock.Mock(status_code=500)
    client = MeritAPIClient(auth)

    with mock.patch('core.api_client.time.sleep'):
        assert client.fetch_file_thumb('abc') is None

    assert auth.session.request.call_count == 1
    assert 'getInspectionFileThumb/abc' in (
        auth.session.request.call_args.kwargs['url'])


def test_a_file_merit_will_not_serve_is_asked_for_once():
    auth = FakeAuth()
    auth.session.request.return_value = mock.Mock(status_code=500)
    client = MeritAPIClient(auth)

    with mock.patch('core.api_client.time.sleep') as slept:
        assert client.fetch_file('abc') is None

    assert auth.session.request.call_count == 1, (
        'a 500 from this endpoint is Merit answering, not Merit being busy')
    slept.assert_not_called()


def test_other_calls_still_retry_a_server_error():
    auth = FakeAuth()
    auth.session.request.return_value = mock.Mock(status_code=500)
    client = MeritAPIClient(auth)

    with mock.patch('core.api_client.time.sleep'):
        client._make_request('GET', 'http://example/x')

    assert auth.session.request.call_count > 1


# -- the page --------------------------------------------------------------

def token_for(api, attachment, thumb):
    return asyncio.run(prototype._photo_token(api, attachment, thumb=thumb))


def test_the_strip_asks_merit_for_its_own_thumbnail():
    api = merit(thumb=photograph(176, 117))
    shot = {'id': 'file-1', 'originalFilename': 'P8033162.jpg',
            'generatedThumbnailFilename': 'b9be7172.jpg'}

    token = token_for(api, shot, thumb=True)

    assert token
    api.fetch_file_thumb.assert_called_once_with('file-1')
    api.fetch_file.assert_not_called(), 'fetched five megabytes for a square'


def test_a_thumbnail_name_is_never_asked_for_with_its_extension():
    api = merit(thumb=None)
    shot = {'id': 'file-1', 'originalFilename': 'P8033162.jpg',
            'generatedThumbnailFilename': 'b9be7172.jpg'}

    token_for(api, shot, thumb=True)

    asked = [call.args[0] for call in api.fetch_file_thumb.call_args_list]
    assert asked == ['file-1', 'b9be7172'], asked
    assert not any(name.endswith('.jpg') for name in asked)


def test_which_name_merit_takes_is_learned_once():
    api = merit(thumb=None)
    api.fetch_file_thumb.side_effect = (
        lambda name: photograph(176, 117) if name == 'b9be7172' else None)
    first = {'id': 'file-1', 'generatedThumbnailFilename': 'b9be7172.jpg'}
    second = {'id': 'file-2', 'generatedThumbnailFilename': 'c1c1c1c1.jpg'}
    api.fetch_file_thumb.side_effect = (
        lambda name: photograph(176, 117)
        if name in ('b9be7172', 'c1c1c1c1') else None)

    token_for(api, first, thumb=True)
    api.fetch_file_thumb.reset_mock()
    token_for(api, second, thumb=True)

    asked = [call.args[0] for call in api.fetch_file_thumb.call_args_list]
    assert asked == ['c1c1c1c1'], (
        'the id Merit refused was tried again on the next photograph')


def test_the_strip_and_the_viewer_share_one_fetch():
    api = merit(thumb=None)
    shot = {'id': 'file-1', 'originalFilename': 'P8033162.jpg'}

    small = token_for(api, shot, thumb=True)
    full = token_for(api, shot, thumb=False)

    assert api.fetch_file.call_count == 1, 'opening the viewer refetched it'
    assert small != full
    assert len(prototype._PHOTOS[small][1]) < len(prototype._PHOTOS[full][1])


def test_the_thumbnail_is_small_enough_for_a_strip():
    body = photograph(4000, 3000)
    small = prototype._shrink(body)

    assert small is not None
    with Image.open(io.BytesIO(small)) as shrunk:
        assert max(shrunk.size) <= prototype.THUMB_PX
    assert len(small) < len(body) / 10


def test_a_photograph_pillow_cannot_read_is_still_shown_whole():
    api = merit(thumb=None, full=b'not an image at all')
    shot = {'id': 'file-1', 'originalFilename': 'P8033162.jpg'}

    small = token_for(api, shot, thumb=True)

    assert small is not None, 'an unreadable photograph emptied the strip'
    assert prototype._PHOTOS[small][1] == b'not an image at all'


def test_a_photograph_merit_will_not_send_is_reported_as_missing():
    api = merit(thumb=None, full=None)

    assert token_for(api, {'id': 'file-1'}, thumb=True) is None
