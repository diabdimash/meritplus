"""
Running a report: the run bar, the run itself, and what it leaves.

The bar says what a run will ask Merit for and what stops it. A run goes
as a job owned by the person who started it, so the page can be left or
reloaded while it goes and pick it up again; the page follows it with a
tick, and keeps its answer only if it answers the report as it stands.
"""

import asyncio
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from nicegui import ui

from config.settings import settings
from core import session, sites
from core.api_client import MeritAPIClient
from core.job_manager import JobStatus, job_manager
from core.logger import logger
from domain import reporting
from domain.report_fields import FIELDS
from domain.reporting import Report
from features.reports import (changes, gather, rules, saved, sheet, sheet_view,
                              status)
from features.reports.bits import alive, attrs
from features.reports.pagestate import KIND, is_locked, report_of
from features.reports.preview import (PREVIEW, PREVIEW_PER_RIG, blocks_of,
                                      gaps_in, head_of, merged_titles, rig_of)


def restore(state: Dict):
    """
    Pick up a run this person started before reloading or leaving.

    The file waits on the server; the page used to forget it the moment it
    was reloaded, and the report had to be run again to be downloaded.
    """
    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    if not jobs:
        return
    latest = max(jobs, key=lambda j: j.created_at)
    found = report_of(state, latest.payload)
    if found is None:
        return
    state['chosen'] = found
    state['sites'] = list(latest.payload.get('sites', []))
    if latest.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        state['job'] = latest.id
    else:
        _finished(state, latest)


def draw(state: Dict):
    spot = state.get('run')
    stop = state.get('blockers')
    if not alive(spot) or not alive(stop):
        return
    spot.clear()
    stop.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    blockers = rules.run_blockers(report, len(state['sites']))
    busy = bool(state['job'])
    with spot:
        slow = reporting.needs_detail(report, FIELDS)
        with ui.element('span').classes(
                f'rp-cost{" slow" if slow and state["sites"] else ""}'):
            if state['sites']:
                ui.icon('bolt' if slow else 'sync_alt')
                said = gather.estimate(report, FIELDS,
                                       rigs=len(state['sites']))
                # One line in the bar; the whole of it on hover.
                attrs(ui.html(escape(said), tag='span'), title=said)
            else:
                ui.html('Add a rig to run this', tag='span')
        run = ui.button('Run report', icon='play_arrow',
                        on_click=lambda: run_report(state)) \
            .props('unelevated no-caps dense').classes('rp-small-btn rp-run')
        if blockers or busy:
            run.disable()
    blockers = [words for words in blockers
                if not words.startswith('Choose at least one rig')]
    if not blockers:
        return
    fixable = bool(rules.column_problems(report)
                   or rules.condition_problems(report)
                   or any(rules.link_problem(report, link)
                          for link in report.links)
                   or rules.split_problem(report))
    with stop, ui.element('div').classes('rp-block') \
            .props('role=status aria-label="What stops this running"'):
        for words in blockers:
            quiet = words.startswith(('Choose at least', 'Add at least'))
            with ui.element('span').classes(
                    f'rp-block-item{" quiet" if quiet else ""}'):
                ui.icon('info_outline' if quiet else 'error_outline')
                ui.html(escape(words), tag='span')
        if fixable and not is_locked(state):
            ui.button('Remove what cannot be filled',
                      on_click=lambda: changes.change(state,
                                                      rules.tidied(report))) \
                .props('flat no-caps dense').classes('rp-tidy')


def resite(state: Dict, chosen: List[str]):
    """
    A rig added or taken away. The run bar follows, and the one line under
    the spreadsheet that names the sheets the file will have; the rest of
    the spreadsheet does not depend on the rigs, and redrawing it -- every
    row of a run's preview -- for each chip was the slow part of the page.
    """
    state['sites'] = list(chosen)
    changes.redraw(state, 'run')
    line = state.get('sheets_line')
    if alive(line) and state['chosen'] is not None:
        line.set_content(sheet_view.sheets_line(state))


def chosen_rigs(state: Dict) -> List[str]:
    roster = sites.options()
    return [roster.get(site, site) for site in state['sites']]


class _Counted:
    """The client, counting the calls made through it, for the result."""

    def __init__(self, api):
        self._api = api
        self.calls = 0

    def __getattr__(self, name):
        found = getattr(self._api, name)
        if not callable(found):
            return found

        def counted(*args, **kwargs):
            self.calls += 1
            return found(*args, **kwargs)
        return counted


def run_report(state: Dict):
    report = state['chosen']
    if report is None or state['job']:
        return
    blockers = rules.run_blockers(report, len(state['sites']))
    if blockers:
        ui.notify(blockers[0], type='warning')
        return
    site_ids = list(state['sites'])
    rig_names = chosen_rigs(state)
    running = saved.for_running(report, datetime.now().year)
    auth = session.get_auth()

    job = job_manager.create_job(report.name, owner=state['owner'], kind=KIND)
    # Which report, and what it asked, as well as its name: the builder
    # stays open while it runs, and the report may be renamed or changed
    # before it ends.
    job.payload.update({'report': report.name, 'sites': site_ids,
                        'id': saved.identity(report),
                        'definition': saved.definition(report)})

    def work(current, *_):
        api = _Counted(MeritAPIClient(auth))

        def told(what, at, total):
            current.progress.update(at, max(total, 1), what)

        def stop():
            return current.status == JobStatus.CANCELLED

        rows = gather.run(api, running, site_ids, FIELDS, told=told,
                          stop=stop)
        told('Writing the spreadsheet', 1, 1)
        return answered(running, rows, rig_names, current.id,
                        reads=lambda: api.calls)

    state['job'] = job.id
    state['made'] = None
    state['made_for'] = saved.identity(report)
    state['made_as'] = ''
    state['failed'] = ''
    state['cancelled'] = False
    state['stale'] = False
    state['seen'] = None
    changes.redraw(state, 'status', 'run', 'builder', 'sheet')
    asyncio.create_task(_submit(job, work))


async def _submit(job, work):
    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f'report {job.name!r} could not start: {exc}')
        job.status = JobStatus.FAILED
        job.error = str(exc)


def cancel(state: Dict):
    if state['job']:
        job_manager.cancel_job(state['job'])
    tick(state)


def answered(report: Report, rows: Sequence[reporting.Row],
             rig_names: Sequence[str], job_id: str,
             reads: Callable[[], int] = lambda: 0) -> Dict:
    """
    What a finished run keeps: the workbook, written to the server's
    outputs, and of the rows only what the page shows.

    The workbook goes to the root of outputs/, which the housekeeping sweep
    clears past its retention -- set to outlive the job that points at it.
    Kept in the job instead, with every row beside it, a twenty thousand
    row run held tens of megabytes for a day, and each run again another.
    """
    made = reporting.cells(report, rows, FIELDS)
    heads = reporting.titles(report, FIELDS, rows)
    merge = merged_titles(report, rows)
    rig_title = head_of(report, rows, 'Rig')
    numbers = blocks_of(rows, [link.source for link in report.links
                               if link.per_part])
    per_rig: Dict[str, int] = {}
    first: List[Dict] = []
    by_rig: Dict[str, List[Dict]] = {}
    for at, cells in enumerate(made):
        rig = rig_of(cells, rig_title) if rig_title else ''
        per_rig[rig] = per_rig.get(rig, 0) + 1
        shown = {'block': numbers[at], 'cells': cells}
        if len(first) < PREVIEW:
            first.append(shown)
        theirs = by_rig.setdefault(rig, [])
        if len(theirs) < PREVIEW_PER_RIG:
            theirs.append(shown)
    blob = sheet.write(report.name, heads,
                       [{**cells, sheet.BLOCK: numbers[at]}
                        for at, cells in enumerate(made)],
                       rig_column=rig_title, repeated=merge,
                       flag_on=head_of(report, rows, 'Joint Number'))
    path = Path(settings.OUTPUTS_DIR) / f'report-{job_id}.xlsx'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    return {
        'name': sheet.filename(report.name), 'path': str(path),
        'rows': len(made), 'heads': heads, 'merge': merge,
        'spread': reporting.spread_labels(report, rows, FIELDS),
        'first': first, 'by_rig': by_rig if len(per_rig) > 1 else {},
        'per_rig': per_rig, 'rig_title': rig_title,
        'rigs': [r for r in per_rig if r and r != sheet.NO_RIG]
        or list(rig_names),
        'reads': reads(), 'gaps': gaps_in(report, rows),
        'at': datetime.now(),
    }


def _finished(state: Dict, job):
    """
    What a run that has ended leaves on the page -- its rows, or why there
    are none -- for the report it was of, found by which report that is,
    so a rename while it ran is followed.

    Its rows are shown only if they answer that report as it stands. The
    builder stays open while a run goes, and an edit made then had the
    answer to the report as it was shown as the answer to it as it is.
    """
    payload = job.payload
    report = report_of(state, payload)
    state['made_for'] = payload.get('id') or \
        (saved.identity(report) if report is not None else '')
    state['made'] = None
    state['made_as'] = ''
    state['failed'] = ''
    state['cancelled'] = False
    state['stale'] = False
    if job.status == JobStatus.COMPLETED and isinstance(job.result, dict):
        asked = payload.get('definition', '')
        now = saved.definition(report) if report is not None else asked
        if asked and asked != now:
            state['stale'] = True
            return
        state['made'] = job.result
        state['made_as'] = now
        state['editing'] = False
        state['tab'] = ''
    elif job.status == JobStatus.CANCELLED:
        state['cancelled'] = True
    else:
        state['failed'] = _plainly(job.error)


def tick(state: Dict):
    """Follow the run in hand, and redraw only what it changed."""
    if not state['job']:
        return
    job = job_manager.get_job(state['job'])
    if job is None:
        state['job'] = None
        changes.redraw(state, 'status', 'run')
        return
    mark = (job.status, job.progress.current, job.progress.total,
            job.progress.message)
    if mark == state['seen']:
        return
    state['seen'] = mark
    if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        status.draw(state)
        return

    state['job'] = None
    _finished(state, job)
    changes.redraw(state, 'status', 'builder', 'sheet', 'run')


def _plainly(error: Optional[str]) -> str:
    """A failure as something to tell a person, not a traceback."""
    text = (error or '').strip()
    if not text:
        return 'Merit stopped answering part way through.'
    if len(text) > 240:
        text = text[:240] + '…'
    return text if text.endswith('.') else text + '.'
