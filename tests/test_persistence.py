"""
What survives a redeploy, and what has to be told where to live.

Templates are committed, so they ship inside the image and come back with it.
The certificate number codes do not: somebody edits them in the app and they
are written to a file. Left inside the application directory, that file is
gone the next time a container is rebuilt, and the dictionary silently goes
back to the built-in defaults with nothing said about it.

So state written at runtime lives under DATA_DIR, which a deployment points at
a mounted volume, and which defaults to config/ where it has always been.
"""

import json
from pathlib import Path

import pytest

from config.settings import Settings, settings
from features.cos import codes


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """A stand-in DATA_DIR, so no test writes to the real dictionary."""
    folder = tmp_path / 'data'
    folder.mkdir()
    monkeypatch.setattr(settings, 'DATA_DIR', folder)
    monkeypatch.setattr(codes, 'CODES_FILE', folder / 'cos_codes.json')
    monkeypatch.setattr(codes, 'LEGACY_CODES_FILE', tmp_path / 'legacy.json')
    codes.reload()
    yield folder
    codes.reload()


# -- what ships with the image --------------------------------------------

def test_the_templates_are_committed():
    """
    They come back with the image on every deploy, so they need no volume.
    A template that was not committed would be missing from a fresh container
    and every generate would fail on a host that had just been rebuilt.
    """
    import subprocess
    tracked = subprocess.run(
        ['git', 'ls-files', 'cos_templates', 'templates'],
        capture_output=True, text=True, cwd=Settings.BASE_DIR).stdout.split()
    assert any(name.startswith('cos_templates/') for name in tracked)
    assert any(name.startswith('templates/') for name in tracked)


# -- where runtime state goes ---------------------------------------------

def test_codes_are_written_under_the_data_directory(data_dir):
    codes.save({'Transocean': '1001'}, {'Deepwater Aquila': 'DAQ'})
    assert (data_dir / 'cos_codes.json').exists()


def test_a_saved_dictionary_reads_back(data_dir):
    codes.save({'Noble': '1009'},
               {'Noble Voyager Offshore': codes.Code('NVY', 'Voyager')})
    codes.reload()
    assert codes.customer_code('Noble') == '1009'
    assert codes.rig_label('Noble Voyager Offshore') == 'Voyager'


def test_the_site_cache_goes_there_too(monkeypatch, tmp_path):
    """It rebuilds itself from Merit, but it belongs with the other state."""
    assert settings.SITES_FILE.parent == settings.DATA_DIR


def test_the_data_directory_defaults_to_where_it_has_always_been():
    """A checkout keeps working with no environment set at all."""
    assert Settings.DATA_DIR.name == 'config'


def test_a_deployment_can_put_it_somewhere_else(monkeypatch, tmp_path):
    monkeypatch.setenv('DATA_DIR', str(tmp_path / 'volume'))
    import importlib
    import config.settings as module
    importlib.reload(module)
    try:
        assert module.Settings.DATA_DIR == tmp_path / 'volume'
        assert module.Settings.SITES_FILE.parent == tmp_path / 'volume'
    finally:
        monkeypatch.delenv('DATA_DIR')
        importlib.reload(module)


# -- moving without losing what was there ---------------------------------

def test_a_dictionary_from_the_old_place_is_still_read(data_dir, tmp_path):
    """
    Pointing DATA_DIR at a fresh volume must not read as "no codes yet" and
    quietly fall back to the built-in defaults.
    """
    legacy = tmp_path / 'legacy.json'
    legacy.write_text(json.dumps(
        {'customers': {'Transocean': '1001'},
         'rigs': {'Deepwater Aquila': 'DAQ'}}), encoding='utf-8')
    codes.reload()
    assert codes.customer_code('Transocean') == '1001'
    assert codes.rig_code('Deepwater Aquila') == 'DAQ'


def test_the_new_place_wins_once_it_has_one(data_dir, tmp_path):
    (tmp_path / 'legacy.json').write_text(json.dumps(
        {'customers': {'Old': '0000'}, 'rigs': {}}), encoding='utf-8')
    (data_dir / 'cos_codes.json').write_text(json.dumps(
        {'customers': {'New': '1111'}, 'rigs': {}}), encoding='utf-8')
    codes.reload()
    assert codes.customer_code('New') == '1111'
    with pytest.raises(codes.UnknownCode):
        codes.customer_code('Old')


def test_saving_writes_to_the_new_place_not_the_old(data_dir, tmp_path):
    legacy = tmp_path / 'legacy.json'
    legacy.write_text(json.dumps({'customers': {'Transocean': '1001'},
                                  'rigs': {}}), encoding='utf-8')
    codes.reload()
    codes.save({'Transocean': '1001', 'Added': '1234'}, {})

    assert 'Added' in (data_dir / 'cos_codes.json').read_text(encoding='utf-8')
    assert 'Added' not in legacy.read_text(encoding='utf-8')


def test_nothing_anywhere_falls_back_to_the_shipped_defaults(data_dir):
    codes.reload()
    assert codes.customer_code('Transocean') == '1001'


# -- and the housekeeping sweep never comes near any of it ----------------

def test_the_sweep_cannot_reach_the_codes_or_the_templates(monkeypatch):
    """
    It only ever looks under outputs/. A sweep that could remove the codes
    dictionary or a template would break the app rather than tidy it.
    """
    from core import housekeeping
    monkeypatch.setattr(settings, 'TEMP_RETENTION_HOURS', 6)
    monkeypatch.setattr(settings, 'OUTPUT_RETENTION_HOURS', 48)
    for folder, _retention, _recursive in housekeeping._swept():
        assert settings.OUTPUTS_DIR in folder.parents or folder == settings.OUTPUTS_DIR
        assert settings.DATA_DIR not in folder.parents and folder != settings.DATA_DIR
