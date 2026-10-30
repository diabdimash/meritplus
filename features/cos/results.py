"""
The output panel: every run this session started, its certificates, and
filing a generated run in Merit from the rows that generated it.
"""

import asyncio
from pathlib import Path
from typing import List

from nicegui import ui

from core import session
from core.api_client import MeritAPIClient
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from features.cos import filing
from features.cos.downloads import _download_all, _download_one, _size_of
from features.cos.filing_details import _filing_details, _generated
from features.cos.merit_names import _site_for
from features.cos.state import (ACCENT, KIND, CosState, ResultsPanel, _busy,
                                _say)


def _results_panel(state: CosState) -> ResultsPanel:
    # The tour draws its example of a finished run in here.
    with ui.element('div').classes('panel w-full') \
            .props('data-tour=cos-output'):
        ui.label('Output').classes('panel-header')
        body = ui.column().classes('w-full gap-0')
    return ResultsPanel(body=body)


def _render_results(state: CosState):
    # Asked for rather than indexed, as everything else that redraws here does.
    # Reached before the panel exists -- or from a helper that only wanted to
    # change what is selected -- indexing it raised KeyError.
    panel_parts = state.results
    if not panel_parts:
        return
    body = panel_parts.body
    body.clear()

    jobs = job_manager.get_jobs_for(state.owner, kind=KIND)
    jobs.sort(key=lambda j: -j.created_at.timestamp())

    with body:
        if not jobs:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('description').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('Certificates you generate or file will appear here') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
            return

        for index, job in enumerate(jobs[:6]):
            _result_row(state, job, first=index == 0)


def _result_row(state: CosState, job, first: bool):
    if not first:
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')
    with ui.column().classes('w-full gap-0').style('padding: 12px 18px 14px;') \
            .props('data-tour=cos-run'):
        with ui.row().classes('w-full items-center gap-3 no-wrap'):
            icon, colour = {
                JobStatus.RUNNING: ('sync', ACCENT),
                JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
                JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
                JobStatus.FAILED: ('cancel', 'var(--critical)'),
            }.get(job.status, ('help_outline', 'var(--text-faint)'))
            # A job that ran to the end is not a job that worked. Merit refusing
            # every certificate finishes cleanly, and a green tick over "1
            # Refused" says the opposite of what happened.
            if job.status == JobStatus.COMPLETED and job.summary.get('Refused'):
                icon = ('error_outline' if job.summary.get('Filed')
                        else 'cancel')
                colour = ('var(--caution)' if job.summary.get('Filed')
                          else 'var(--critical)')
            ui.icon(icon).classes('text-lg').style(f'color: {colour};')

            with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                ui.label(job.name).style('font-size: 0.85rem; font-weight: 540;')
                ui.label(job.progress.message or
                         job.created_at.strftime('%d %b %Y at %H:%M')) \
                    .style('font-size: 0.76rem; color: var(--text-muted);')

            documents = _generated_files(job)
            if job.status == JobStatus.COMPLETED and documents:
                if job.payload.get('rows'):
                    picked = _picked_names(job, documents)
                    button = ui.button(
                        f'File {len(picked)} in Merit' if picked
                        else 'File in Merit',
                        icon='cloud_upload',
                        on_click=lambda j=job: _file_generated(state, j))
                    button.props('outline no-caps dense').style(
                        f'color: {ACCENT}; height: 30px; padding: 0 12px;')
                    button.set_enabled(bool(picked))
                    if not picked:
                        button.tooltip(
                            'Every certificate in this run is already in Merit'
                            if _filed_names(job) else 'Tick the ones to file')
                ui.button(f'Download all ({len(documents)})', icon='download',
                          on_click=lambda d=documents, j=job: _download_all(d, j)) \
                    .props('unelevated no-caps dense') \
                    .style(f'background: {ACCENT}; height: 30px; padding: 0 12px;')

        if job.status == JobStatus.RUNNING:
            ui.linear_progress(value=job.progress.percentage / 100,
                               show_value=False, size='4px') \
                .props('rounded color=primary').classes('mt-3')

        if job.status == JobStatus.COMPLETED and documents:
            _document_list(state, job, documents)

        if job.summary:
            with ui.row().classes('items-baseline gap-x-6 flex-wrap') \
                    .style('padding: 10px 0 0 31px;'):
                for label, value in job.summary.items():
                    with ui.row().classes('items-baseline gap-1.5 no-wrap'):
                        ui.label(str(value)).style(
                            f'font-size: 0.95rem; font-weight: 620; color: {ACCENT};')
                        ui.label(label).style(
                            'font-size: 0.74rem; color: var(--text-muted);')


def _filed_names(job) -> set:
    """Which of a run's certificates are already in Merit."""
    return set(job.payload.get('filed_names') or [])


def _picked_names(job, documents) -> set:
    """
    Which of a run's certificates the file button will send.

    Held on the job rather than in the row that draws it, because the results
    list is rebuilt whenever anything changes and a checkbox owned by the
    drawing would forget itself every second.

    Everything not already filed, until somebody says otherwise: a run is
    generated to be filed, and boxes that read as empty while the button files
    them all anyway say two different things about the same state.
    """
    if 'to_file' not in job.payload:
        job.payload['to_file'] = [d.name for d in documents
                                  if d.name not in _filed_names(job)]
    already = _filed_names(job)
    return {name for name in job.payload['to_file'] if name not in already}


def _toggle_document(state: CosState, job, name: str, wanted: bool):
    picked = set(job.payload.get('to_file') or [])
    if wanted:
        picked.add(name)
    else:
        picked.discard(name)
    job.payload['to_file'] = sorted(picked)
    _render_results(state)


def _pick_all_documents(state: CosState, job, documents, wanted: bool):
    already = _filed_names(job)
    job.payload['to_file'] = ([d.name for d in documents if d.name not in already]
                              if wanted else [])
    _render_results(state)


def _generated_pairs(job) -> List[tuple]:
    """
    Each certificate a run produced, paired with the row it came from.

    generate_bulk preserves the order it was given and numbers each result, so
    the rows kept on the job line up with the documents written from them. That
    pairing is what lets a run be filed in Merit without opening a single one
    of them: the number, the serial and both dates were known before the
    document existed, and reading them back out of a PDF to learn what we
    already knew is work for no reason.
    """
    rows = job.payload.get('rows') or []
    pairs = []
    for index, entry in enumerate(job.result or []):
        if not isinstance(entry, dict) or index >= len(rows):
            continue
        document = entry.get('pdf') or entry.get('word')
        if document and Path(document).exists():
            pairs.append((rows[index], Path(document)))
    return pairs


def _file_generated(state: CosState, job):
    """File a run's certificates in Merit, from what generated them."""
    site_id = job.payload.get('site_id') or _site_for(state.rig.value or '')
    if not site_id:
        _say(state, 'No Merit site matches that rig, so there is nowhere to '
                    'file these', 'caution')
        return

    pairs = _generated_pairs(job)
    if not pairs:
        _say(state, 'Those certificates are no longer on disk', 'caution')
        return

    # Only what is ticked, and never one that is already in Merit. Filing was
    # all or nothing, so a run with one bad row could not be filed at all.
    picked = _picked_names(job, [document for _entry, document in pairs])
    pairs = [(entry, document) for entry, document in pairs
             if document.name in picked]
    if not pairs:
        _say(state, 'None of those certificates are selected', 'caution')
        return

    def go(choices):
        _busy(state, f'Filing {len(pairs)} certificates in Merit')
        asyncio.create_task(_run_file_rows(
            state=state, panels=state.panels, pairs=pairs, site_id=site_id,
            choices=choices, auth=session.get_auth(), owner=state.owner,
            source_job=job,
        ))

    _filing_details(state, len(pairs), go, sample=pairs[0][0])


async def _run_file_rows(state, panels, pairs, site_id, choices, auth,
                         owner, source_job):

    job = job_manager.create_job(f'{len(pairs)} certificates to Merit',
                                 owner=owner, kind=KIND)

    def work(current_job, *_):
        done = filing.file_all(
            MeritAPIClient(auth),
            [_generated(entry, document) for entry, document in pairs],
            site_id=site_id, choices=choices,
            told=lambda at, total, name:
                current_job.progress.update(at, total, name))

        # Named rather than counted, so a run filed in two goes knows which
        # half it has already sent.
        already = list(source_job.payload.get('filed_names') or [])
        source_job.payload['filed_names'] = already + done.filed_names

        current_job.record('Filed', done.filed)
        if done.refused:
            current_job.record('Refused', done.refused)
        current_job.payload['reasons'] = done.reasons
        return done.reasons

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Filing failed: {exc}")
        state.busy = None
        _say(state, f'Filing failed: {exc}', 'critical')


def _generated_files(job) -> List[Path]:
    """
    The documents a generate job produced, as paths that still exist.

    generate_bulk returns a row per certificate carrying whichever of the PDF
    and the Word file was asked for. The upload job returns something else
    entirely, so anything that is not that shape yields nothing rather than
    raising.
    """
    found = []
    for entry in (job.result or []):
        if not isinstance(entry, dict):
            continue
        for key in ('pdf', 'word'):
            path = entry.get(key)
            if path and Path(path).exists():
                found.append(Path(path))
    return found


def _document_list(state: CosState, job, documents: List[Path]):
    """
    Every certificate in the run: downloadable on its own, and tickable.

    Filing was all or nothing, so a run of forty with one that should not go
    could not be filed at all. One already in Merit shows as filed and has no
    box, because filing it twice puts two of the same certificate on the joint.
    """
    already = _filed_names(job)
    picked = _picked_names(job, documents)
    fileable = [d for d in documents if d.name not in already]

    if fileable and job.payload.get('rows'):
        with ui.row().classes('w-full items-center gap-2 no-wrap') \
                .style('padding: 8px 0 2px 31px;'):
            every = ui.checkbox(value=len(picked) == len(fileable)).props('dense')
            every.on_value_change(
                lambda event: _pick_all_documents(state, job, documents,
                                                  event.value))
            ui.label(f'{len(picked)} of {len(fileable)} to file'
                     + (f', {len(already)} already in Merit' if already else '')) \
                .style('font-size: 0.74rem; color: var(--text-muted);')

    with ui.column().classes('w-full gap-0') \
            .style('padding: 4px 0 0 31px; max-height: 210px; overflow-y: auto;'):
        for document in documents:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 3px 0;'):
                if document.name in already:
                    ui.icon('check_circle').classes('text-sm') \
                        .style('color: var(--positive);') \
                        .tooltip('Already in Merit')
                elif job.payload.get('rows'):
                    box = ui.checkbox(
                        value=document.name in picked).props('dense')
                    box.on_value_change(
                        lambda event, n=document.name:
                            _toggle_document(state, job, n, event.value))
                else:
                    ui.icon('description').classes('text-sm') \
                        .style('color: var(--text-faint);')

                ui.label(document.name).style(
                    'font-size: 0.76rem; flex: 1; min-width: 0; overflow: hidden;'
                    'text-overflow: ellipsis; white-space: nowrap;'
                    + ('color: var(--text-muted);' if document.name in already
                       else ''))
                ui.label(_size_of(document)).style(
                    'font-size: 0.72rem; color: var(--text-faint);')
                ui.button(icon='download',
                          on_click=lambda d=document: _download_one(d)) \
                    .props('flat dense size=xs').style(f'color: {ACCENT};')
