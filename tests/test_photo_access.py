"""
Who a held photograph is served to, and how much of them is held.

/riser-photo/{token} answered anybody who had the token, signed in or not,
and the cache behind it was shared by the process: a photograph one person's
Merit session fetched was handed to the next person who asked for the same
file id, without Merit being asked whether they could see it. And it was
capped at four hundred photographs, which at six megabytes each is two and a
half gigabytes.
"""

import asyncio
import io
from types import SimpleNamespace
from unittest import mock

import pytest

from config.settings import settings
from ui import photos


class Person:
    """Just enough of an AuthManager: who it is and whether it is signed in."""

    def __init__(self, signed_in=True):
        self.signed_in = signed_in

    def is_authenticated(self):
        return self.signed_in


def api_for(person, body=b'photograph bytes'):
    api = mock.Mock()
    api.auth = person
    api.fetch_file_thumb.return_value = None
    api.fetch_file.return_value = body
    return api


@pytest.fixture(autouse=True)
def empty_cache():
    photos._PHOTOS.clear()
    photos._PHOTO_IDS.clear()
    yield
    photos._PHOTOS.clear()
    photos._PHOTO_IDS.clear()


def token(api, file_id='file-1', thumb=False):
    return asyncio.run(photos.photo_token(api, {'id': file_id}, thumb=thumb))


def served_to(monkeypatch, person, tok):
    monkeypatch.setattr(photos.session, 'current',
                        lambda: SimpleNamespace(auth=person))
    return photos._serve_photo(tok)


# -- the route ------------------------------------------------------------

def test_a_browser_that_is_not_signed_in_is_refused(monkeypatch):
    alice = Person()
    tok = token(api_for(alice))
    assert served_to(monkeypatch, Person(signed_in=False), tok).status_code == 401


def test_a_browser_with_no_session_at_all_is_refused(monkeypatch):
    tok = token(api_for(Person()))

    def none():
        raise RuntimeError('no request context')
    monkeypatch.setattr(photos.session, 'current', none)
    assert photos._serve_photo(tok).status_code == 401


def test_a_photograph_is_served_only_to_the_session_that_fetched_it(monkeypatch):
    alice, bob = Person(), Person()
    tok = token(api_for(alice))

    assert served_to(monkeypatch, bob, tok).status_code == 404
    answered = served_to(monkeypatch, alice, tok)
    assert answered.status_code == 200
    assert answered.body == b'photograph bytes'


def test_the_route_is_registered_as_a_coroutine(monkeypatch):
    """On the loop, where the request's session is to hand."""
    import inspect
    routes = {}

    def get(path):
        def keep(fn):
            routes[path] = fn
            return fn
        return keep

    monkeypatch.setattr(photos.photo_route, 'done', False, raising=False)
    monkeypatch.setattr(photos.nicegui_app, 'get', get)
    monkeypatch.setattr(photos, '_serve_photo', lambda tok: ('served', tok))
    photos.photo_route()
    serve = routes['/riser-photo/{token}']
    assert inspect.iscoroutinefunction(serve)
    assert asyncio.run(serve('t-1')) == ('served', 't-1')
    photos.photo_route()
    assert len(routes) == 1, 'and only once'


# -- the cache ------------------------------------------------------------

def test_another_session_asks_merit_for_itself():
    alice_api, bob_api = api_for(Person()), api_for(Person())
    first = token(alice_api)
    second = token(bob_api)

    assert first != second
    bob_api.fetch_file.assert_called_once_with('file-1')
    assert photos.held_token({'id': 'file-1'}, thumb=False, api=bob_api) == second
    assert photos.held_token({'id': 'file-1'}, thumb=False, api=alice_api) == first


def test_the_same_session_is_served_from_the_cache():
    api = api_for(Person())
    assert token(api) == token(api)
    api.fetch_file.assert_called_once()


def test_without_an_api_nothing_held_is_handed_out():
    token(api_for(Person()))
    assert photos.held_token({'id': 'file-1'}, thumb=False) is None


def test_the_cache_is_capped_by_size(monkeypatch):
    monkeypatch.setattr(settings, 'PHOTO_CACHE_MB', 1)
    person = Person()
    api = api_for(person, body=b'x' * 300_000)
    tokens = [token(api, f'file-{n}') for n in range(6)]

    held = sum(len(entry[1]) for entry in photos._PHOTOS.values())
    assert held <= 1024 * 1024
    assert tokens[-1] in photos._PHOTOS, 'the one just fetched went'
    assert tokens[0] not in photos._PHOTOS
    # And its index entry with it, so the next ask fetches rather than
    # answering with a token that serves nothing.
    assert photos.held_token({'id': 'file-0'}, thumb=False, api=api) is None


def test_the_one_looked_at_last_is_the_last_to_go(monkeypatch):
    monkeypatch.setattr(settings, 'PHOTO_CACHE_MB', 1)
    api = api_for(Person(), body=b'x' * 300_000)
    first = token(api, 'file-0')
    token(api, 'file-1')
    token(api, 'file-2')
    assert token(api, 'file-0') == first          # looked at again
    token(api, 'file-3')

    assert first in photos._PHOTOS
    assert photos.held_token({'id': 'file-1'}, thumb=False, api=api) is None


def test_a_photograph_bigger_than_the_cap_is_still_shown(monkeypatch):
    monkeypatch.setattr(settings, 'PHOTO_CACHE_MB', 1)
    api = api_for(Person(), body=b'x' * (2 * 1024 * 1024))
    assert token(api) in photos._PHOTOS


def test_the_default_cap_is_a_setting_of_about_150_megabytes():
    from config.settings import Settings
    assert Settings.PHOTO_CACHE_MB == 150
