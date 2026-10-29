"""
The joint list coming in: the spreadsheet dropped on the page, read and kept.
"""

import asyncio
from pathlib import Path

from nicegui import events, ui

from config.settings import settings
from core import files
from core.logger import logger
from features.cos import sheet
from features.cos.state import _after_change, _say
from ui.controls import hint, row


def _sheet_source(state: dict) -> dict:
    """
    The spreadsheet, in a row like every other field.

    It was briefly given a band of its own to stop its file list growing over
    the control above it. Capping the height and hiding the overflow is the
    actual fix, and it costs no room.
    """
    controls = {}

    async def receive(event: events.UploadEventArguments):
        await _load_sheet(state, event)

    with row('Joint list'):
        with ui.element('div').classes('drop-zone w-full'):
            ui.upload(on_upload=receive, auto_upload=True, max_files=1,
                      label='Drop a spreadsheet, or browse') \
                .props('accept=".xlsx,.xlsm" flat bordered hide-upload-btn') \
                .classes('w-full')
        controls['sheet_note'] = hint('Column C or column E has to name the joint')
    return controls


def _keep_and_read(name: str, content: bytes) -> 'sheet.Sheet':
    """The upload on disk, so it can be written back, and read. Off the loop."""
    settings.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    held = files.reserve_unique_path(settings.TEMP_DIR, name)
    held.write_bytes(content)
    return sheet.read(held)


async def _load_sheet(state: dict, event: events.UploadEventArguments):
    """
    Read an uploaded workbook, keeping the file so it can be written back.

    Written and read in a worker: load_workbook over a customer's sheet is
    the event loop -- every browser on the server -- standing still for it.
    What it found is put on the page back here, on the loop.
    """
    try:
        loaded = await asyncio.to_thread(
            _keep_and_read, Path(event.name).name, event.content.read())
        state['sheet'] = loaded
        state['rows'] = [dict(entry) for entry in loaded.rows]
        state['problems'] = {}
        # Every joint, ticked. A sheet is uploaded to be worked on whole, and
        # boxes that read as empty while the buttons act on everything anyway
        # say two different things about the same state.
        state['selected'] = set(range(len(state['rows'])))

        state['sheet_note'].text = (
            f'{len(loaded)} joints from {Path(event.name).name}')
        _say(state, f'{len(loaded)} joints read. Generate from the sheet as it is, '
               f'or fill from Merit first.', 'positive')
    except Exception as exc:
        logger.error(f"Could not read the workbook: {exc}")
        state['rows'] = []
        state['sheet'] = None
        # Both are held by position against rows that have just gone. Left
        # behind, the next row added by hand inherited a note about a joint
        # from the sheet that failed to load.
        state['selected'] = set()
        state['problems'] = {}
        _say(state, f'Could not read that workbook: {exc}', 'critical')
    _after_change(state)
