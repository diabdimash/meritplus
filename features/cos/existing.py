"""
Existing certificates: documents generated elsewhere, filed against their joints.

The serial comes from the filename and the dates from inside the document, and
any file that cannot supply both is listed as skipped rather than uploaded on
a guess. Which of the readable ones a run files is ticked, as it is for a
generated run.
"""

import asyncio
from pathlib import Path

from nicegui import events, ui

from config.settings import settings
from core import files, session, sites
from core.api_client import MeritAPIClient
from core.job_manager import job_manager
from core.logger import logger
from features.cos import filing, fill, reader
from features.cos.filing_details import _filing_details, _uploaded
from features.cos.state import (KIND, CosState, _after_change, _busy,
                                _redraw_actions, _say)
from ui.controls import hint, row


def _existing_source(state: CosState):
    with row('Rig'):
        state.site = ui.select(options=sites.options(), with_input=True) \
            .props('outlined dense hide-bottom-space use-input '
                   'data-tour=cos-site').classes('w-full')
        hint('The certificates are filed against the joints on this rig')

    async def receive(event: events.UploadEventArguments):
        await _load_certificate(state, event)

    with ui.element('div').classes('drop-zone w-full').style('margin-top: 10px;') \
            .props('data-tour=cos-certificates'):
        ui.upload(on_upload=receive, auto_upload=True, multiple=True,
                  label='Drop the certificates here, or browse') \
            .props('accept=".pdf,.docx" flat bordered hide-upload-btn') \
            .classes('w-full')
    state.files_note = hint(
        'Named as this app names them, for example '
        'COS Letter_1003-AMS-AMS087-2009148510613-26-2.pdf')
    state.files_list = ui.column().classes('w-full gap-0') \
        .style('margin-top: 8px; max-height: 220px; overflow-y: auto;')


def _render_certificates(state: CosState):
    """
    Every dropped certificate, and why any of them cannot be filed.

    A count of how many are ready says nothing about the ones that are not, and
    a file skipped without a reason is a file nobody can fix.
    """
    listing = state.files_list
    if listing is None:
        return
    listing.clear()

    fileable = _fileable_certificates(state)
    picked = _picked_certificates(state)

    with listing:
        if fileable:
            # Worded as the generated run words it, because they are the
            # same question asked of the same kind of list.
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 2px 0 4px;'):
                every = ui.checkbox(
                    value=len(picked) == len(fileable)).props('dense')
                every.on_value_change(
                    lambda event: _pick_all_certificates(state, event.value))
                filed = sum(1 for c in state.files if c.filed)
                ui.label(f'{len(picked)} of {len(fileable)} to file'
                         + (f', {filed} already in Merit' if filed else '')) \
                    .style('font-size: 0.74rem; color: var(--text-muted);')

        for index, certificate in enumerate(state.files):
            with ui.row().classes('w-full items-start gap-2 no-wrap') \
                    .style('padding: 4px 0;'):
                if index in fileable:
                    box = ui.checkbox(value=index in picked).props('dense')
                    box.on_value_change(
                        lambda event, i=index:
                            _pick_certificate(state, i, event.value))
                else:
                    if certificate.outcome:
                        mark = 'cloud_done' if certificate.filed else 'cancel'
                        tint = ('var(--positive)' if certificate.filed
                                else 'var(--critical)')
                    else:
                        mark = ('check_circle' if certificate.ok
                                else 'error_outline')
                        tint = ('var(--positive)' if certificate.ok
                                else 'var(--caution)')
                    ui.icon(mark).classes('text-sm') \
                        .style(f'color: {tint}; margin-top: 2px;')
                with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                    ui.label(certificate.name).style(
                        'font-size: 0.76rem; overflow: hidden;'
                        'text-overflow: ellipsis; white-space: nowrap;')
                    if certificate.outcome:
                        ui.label(certificate.outcome).style(
                            'font-size: 0.72rem; white-space: normal; color: '
                            + ('var(--positive);' if certificate.filed
                               else 'var(--critical);'))
                    elif certificate.ok:
                        ui.label(
                            f'{certificate.serial}   '
                            f'{fill.format_date(certificate.issue_date)} to '
                            f'{fill.format_date(certificate.expiry_date)}'
                        ).style('font-size: 0.72rem; color: var(--text-faint);')
                    else:
                        for problem in certificate.problems:
                            ui.label(problem).style(
                                'font-size: 0.72rem; color: var(--caution);'
                                'white-space: normal;')


def _fileable_certificates(state: CosState) -> set:
    """
    Which of the dropped certificates could be filed: readable, not yet sent.

    `ready` is both -- reader.Certificate calls itself ready when it has no
    problems and is not already filed -- and filing one twice puts a second
    copy of the same document on the same joint, which nothing here can undo.
    """
    return {index for index, certificate in enumerate(state.files)
            if certificate.ready}


def _picked_certificates(state: CosState) -> set:
    """The ticked ones, never counting any that has stopped being fileable."""
    return state.files_picked & _fileable_certificates(state)


def _pick_all_certificates(state: CosState, wanted: bool):
    state.files_picked = _fileable_certificates(state) if wanted else set()
    _render_certificates(state)
    _after_change(state)


def _pick_certificate(state: CosState, index: int, wanted: bool):
    if wanted:
        state.files_picked.add(index)
    else:
        state.files_picked.discard(index)
    _render_certificates(state)
    _after_change(state)


def _upload_folder() -> Path:
    """
    Where this browser's dropped certificates are kept until they are filed.

    A folder per session, not one for everybody. Unique names alone keep two
    uploads from overwriting each other; a folder of one's own also means no
    name anybody can give a file reaches a document somebody else dropped.
    """
    folder = settings.TEMP_DIR / 'cos_uploads' / session.current().id
    folder.mkdir(parents=True, exist_ok=True)
    return folder


async def _load_certificate(state: CosState, event: events.UploadEventArguments):
    """Read one dropped certificate and add it to the list."""
    try:
        given = Path(event.name).name
        held = files.reserve_unique_path(_upload_folder(), given)
        held.write_bytes(event.content.read())

        # Read from the held copy, but under the name the user gave it: the
        # serial and the number are in that name, and the held copy can carry a
        # uniqueness suffix that would stop it parsing. The name is handed over
        # as a string. This used to open held.with_name(event.name) -- the file
        # of that name in a folder everyone's uploads went into, which is the
        # one somebody else dropped a minute earlier if they dropped one.
        certificate = reader.read(held, name=given)
        if not certificate.ok:
            logger.warning(f"{event.name} cannot be filed: "
                           f"{'; '.join(certificate.problems)}")
        state.files.append(certificate)
        # Ticked on arrival. Dropping a folder in and filing it is the
        # ordinary case; taking one out is the exception, so the exception
        # is what costs a click.
        if certificate.ready:
            state.files_picked.add(len(state.files) - 1)
    except Exception as exc:
        logger.error(f"Could not read {event.name}: {exc}")

    ready = sum(1 for item in state.files if item.ready)
    state.files_note.text = (
        f'{ready} of {len(state.files)} ready to file')
    _render_certificates(state)
    _after_change(state)


def _upload(state: CosState, panels: dict):
    site_id = state.site.value
    if not site_id:
        _say(state, 'Choose the rig to file them against', 'caution')
        return

    picked = _picked_certificates(state)
    if not _fileable_certificates(state):
        _say(state, 'Everything readable here has already been filed',
             'caution')
        return
    if not picked:
        _say(state, 'Tick the certificates to file', 'caution')
        return
    ready = [state.files[index] for index in sorted(picked)]

    def go(choices):
        # Marked at the confirm, before the run, not after. Merit takes a
        # second per certificate and the button is live for all of it;
        # pressing it again files a second copy of the same document
        # against the same riser, and nothing here can take that back. Not
        # at the button press: marked then, a Cancel in the window left
        # them filed that never were, and they could not be filed again.
        going = [certificate for certificate in ready if not certificate.filed]
        if not going:
            return
        for certificate in going:
            certificate.filed = True
        _busy(state, f'Filing {len(going)} certificates in Merit')
        asyncio.create_task(_run_upload(
            state=state, panels=panels, ready=going, site_id=site_id,
            choices=choices, auth=session.get_auth(), owner=state.owner,
        ))

    first = ready[0]
    _filing_details(state, len(ready), go,
                    sample={'certNum': first.certificate_number,
                            'SerialNum': first.serial})


async def _run_upload(state, panels, ready, site_id, choices, auth, owner):

    job = job_manager.create_job(f'{len(ready)} certificates to Merit',
                                 owner=owner, kind=KIND)

    def work(current_job, *_):
        done = filing.file_all(
            MeritAPIClient(auth), [_uploaded(c) for c in ready],
            site_id=site_id, choices=choices,
            told=lambda at, total, name:
                current_job.progress.update(at, total, name))

        # What Merit said, rather than that it said no. A run that refuses
        # everything for one reason read as a run that refused everything.
        for certificate, outcome in zip(ready, done.outcomes):
            certificate.filed = outcome.filed
            certificate.outcome = outcome.said

        current_job.record('Filed', done.filed)
        if done.refused:
            current_job.record('Refused', done.refused)
        return [(c.name, c.filed, c.outcome) for c in ready]

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Upload failed: {exc}")
        state.busy = None
        _say(state, f'Upload failed: {exc}', 'critical')
        _redraw_actions(state, panels)
