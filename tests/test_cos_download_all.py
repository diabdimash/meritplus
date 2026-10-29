"""
Zipping up a run's certificates, when some of them have gone.

The files live under outputs/, which housekeeping sweeps on its own schedule
-- TEMP_RETENTION_HOURS and OUTPUT_RETENTION_HOURS, six and twenty-four in
the container. So a certificate can exist when the list is checked and be
gone a moment later when it is written into the zip.

It was checked once, then written with nothing around it. One file taken in
between raised inside a click handler, which NiceGUI logs and the page does
not mention: the button appears to do nothing, and a partly built zip is
left in outputs/ for housekeeping to find later.
"""
import asyncio
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from features.cos import downloads


def run(coroutine):
    """The zip is built in a worker; the download is handed over after."""
    return asyncio.run(coroutine)


class Job:
    created_at = datetime(2026, 10, 13, 9, 30)


@pytest.fixture
def told(monkeypatch):
    """What the page would have said to the person."""
    said = []
    monkeypatch.setattr(downloads.ui, 'notify',
                        lambda text, **kw: said.append((kw.get('type'), text)))
    return said


@pytest.fixture
def sent(monkeypatch):
    """What it would have handed the browser."""
    out = []
    monkeypatch.setattr(downloads.ui.download, 'file',
                        lambda path, name: out.append(Path(path)))
    return out


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads.settings, 'OUTPUTS_DIR', tmp_path)
    return tmp_path


def certificates(folder: Path, how_many: int):
    made = []
    for index in range(how_many):
        path = folder / f'COS Letter_{index}.pdf'
        path.write_bytes(b'%PDF-1.4 certificate')
        made.append(path)
    return made


def test_a_whole_run_is_zipped(outputs, told, sent):
    documents = certificates(outputs, 3)
    run(downloads._download_all(documents, Job()))
    assert len(sent) == 1
    with zipfile.ZipFile(sent[0]) as bundle:
        assert sorted(bundle.namelist()) == ['COS Letter_0.pdf',
                                             'COS Letter_1.pdf',
                                             'COS Letter_2.pdf']
    assert told == []


def test_one_taken_mid_zip_is_named_and_the_rest_still_arrive(outputs, told,
                                                              sent):
    """
    The case the guard is for. The file is there when the list is checked
    and gone when it is written, which is housekeeping doing its job.
    """
    documents = certificates(outputs, 3)
    real_write = zipfile.ZipFile.write

    def write(self, filename, arcname=None, **kw):
        if Path(filename).name == 'COS Letter_1.pdf':
            Path(filename).unlink()      # swept between the check and here
        return real_write(self, filename, arcname, **kw)

    zipfile.ZipFile.write = write
    try:
        run(downloads._download_all(documents, Job()))
    finally:
        zipfile.ZipFile.write = real_write

    assert len(sent) == 1, 'the other two should still be downloadable'
    with zipfile.ZipFile(sent[0]) as bundle:
        assert sorted(bundle.namelist()) == ['COS Letter_0.pdf',
                                             'COS Letter_2.pdf']
    assert told and told[0][0] == 'warning'
    assert 'COS Letter_1.pdf' in told[0][1]


def test_all_of_them_gone_says_so_and_leaves_no_zip(outputs, told, sent):
    documents = certificates(outputs, 2)
    real_write = zipfile.ZipFile.write

    def write(self, filename, arcname=None, **kw):
        Path(filename).unlink()
        return real_write(self, filename, arcname, **kw)

    zipfile.ZipFile.write = write
    try:
        run(downloads._download_all(documents, Job()))
    finally:
        zipfile.ZipFile.write = real_write

    assert sent == [], 'nothing to hand over'
    assert told and told[0][0] == 'negative'
    assert list(outputs.glob('cos_exports/*.zip')) == [], 'no half-built zip'


def test_nothing_on_disk_at_all_is_said_before_any_zip_is_started(outputs,
                                                                  told, sent):
    run(downloads._download_all([outputs / 'gone.pdf'], Job()))
    assert sent == []
    assert told == [('negative', 'Those certificates are no longer on disk')]
    assert not (outputs / 'cos_exports').exists()


def test_a_single_certificate_is_handed_over_on_its_own(outputs, told, sent,
                                                        monkeypatch):
    """No zip for one file, which is what the person would have to unpack."""
    one = certificates(outputs, 1)[0]
    handed = []
    monkeypatch.setattr(downloads, '_download_one', handed.append)
    run(downloads._download_all([one], Job()))
    assert handed == [one]
    assert sent == []
