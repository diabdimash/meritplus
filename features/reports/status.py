"""
How the last run went, in a card above the spreadsheet: running, done with
the file to download, empty and why, stopped, failed, or answering the
report as it was before an edit.
"""

from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import Callable, Dict, Optional

from nicegui import ui

from core.job_manager import job_manager
from features.reports import builder, running, wording
from features.reports.bits import alive
from features.reports.pagestate import current_result, is_mine


def draw(state: Dict):
    spot = state.get('status')
    if not alive(spot):
        return
    spot.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    with spot:
        if state['job']:
            _status_running(state)
        elif is_mine(state) and state['failed']:
            _status_card('fail', 'error_outline', "The report didn't finish",
                         f'{state["failed"]} Nothing was downloaded.',
                         [('Try again', 'refresh', True,
                           lambda: running.run_report(state))])
        elif is_mine(state) and state['cancelled']:
            _status_card('empty', 'block', 'Stopped',
                         'Nothing was downloaded. The definition is as you '
                         'left it.', [('Run again', 'play_arrow', True,
                                       lambda: running.run_report(state))])
        elif is_mine(state) and state['stale']:
            # Shown as this report's, the rows would be the answer to what
            # it asked before the edit, under what it asks now.
            _status_card('empty', 'update',
                         'The report changed while it ran',
                         'What it found answers the report as it was when '
                         'it started, so it is not shown. Run it again for '
                         'the report as it is now.',
                         [('Run again', 'play_arrow', True,
                           lambda: running.run_report(state))])
        elif current_result(state) is not None:
            made = current_result(state)
            if _file_gone(made):
                _status_card('empty', 'history',
                             'The file from this run has been cleared away',
                             'Files are kept for a while and then removed '
                             'from the server. Run it again for a new one.',
                             [('Run again', 'play_arrow', True,
                               lambda: running.run_report(state))])
            else:
                _status_done(state, made)


def _status_card(kind: str, icon: str, big: str, small: str, buttons,
                 extra: Optional[Callable] = None):
    with ui.element('section').classes(f'rp-card rp-status {kind}') \
            .props('aria-live=polite'):
        with ui.element('div').classes('rp-status-icon'):
            if kind == 'busy':
                ui.spinner(size='16px')
            else:
                ui.icon(icon)
        with ui.element('div').classes('rp-status-text'):
            ui.html(f'<div class="rp-status-big">{escape(big)}</div>'
                    f'<div class="rp-status-small">{escape(small)}</div>')
            if extra:
                extra()
        for label, icon_name, primary, on_click in buttons:
            ui.button(label, icon=icon_name, on_click=on_click) \
                .props('flat no-caps dense' if not primary
                       else 'unelevated no-caps dense') \
                .classes('rp-small-btn' if primary else 'rp-quiet-btn')


def _status_running(state: Dict):
    job = job_manager.get_job(state['job'])
    progress = job.progress if job else None
    what = (progress.message if progress and progress.message
            else 'Starting')
    count = (f'{progress.current} of {progress.total}'
             if progress and progress.total > 1 else '')
    rigs = ', then '.join(running.chosen_rigs(state)) or 'the chosen rigs'

    def bar():
        if progress and progress.total > 1:
            ui.linear_progress(value=progress.current / progress.total,
                               show_value=False, size='3px') \
                .classes('rp-progress')

    _status_card('busy', '', f'{what}{" · " + count if count else ""}',
                 f'{rigs}. You can leave this page; the file waits here.',
                 [('Cancel', 'close', False, lambda: running.cancel(state))],
                 extra=bar)


def _status_done(state: Dict, made: Dict):
    rigs = made.get('rigs') or []
    on = rigs[0] if len(rigs) == 1 else f'{len(rigs)} rigs'
    at = made.get('at')
    when = f'Run today at {at:%H:%M}' if isinstance(at, datetime) \
        and at.date() == date.today() else \
        (f'Run {at:%d %b at %H:%M}' if isinstance(at, datetime) else 'Run')
    reads = made.get('reads', 0)
    bits = [when, f'{reads} read{"" if reads == 1 else "s"} from Merit']
    report = state['chosen']
    row = wording.ONE_ROW.get(report.spine, report.spine)
    for source, gaps in (made.get('gaps') or {}).items():
        link = report.link(source)
        if not gaps or link is None:
            continue
        thing = wording.ATTACHED.get(source, 'record')
        which = ' matching' if link.where else ''
        bits.append(f'{wording.counted(gaps, row)} with no'
                    f'{which} {thing}')
    if not made['rows']:
        conditions = [wording.rules(report.where, report.spine)] \
            if report.where else []
        conditions += [wording.rules(link.where, link.source)
                       for link in report.links
                       if link.where and link.required]
        why = (f'Nothing there matches: {"; ".join(conditions)}. Try '
               f'another rig, or loosen a condition.' if conditions else
               'Merit holds nothing of this kind on these rigs.')
        _status_card('empty', 'search_off', f'No rows on {on}', why,
                     [('Edit conditions', 'tune', False,
                       lambda: builder.edit_again(state))])
        return
    many = made['rows']
    _status_card('ok', 'check_circle',
                 f'{many:,} row{"" if many == 1 else "s"} from {on}',
                 ' · '.join(bits),
                 [('Run again', 'refresh', False,
                   lambda: running.run_report(state)),
                  ('Download .xlsx', 'download', True,
                   lambda: _download(state, made))])


def _file_gone(made: Dict) -> bool:
    """Whether the run's workbook is no longer on the server's disk."""
    return not made.get('path') or not Path(made['path']).is_file()


def _download(state: Dict, made: Dict):
    """
    The run's workbook, read from where the run wrote it. The sweep that
    keeps the server's disk from filling may have taken it since.
    """
    if _file_gone(made):
        ui.notify('The file from this run has been cleared away. Run the '
                  'report again for a new one.', type='warning')
        draw(state)
        return
    ui.download(Path(made['path']), made['name'])
