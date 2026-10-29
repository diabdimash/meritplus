"""
The codes dictionary is edited by anyone signed in and drawn on everyone's page.

So what a code may be is decided by what it goes into -- a segment of a
certificate number, letters and digits only, because naming.parse splits the
number on its dashes -- and the one place a code is drawn as markup escapes it
anyway. And an uploaded certificate is read from the copy its uploader dropped,
never from a path built out of the name they gave it.
"""

import asyncio
import io
import json
from types import SimpleNamespace

import pytest

from config.settings import settings
from features.cos import codes, existing, naming, reader, setup_fields
from features.cos.state import CosState


@pytest.fixture
def codes_file(tmp_path, monkeypatch):
    target = tmp_path / 'cos_codes.json'
    monkeypatch.setattr(codes, 'CODES_FILE', target)
    monkeypatch.setattr(codes, 'LEGACY_CODES_FILE', tmp_path / 'legacy.json')
    codes.reload()
    yield target
    codes.reload()


# -- what a code may be ---------------------------------------------------

@pytest.mark.parametrize('code', ['1001', '1003', 'DAQ', 'CVD', 'NVO', 'ams2'])
def test_the_codes_in_use_are_codes(code):
    assert codes.check_code(f'  {code} ') == code


@pytest.mark.parametrize('code', [
    '<img src=x onerror=alert(1)>', 'A"B', "A'B", 'D-AQ', 'D AQ', 'A&B',
    'X' * 17, ''])
def test_anything_else_is_refused(code):
    with pytest.raises(codes.InvalidCode):
        codes.check_code(code)


def test_a_valid_code_builds_a_number_that_reads_back():
    """The rule is the parser's: anything it accepts survives the round trip."""
    number = naming.build(codes.check_code('1003'), codes.check_code('AMS'),
                          'AMS-087', '20091485-10613', year=2026)
    assert naming.parse(number).rig == 'AMS'


def test_saving_a_code_that_is_markup_writes_nothing(codes_file):
    codes.save({'Transocean': '1001'}, {'Deepwater Aquila': 'DAQ'})
    before = codes_file.read_text(encoding='utf-8')

    with pytest.raises(codes.InvalidCode) as refused:
        codes.save({'Transocean': '1001'},
                   {'Deepwater Aquila': '<script>alert(1)</script>'})

    assert 'Deepwater Aquila' in str(refused.value)
    assert codes_file.read_text(encoding='utf-8') == before
    assert codes.rig_code('Deepwater Aquila') == 'DAQ'


def test_a_bad_code_already_in_the_file_is_left_out_when_read(codes_file):
    """Written by hand, or before codes were checked: not drawn, not printed."""
    codes_file.write_text(json.dumps({
        'customers': {'Transocean': '1001'},
        'rigs': {'Deepwater Aquila': 'DAQ',
                 'Planted': {'code': '"><img src=x onerror=alert(1)>',
                             'name': 'Planted'}}}), encoding='utf-8')
    codes.reload()

    assert codes.rig_code('Deepwater Aquila') == 'DAQ'
    with pytest.raises(codes.UnknownCode):
        codes.rig_code('Planted')


# -- where a code is drawn as markup --------------------------------------

def test_the_number_preview_escapes_what_it_draws():
    drawn = setup_fields._number_preview_html('<b>1001</b>', '"><img onerror=x>', 2026, 1)
    assert '<b>' not in drawn and '<img' not in drawn
    assert '&lt;b&gt;1001&lt;/b&gt;' in drawn
    assert '&quot;&gt;&lt;img onerror=x&gt;' in drawn
    assert drawn.count('<span') == 5


# -- uploaded certificates ------------------------------------------------

def _certificate_docx(path, number):
    from docx import Document
    document = Document()
    document.add_paragraph(f'Certificate Number: {number}')
    document.save(str(path))
    return path


def test_a_held_copy_is_read_under_the_name_it_was_given(tmp_path):
    """The number is read from the given name, as a string; the file is the copy."""
    given = 'COS Letter_1003-AMS-AMS087-2009148510613-26-2.docx'
    held = _certificate_docx(tmp_path / 'COS Letter_1003-AMS-AMS087-'
                             '2009148510613-26-2_1.docx',
                             '1003-AMS-AMS087-2009148510613-26-2')

    found = reader.read(held, name=given)

    assert found.certificate_number == '1003-AMS-AMS087-2009148510613-26-2'
    assert found.path == held
    assert found.name == given
    assert not any('not a certificate number' in p for p in found.problems)


def test_an_upload_never_opens_another_users_file_of_the_same_name(
        tmp_path, monkeypatch):
    """
    Two people drop the same filename. The second one's certificate is read
    from the second one's bytes, wherever the first one's copy is.
    """
    monkeypatch.setattr(settings, 'TEMP_DIR', tmp_path / 'temp')
    monkeypatch.setattr(existing, '_render_certificates', lambda state: None)
    monkeypatch.setattr(existing, '_after_change', lambda state: None)

    name = 'COS Letter_1003-AMS-AMS087-2009148510613-26-2.docx'
    opened = []
    real_read = reader.read

    def watching(path, name=None):
        opened.append(path)
        return real_read(path, name=name)
    monkeypatch.setattr(reader, 'read', watching)

    def drop(sid, number):
        monkeypatch.setattr(existing.session, 'current',
                            lambda: SimpleNamespace(id=sid))
        content = io.BytesIO()
        _certificate_docx(tmp_path / 'scratch.docx', number)
        content.write((tmp_path / 'scratch.docx').read_bytes())
        content.seek(0)
        state = CosState(files_note=SimpleNamespace(text=''))
        asyncio.run(existing._load_certificate(
            state, SimpleNamespace(name=name, content=content)))
        return state.files[0]

    first = drop('a' * 32, '1003-AMS-AMS087-2009148510613-26-2')
    second = drop('b' * 32, '9999-ZZZ-ZZZ001-1-26-1')

    assert first.path.parent != second.path.parent
    assert opened == [first.path, second.path]
    assert second.name == name
    # Read from its own bytes: the document disagrees with its name.
    assert any('9999-ZZZ-ZZZ001-1-26-1' in p for p in second.problems)
