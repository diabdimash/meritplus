"""
Choosing which dropped certificates to file.

The generated run has been tickable for months -- `_document_list` says why:
"Filing was all or nothing, so a run of forty with one that should not go
could not be filed at all." Dropping existing certificates had no boxes, so
the only way to leave one out was to take it out of the folder and drop the
rest again.

Same question, same list, so the same answer: a box per certificate, a
select-all saying how many of how many, and nothing filed that is not
ticked.
"""
from datetime import datetime
from pathlib import Path

import pytest

from features.cos import existing
from features.cos.state import CosState


class Cert:
    """A certificate as the page has it, after reader.read."""

    def __init__(self, name, ok=True, filed=False):
        self.path = Path(f'/tmp/{name}')
        self.name = name
        self.serial = f'S-{name}'
        self.certificate_number = f'1002-TID-003-{name}-26-1'
        self.issue_date = datetime(2026, 7, 7)
        self.expiry_date = datetime(2027, 7, 7)
        self.problems = [] if ok else ['No last inspection date']
        self.filed = filed
        self.outcome = ''

    @property
    def ok(self):
        return not self.problems

    @property
    def ready(self):
        return self.ok and not self.filed


def a_state(*certs):
    return CosState(files=list(certs))


def drop(state, *certs):
    """What _load_certificate does to the picking, without the upload."""
    for cert in certs:
        state.files.append(cert)
        if cert.ready:
            state.files_picked.add(len(state.files) - 1)


# -- which ones can be filed at all --------------------------------------

def test_only_readable_unfiled_certificates_can_be_ticked():
    state = a_state(Cert('a'), Cert('b', ok=False), Cert('c', filed=True))
    assert existing._fileable_certificates(state) == {0}


def test_everything_arrives_ticked():
    """
    Dropping a folder in and filing it is the ordinary case. Taking one out
    is the exception, so the exception is what costs a click.
    """
    state = a_state()
    drop(state, Cert('a'), Cert('b'), Cert('c'))
    assert existing._picked_certificates(state) == {0, 1, 2}


def test_one_that_cannot_be_read_is_not_ticked_for_you():
    state = a_state()
    drop(state, Cert('a'), Cert('b', ok=False))
    assert existing._picked_certificates(state) == {0}


# -- taking them in and out ----------------------------------------------

def test_a_certificate_can_be_left_out(monkeypatch):
    monkeypatch.setattr(existing, '_render_certificates', lambda s: None)
    monkeypatch.setattr(existing, '_after_change', lambda s: None)
    state = a_state()
    drop(state, Cert('a'), Cert('b'))

    existing._pick_certificate(state, 1, False)
    assert existing._picked_certificates(state) == {0}

    existing._pick_certificate(state, 1, True)
    assert existing._picked_certificates(state) == {0, 1}


def test_all_of_them_at_once(monkeypatch):
    monkeypatch.setattr(existing, '_render_certificates', lambda s: None)
    monkeypatch.setattr(existing, '_after_change', lambda s: None)
    state = a_state()
    drop(state, Cert('a'), Cert('b'), Cert('c', ok=False))

    existing._pick_all_certificates(state, False)
    assert existing._picked_certificates(state) == set()

    existing._pick_all_certificates(state, True)
    assert existing._picked_certificates(state) == {0, 1}, \
        'the unreadable one is still not fileable'


def test_a_tick_does_not_survive_the_certificate_being_filed():
    """
    Filing it twice puts a second copy of the same document on the joint,
    and nothing here can undo that.
    """
    state = a_state()
    drop(state, Cert('a'), Cert('b'))
    assert existing._picked_certificates(state) == {0, 1}

    state.files[0].filed = True
    assert existing._picked_certificates(state) == {1}


# -- and what the run actually files --------------------------------------

def test_only_the_ticked_ones_are_filed(monkeypatch):
    """The whole point. An unticked certificate must not reach Merit."""
    monkeypatch.setattr(existing, '_render_certificates', lambda s: None)
    monkeypatch.setattr(existing, '_after_change', lambda s: None)
    monkeypatch.setattr(existing, '_busy', lambda s, what: None)

    state = a_state()
    drop(state, Cert('a'), Cert('b'), Cert('c'))
    state.site = type('V', (), {'value': 'site-1'})()
    state.owner = 'me'
    existing._pick_certificate(state, 1, False)

    asked = {}
    monkeypatch.setattr(existing, '_filing_details',
                        lambda s, count, go, sample=None:
                            asked.update(count=count, sample=sample))
    existing._upload(state, {})

    assert asked['count'] == 2, 'the two that are ticked, not all three'


def test_nothing_ticked_says_so_rather_than_filing_everything(monkeypatch):
    monkeypatch.setattr(existing, '_render_certificates', lambda s: None)
    monkeypatch.setattr(existing, '_after_change', lambda s: None)
    said = []
    monkeypatch.setattr(existing, '_say',
                        lambda s, text, tone='neutral': said.append((tone, text)))
    reached = []
    monkeypatch.setattr(existing, '_filing_details',
                        lambda *a, **k: reached.append(True))

    state = a_state()
    drop(state, Cert('a'))
    state.site = type('V', (), {'value': 'site-1'})()
    existing._pick_all_certificates(state, False)
    existing._upload(state, {})

    assert reached == [], 'no filing dialog with nothing chosen'
    assert said and 'Tick the certificates' in said[0][1]


def test_everything_already_filed_still_says_that_instead(monkeypatch):
    """A different sentence: there is nothing to tick, not nothing ticked."""
    said = []
    monkeypatch.setattr(existing, '_say',
                        lambda s, text, tone='neutral': said.append(text))
    state = a_state(Cert('a', filed=True))
    state.site = type('V', (), {'value': 'site-1'})()
    existing._upload(state, {})
    assert said and 'already been filed' in said[0]


def test_cancelling_the_filing_window_files_nothing_and_leaves_them_fileable(
        monkeypatch):
    """
    They were marked filed at the button press, before the window asking
    what they are filed as had been answered. Cancel there, and they read
    as filed though nothing was sent, and could not be ticked again.
    """
    monkeypatch.setattr(existing, '_busy', lambda s, what: None)
    started = []
    monkeypatch.setattr(existing, '_run_upload',
                        lambda **k: started.append(k['ready']))
    monkeypatch.setattr(existing.asyncio, 'create_task', lambda work: work)
    monkeypatch.setattr(existing.session, 'get_auth', lambda: None)
    held = {}
    monkeypatch.setattr(existing, '_filing_details',
                        lambda s, count, go, sample=None: held.update(go=go))

    state = a_state()
    drop(state, Cert('a'), Cert('b'))
    state.site = type('V', (), {'value': 'site-1'})()
    state.owner = 'me'
    existing._upload(state, {})

    # The window is open and has not been answered: cancelled, in effect.
    assert not any(c.filed for c in state.files)
    assert existing._picked_certificates(state) == {0, 1}

    held['go']({'issuer': 'x'})
    assert all(c.filed for c in state.files), 'marked once it is confirmed'
    assert [c.name for c in started[0]] == ['a', 'b']

    held['go']({'issuer': 'x'})
    assert len(started) == 1, 'a second confirm files nothing twice'
