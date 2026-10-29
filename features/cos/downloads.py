"""
What the page hands back: a blank joint list, the filled one, and certificates.

Every workbook and every zip is built in a worker and handed to the browser
back on the loop, because loading a customer's sheet or deflating forty
certificates on the event loop is every browser on the server waiting.
"""

import asyncio
import zipfile
from pathlib import Path
from typing import List

from nicegui import ui

from config.settings import settings
from core import files
from core.logger import logger
from features.cos import sheet
from features.cos.state import CosState, _say


async def _download_template(state: CosState):
    """
    An empty workbook to fill in elsewhere and bring back.

    Laid out exactly as this reads them, which is the point: a sheet somebody
    builds in Excel from a blank page has the columns in whatever order seemed
    sensible that day, and this reads by letter. Built in a worker, handed
    over on the loop.
    """
    try:
        out = await asyncio.to_thread(_write_template)
        ui.download.file(out, 'Joint list template.xlsx')
    except Exception as exc:
        logger.error(f"Could not write the template: {exc}")
        _say(state, f'Could not write the template: {exc}', 'critical')


def _write_template() -> Path:
    folder = settings.COS_OUTPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    out = files.reserve_unique_path(folder, 'Joint_list_template.xlsx')
    return sheet.write_new([sheet.blank_row() for _ in range(20)], out)


async def _download_sheet(state: CosState):
    """
    Hand back the same workbook with the gaps closed.

    The rows are taken here, on the loop, as they stand when the button is
    pressed; copying the workbook, loading it and saving it is a worker's.
    """
    if not state.rows:
        return
    rows = [dict(entry) for entry in state.rows]
    loaded = state.sheet
    try:
        out = await asyncio.to_thread(_write_sheet, loaded, rows)
        ui.download.file(out, out.name)
    except Exception as exc:
        logger.error(f"Could not write the workbook: {exc}")
        _say(state, f'Could not write the workbook: {exc}', 'critical')


def _write_sheet(loaded, rows) -> Path:
    """The workbook written back, or laid out new. Off the loop."""
    folder = settings.COS_OUTPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    if loaded:
        out = files.reserve_unique_path(
            folder, f'{loaded.path.stem}_filled.xlsx')
        return sheet.write(loaded, rows, out)
    # Typed in rather than uploaded, so there is no workbook to write back
    # into and a new one is laid out the way this reads them.
    out = files.reserve_unique_path(folder, 'Joint_list.xlsx')
    return sheet.write_new(rows, out)


def _download_one(document: Path):
    if not document.exists():
        ui.notify('That certificate is no longer on disk', type='negative')
        return
    ui.download.file(document, document.name)


async def _download_all(documents: List[Path], job):
    """
    Every certificate in the run, as one zip.

    This replaces a button that opened the output folder. Opening a folder
    works only while the server and the browser are the same machine, which
    stops being true the moment this is deployed, and downloading forty four
    certificates one at a time is not a workflow either.

    Zipped in a worker: deflating forty certificates on the event loop is
    every browser on the server waiting for one person's download. What is
    said about it, and the download itself, happen back on the loop.
    """
    live = [document for document in documents if document.exists()]
    if not live:
        ui.notify('Those certificates are no longer on disk', type='negative')
        return
    if len(live) == 1:
        _download_one(live[0])
        return

    try:
        archive, missing = await asyncio.to_thread(
            _zip, live, f'Certificates_{job.created_at:%Y%m%d_%H%M}.zip')
    except OSError as exc:
        logger.error(f'Could not build the zip: {exc}')
        ui.notify('Could not build the zip. The certificates are still '
                  'listed above and can be downloaded one at a time.',
                  type='negative')
        return

    if archive is None:
        ui.notify('Those certificates are no longer on disk', type='negative')
        return
    if missing:
        ui.notify(f'{len(missing)} of {len(live)} are no longer on disk and '
                  f'are not in the zip: {", ".join(missing[:3])}'
                  + (' ...' if len(missing) > 3 else ''), type='warning')
    ui.download.file(archive, archive.name)


def _zip(live: List[Path], name: str):
    """
    The certificates in one zip: (where it is, the names that had gone).

    Checked for existing a moment ago and checked again per file, because
    housekeeping sweeps outputs/ on its own schedule and can take one between
    the two. A certificate that has gone is named rather than silently left
    out of the zip somebody then sends on. If every one has gone there is no
    zip, rather than an empty one, and nothing half built is left behind.
    """
    folder = settings.COS_OUTPUTS_DIR
    archive = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        archive = files.reserve_unique_path(folder, name)
        missing = []
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for document in live:
                try:
                    bundle.write(document, document.name)
                except OSError:
                    missing.append(document.name)
    except OSError:
        if archive is not None:
            archive.unlink(missing_ok=True)
        raise
    if len(missing) == len(live):
        archive.unlink(missing_ok=True)
        return None, missing
    return archive, missing


def _size_of(path: Path) -> str:
    try:
        size = float(path.stat().st_size)
    except OSError:
        return ''
    if size < 1024:
        return f'{size:.0f} B'
    for unit in ('KB', 'MB', 'GB'):
        size /= 1024
        if size < 1024 or unit == 'GB':
            return f'{size:.1f} {unit}'
    return ''
