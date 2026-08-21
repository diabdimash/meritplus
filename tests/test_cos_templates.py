"""
Adding and removing the Word templates a certificate is generated from.

They come from two places and the difference is not cosmetic. A template
committed to the repository ships inside the image and comes back with every
deploy. One added through the app is written to DATA_DIR, which a deployment
points at a mounted volume -- put it beside the committed ones and it would be
gone the next redeploy, which is the trap the codes dictionary was in.

So removing an added template deletes it, and removing a built in one hides it,
because deleting the file would achieve nothing.
"""

import json

import pytest
from docx import Document

from config.settings import settings
from features.cos import templates


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """A stand-in for both directories, so no test touches the real ones."""
    shipped = tmp_path / 'app' / 'cos_templates'
    data = tmp_path / 'data'
    shipped.mkdir(parents=True)
    (data / 'cos_templates').mkdir(parents=True)
    monkeypatch.setattr(settings, 'BASE_DIR', tmp_path / 'app')
    monkeypatch.setattr(settings, 'DATA_DIR', data)
    return shipped, data


def make(path, fields=None, text=''):
    """A Word document carrying the given placeholders."""
    document = Document()
    if fields is None:
        fields = sorted(templates.REQUIRED_PLACEHOLDERS)
    document.add_paragraph(text or ' '.join(f'#{field}#' for field in fields))
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))
    return path


def content(fields=None, text='', tmp_path=None):
    holding = tmp_path / '_source.docx'
    make(holding, fields, text)
    return holding.read_bytes()


# -- what is offered -------------------------------------------------------

def test_a_built_in_template_is_offered(dirs):
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    assert templates.names() == ['COS.docx']
    assert templates.available()[0].built_in is True


def test_an_added_template_is_offered_beside_it(dirs):
    shipped, data = dirs
    make(shipped / 'COS.docx')
    make(data / 'cos_templates' / 'Custom.docx')
    assert templates.names() == ['COS.docx', 'Custom.docx']


def test_an_added_template_replaces_a_built_in_of_the_same_name(dirs):
    """
    The only way to correct a supplied layout on a host where the repository
    is not editable.
    """
    shipped, data = dirs
    make(shipped / 'COS.docx')
    make(data / 'cos_templates' / 'COS.docx')

    assert templates.names() == ['COS.docx']
    only = templates.available()[0]
    assert only.built_in is False
    assert only.path.parent == data / 'cos_templates'


def test_word_lock_files_are_not_templates(dirs):
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    (shipped / '~$COS.docx').write_bytes(b'lock')
    assert templates.names() == ['COS.docx']


def test_a_template_that_is_not_offered_has_no_path(dirs):
    assert templates.path_for('Nothing.docx') is None
    assert templates.path_for('') is None


# -- adding ----------------------------------------------------------------

def test_an_uploaded_template_is_kept_in_the_data_directory(dirs, tmp_path):
    """Beside the built in ones it would not survive a redeploy."""
    _shipped, data = dirs
    added = templates.add('Custom.docx', content(tmp_path=tmp_path))
    assert added.path == data / 'cos_templates' / 'Custom.docx'
    assert added.built_in is False
    assert 'Custom.docx' in templates.names()


def test_a_file_that_is_not_a_word_document_is_refused(dirs):
    with pytest.raises(templates.TemplateProblem, match='not a Word document'):
        templates.add('notes.txt', b'hello')


def test_something_named_docx_that_is_not_one_is_refused(dirs):
    with pytest.raises(templates.TemplateProblem, match='could not be opened'):
        templates.add('broken.docx', b'not a docx at all')


def test_a_word_document_with_no_fields_in_it_is_refused(dirs, tmp_path):
    """
    It would generate a certificate with every field blank, which looks like a
    certificate and is not one.
    """
    with pytest.raises(templates.TemplateProblem, match='none of the fields'):
        templates.add('empty.docx',
                      content(text='Dear customer,', tmp_path=tmp_path))


def test_a_refused_upload_leaves_nothing_behind(dirs):
    _shipped, data = dirs
    with pytest.raises(templates.TemplateProblem):
        templates.add('broken.docx', b'not a docx')
    assert list((data / 'cos_templates').iterdir()) == []


def test_a_template_missing_some_fields_is_kept_and_reported(dirs, tmp_path):
    """Worth saying, not worth refusing: those fields print blank."""
    added = templates.add(
        'partial.docx', content(fields=['certNum', 'SerialNum'], tmp_path=tmp_path))
    short = templates.missing_from(templates.placeholders_in(added.path))
    assert 'Customer' in short and 'Zones' in short
    assert 'partial.docx' in templates.names()


def test_the_case_modified_form_of_a_field_counts(dirs, tmp_path):
    """
    The generator substitutes #Customer@u# as well as #Customer#. Checking for
    the plain form alone would refuse a document that works.
    """
    body = ' '.join(f'#{f}@u#' for f in sorted(templates.REQUIRED_PLACEHOLDERS))
    added = templates.add('upper.docx', content(text=body, tmp_path=tmp_path))
    assert templates.missing_from(templates.placeholders_in(added.path)) == []


def test_an_upload_cannot_write_outside_the_template_directory(dirs, tmp_path):
    """A filename is a filename, not a path."""
    _shipped, data = dirs
    added = templates.add('../../escaped.docx', content(tmp_path=tmp_path))
    assert added.path.parent == data / 'cos_templates'
    assert not (tmp_path.parent / 'escaped.docx').exists()


# -- removing --------------------------------------------------------------

def test_removing_an_added_template_deletes_it(dirs, tmp_path):
    _shipped, data = dirs
    templates.add('Custom.docx', content(tmp_path=tmp_path))
    templates.remove('Custom.docx')
    assert 'Custom.docx' not in templates.names()
    assert not (data / 'cos_templates' / 'Custom.docx').exists()


def test_removing_a_built_in_template_hides_it_rather_than_deleting_it(dirs):
    """
    Deleting the file achieves nothing: it is part of the image and comes back
    with the next deploy.
    """
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    templates.remove('COS.docx')

    assert 'COS.docx' not in templates.names()
    assert (shipped / 'COS.docx').exists()
    assert [t.name for t in templates.hidden_built_ins()] == ['COS.docx']


def test_a_hidden_built_in_can_be_put_back(dirs):
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    templates.remove('COS.docx')
    templates.restore('COS.docx')
    assert templates.names() == ['COS.docx']
    assert templates.hidden_built_ins() == []


def test_hiding_survives_a_restart(dirs):
    shipped, data = dirs
    make(shipped / 'COS.docx')
    templates.remove('COS.docx')
    assert json.loads((data / 'hidden_templates.json').read_text()) == ['COS.docx']


def test_adding_one_under_a_hidden_name_brings_the_name_back(dirs, tmp_path):
    shipped, _data = dirs
    make(shipped / 'COS.docx')
    templates.remove('COS.docx')
    templates.add('COS.docx', content(tmp_path=tmp_path))

    assert 'COS.docx' in templates.names()
    assert templates.hidden_built_ins() == []


def test_removing_something_that_is_not_there_says_so(dirs):
    with pytest.raises(templates.TemplateProblem, match='no template named'):
        templates.remove('Absent.docx')


def test_removing_nothing_says_so(dirs):
    with pytest.raises(templates.TemplateProblem, match='No template named'):
        templates.remove('')


# -- the generator agrees with all of it -----------------------------------

def test_the_generator_offers_exactly_what_is_available(dirs, tmp_path):
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    templates.add('Custom.docx', content(tmp_path=tmp_path))

    from features.cos.generator import COSGenerator
    assert COSGenerator().get_available_templates() == templates.names()


def test_a_copy_can_be_taken_to_edit(dirs, tmp_path):
    shipped, _ = dirs
    make(shipped / 'COS.docx')
    out = templates.copy_out('COS.docx', tmp_path / 'copy' / 'COS.docx')
    assert out.exists() and out.stat().st_size > 0


def test_the_real_shipped_templates_all_carry_every_field():
    """
    Not a stand-in: the five committed with the application. One of them
    missing a field would print that field blank on a real certificate.
    """
    for template in templates.available():
        assert templates.missing_from(
            templates.placeholders_in(template.path)) == [], template.name
