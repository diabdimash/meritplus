"""
Filing data books against the joints they belong to.

The page is three questions in the order they have to be answered: which rig,
which files, and then a table of what each file was matched to before any of it
is sent. It follows the COS generator's shape because it is the same job in a
different document, and two tools that do the same thing differently are two
things to learn.

The matching is the interesting part and lives in identify.py: data books
arrive named however whoever compiled them named them, so nothing here reads a
filename for a pattern. It looks for the joints Merit says are on the chosen
rig, in the name and then inside the document.
"""

import asyncio
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from nicegui import app, events, ui

from config.settings import settings
from core import files, session, sites
from core.api_client import MeritAPIClient
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from features.databook import identify, tour
from features.databook.uploader import (DATA_BOOK_TYPES,
                                        DEFAULT_DATA_BOOK_TYPE,
                                        DataBookUploader)
from ui.controls import group, hint, row, section, step_html
from ui.layout import app_shell, require_sign_in

#: This tool's accent. features/registry.py reads it from here for the
#: tool's card and sidebar entry, so the page and its card cannot disagree.
ACCENT = '#9c6329'

#: What this page's jobs are tagged with, so its list is its own work.
KIND = 'databook'

#: The table's columns, as a shared grid track list so the header and every row
#: line up without either knowing the other's widths.
SHEET_COLS = '28px minmax(0, 2.2fr) minmax(0, 1.4fr) minmax(0, 1.6fr) 92px 30px'


#: Where the person filing is remembered, as on the COS page.
ISSUED_BY_KEY = 'databook_issued_by'

#: And which kind of data book these are, which is the same answer most days.
DOC_TYPE_KEY = 'databook_document_type'

#: What a data book can arrive as. A zip because a rig's worth of them usually
#: arrives as one.
ACCEPTED = '.pdf,.zip'


def create_databook_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Databook Uploader',
              'Data books, filed against the joints they belong to',
              tour=tour.STEPS)

    state = {
        'rows': [],          # one per file: path, name, match, status
        'selected': set(),
        'joints': [],        # identify.Joint, for the chosen rig
        'busy': None,
        'message': '',
        'tone': 'neutral',
        'owner': session.current().id,
    }

    with ui.column().classes('w-full gap-4 page-width'):
        panels = _build(state)

    state['_panels'] = panels
    _render_table(state)
    _render_actions(state, panels)
    ui.timer(1.0, lambda: _tick(state, panels))


def _build(state: dict) -> dict:
    panels = {}
    steps = state['steps'] = {}
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('panel-body'):
            steps['rig'] = section('Which rig', 1)
            with group():
                _rig_fields(state)

            steps['files'] = section('The data books', 2)
            with group():
                _file_fields(state)

    panels['table'] = _table_panel(state)
    panels['actions'] = ui.element('div').classes('w-full')
    panels['results'] = _results_panel(state)
    return panels


# ------------------------------------------------------------- the rig

def _rig_fields(state: dict):
    with row('Rig') as here:
        here.props('data-tour=db-rig')
        state['site'] = ui.select(options=sites.options(), with_input=True) \
            .props('outlined dense hide-bottom-space use-input options-dense') \
            .classes('w-full')
        state['site'].on_value_change(lambda _: _site_chosen(state))
        state['site_note'] = hint(
            'The data books are filed against the joints on this rig')


def _site_chosen(state: dict):
    """
    Read the rig's joints, which is what every file is then matched against.

    Done on choosing rather than on filing, because the whole point is to show
    what each file was matched to before any of it is sent.
    """
    site_id = state['site'].value
    if not site_id:
        return
    state['joints'] = []
    state['site_note'].text = 'Reading the joints on that rig from Merit...'
    asyncio.create_task(_load_joints(state, site_id))


async def _load_joints(state: dict, site_id: str):
    try:
        auth = session.get_auth()
        risers = await asyncio.to_thread(
            lambda: MeritAPIClient(auth).risers_on_site(site_id))
        state['joints'] = identify.joints_from(risers)
        state['site_note'].text = (
            f'{len(state["joints"])} joints on that rig. A file is matched to '
            f'one of them by what it names, not by how it is named.')
        if state['rows']:
            _match_all(state)
    except Exception as exc:
        logger.error(f"Could not read the joints: {exc}")
        state['site_note'].text = f'Could not read that rig from Merit: {exc}'


# ------------------------------------------------------------- the files

def _file_fields(state: dict):
    async def receive(event: events.UploadEventArguments):
        await _take_file(state, event)

    with ui.element('div').classes('drop-zone w-full'):
        ui.upload(on_upload=receive, auto_upload=True, multiple=True,
                  label='Drop the data books here, or browse') \
            .props(f'accept="{ACCEPTED}" flat bordered hide-upload-btn') \
            .classes('w-full')
    hint('PDFs, named however they came. A zip is opened and every PDF in it '
         'is taken, so a whole rig can be dropped at once.')

    with row('Filed as') as here:
        here.props('data-tour=db-type')
        try:
            remembered = str(app.storage.user.get(DOC_TYPE_KEY) or '')
        except Exception:
            remembered = ''
        state['doc_type'] = ui.select(
            options=dict(DATA_BOOK_TYPES),
            value=(remembered if remembered in DATA_BOOK_TYPES
                   else DEFAULT_DATA_BOOK_TYPE)) \
            .props('outlined dense hide-bottom-space options-dense') \
            .classes('w-full')
        state['doc_type'].on_value_change(lambda _: _remember_type(state))
        hint('Merit keeps the three kinds apart and counts them separately. '
             'Everything filed before this was a choice went in as '
             'Re-Manufacture, which is the particular kind rather than the '
             'ordinary one.')

    with row('Look inside') as here:
        here.props('data-tour=db-inside')
        state['read_inside'] = ui.switch(
            'Read the first pages when the name says nothing', value=True)
        hint('A file called Scan_0042 is identified from what is printed on '
             'its cover. Slower, and the only thing that works on a set that '
             'is not named after its joints.')


def _remember_type(state: dict):
    """Keep the choice: it is the same answer most days."""
    try:
        app.storage.user[DOC_TYPE_KEY] = state['doc_type'].value
    except Exception:
        pass


def _chosen_type(state: dict) -> str:
    picker = state.get('doc_type')
    value = picker.value if picker else ''
    return str(value or DEFAULT_DATA_BOOK_TYPE)


async def _take_file(state: dict, event: events.UploadEventArguments):
    """Keep one upload, expanding it first if it is a zip."""
    try:
        folder = settings.TEMP_DIR / 'databooks'
        folder.mkdir(parents=True, exist_ok=True)
        held = files.reserve_unique_path(folder, Path(event.name).name)
        held.write_bytes(event.content.read())

        added = (_expand(held, folder) if held.suffix.lower() == '.zip'
                 else [(held, Path(event.name).name)])
        if not added:
            _say(state, f'{event.name} holds no PDFs', 'caution')
            return

        for path, called in added:
            state['rows'].append({
                'path': path,
                # What it was called when it arrived, not the unique name it
                # was held under. Merit records this as the document number,
                # and a second upload of Scan_0042.pdf being filed as
                # Scan_0042_1 would put a name nobody chose on the record.
                'name': called,
                'match': identify.Match(),
                'status': 'ready',
                'outcome': '',
            })
            state['selected'].add(len(state['rows']) - 1)

        _match_all(state)
        if len(added) == 1 and added[0][1] == Path(event.name).name:
            _say(state, f'{event.name} added', 'positive')
        else:
            many = '' if len(added) == 1 else 's'
            _say(state, f'{len(added)} data book{many} from {event.name}',
                 'positive')
    except Exception as exc:
        logger.error(f"Could not take {event.name}: {exc}")
        _say(state, f'Could not read {event.name}: {exc}', 'critical')


def _expand(archive: Path, folder: Path) -> List[tuple]:
    """
    Every PDF in a zip, written out flat.

    Written flat on purpose: the folders inside are whoever compiled it's
    filing and nothing here depends on them. Each file is held under a unique
    name, so two folders each holding "Data Book.pdf" stay two files.
    """
    taken = []
    try:
        with zipfile.ZipFile(archive) as bundle:
            for entry in bundle.infolist():
                if entry.is_dir():
                    continue
                inside = entry.filename.replace('\\', '/').lstrip('/')
                name = Path(inside).name
                if not name.lower().endswith('.pdf') or name.startswith('.'):
                    continue
                out = files.reserve_unique_path(folder, name)
                out.write_bytes(bundle.read(entry))
                # Kept by its path inside the zip, not just its name. Two
                # folders each holding "Data Book.pdf" are otherwise two rows
                # reading the same thing with nothing to tell them apart.
                taken.append((out, inside))
    except zipfile.BadZipFile:
        logger.error(f"{archive.name} is not a readable zip")
    finally:
        archive.unlink(missing_ok=True)
    return taken


# ------------------------------------------------------------- matching

def _match_all(state: dict, only: Optional[List[int]] = None):
    """Work out which joint each file is about, on a worker thread."""
    if not state['joints']:
        _render_table(state)
        _render_actions(state, state.get('_panels', {}))
        return
    indices = only if only is not None else list(range(len(state['rows'])))
    if not indices:
        return
    state['busy'] = f'Matching {len(indices)} files to joints'
    asyncio.create_task(_run_match(state, indices))


async def _run_match(state: dict, indices: List[int]):
    read_inside = bool(state['read_inside'].value)
    joints = state['joints']

    def work():
        found = {}
        for position, index in enumerate(indices, start=1):
            if index >= len(state['rows']):
                continue
            entry = state['rows'][index]
            state['busy'] = (f'Matching {position} of {len(indices)}: '
                             f'{entry["name"]}')
            found[index] = identify.identify(
                entry['name'], joints, path=entry['path'],
                read_inside=read_inside)
        return found

    try:
        found = await asyncio.to_thread(work)
        for index, match in found.items():
            if index < len(state['rows']):
                state['rows'][index]['match'] = match
        _say(state, _matched_summary(state),
             'positive' if _all_matched(state) else 'caution')
    except Exception as exc:
        logger.error(f"Matching failed: {exc}")
        _say(state, f'Could not match those files: {exc}', 'critical')
    finally:
        state['busy'] = None
    _render_table(state)
    _render_actions(state, state.get('_panels', {}))


def _matched_summary(state: dict) -> str:
    rows = state['rows']
    matched = sum(1 for entry in rows if entry['match'].state == 'matched')
    text = f'{matched} of {len(rows)} matched to a joint'
    short = len(rows) - matched
    if short:
        text += f', {short} still {"needs" if short == 1 else "need"} one'
    clashes = identify.duplicates({entry['name']: entry['match']
                                   for entry in rows})
    if clashes:
        text += (f'. {len(clashes)} joint' + ('' if len(clashes) == 1 else 's')
                 + ' has more than one file')
    return text


def _all_matched(state: dict) -> bool:
    return bool(state['rows']) and all(
        entry['match'].state == 'matched' for entry in state['rows'])


def _clashing(state: dict) -> Dict[str, List[str]]:
    return identify.duplicates({entry['name']: entry['match']
                                for entry in state['rows']})


# ------------------------------------------------------------- the table

def _table_panel(state: dict) -> dict:
    # For the tour, which draws an example list in here until files arrive.
    with ui.element('div').classes('panel w-full').props('data-tour=db-books'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Data books').classes('panel-header') \
                .style('padding: 0; border: none;')
            counts = ui.label().style('font-size: 0.76rem; color: var(--text-muted);')
        body = ui.column().classes('w-full gap-0 sheet-body') \
            .style(f'--sheet-cols: {SHEET_COLS};')
    return {'counts': counts, 'body': body}


def _counts_text(state: dict) -> str:
    rows, chosen = state['rows'], _chosen(state)
    what = 'file' if len(rows) == 1 else 'files'
    text = (f'{len(rows)} {what}' if len(chosen) == len(rows)
            else f'{len(chosen)} of {len(rows)} selected')
    short = sum(1 for entry in rows if entry['match'].state != 'matched')
    if short:
        text += f', {short} without a joint'
    return text


def _render_table(state: dict):
    table = state.get('_panels', {}).get('table')
    if not table:
        return
    body = table['body']
    body.clear()
    table['counts'].text = _counts_text(state)

    # What the tour's "Check each match" lights: the list, once it has files.
    if state['rows']:
        body.props('data-tour=db-sheet')
    else:
        body.props(remove='data-tour')

    if not state['rows']:
        with body:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('picture_as_pdf').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('No data books yet. Drop some in above.') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
        return

    clashes = _clashing(state)
    claimed = {name for names in clashes.values() for name in names}

    with body:
        with ui.element('div').classes('sheet-head'):
            everything = ui.checkbox(
                value=len(state['selected']) == len(state['rows'])).props('dense')
            everything.on_value_change(lambda e: _select_all(state, e.value))
            for title in ('File', 'Joint', 'How it was matched', 'Status'):
                ui.label(title)
            ui.label()

        for index, entry in enumerate(state['rows']):
            _table_row(state, index, entry, entry['name'] in claimed)


def _table_row(state: dict, index: int, entry: dict, clashes: bool):
    match = entry['match']
    with ui.element('div').classes('sheet-row'):
        ticked = ui.checkbox(value=index in state['selected']).props('dense')
        ticked.on_value_change(
            lambda event, i=index: _toggle_row(state, i, event.value))

        with ui.column().classes('gap-0 min-w-0'):
            ui.label(entry['name']).classes('sheet-text').style(
                'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;')
            if clashes:
                ui.label('another file matched this joint too').style(
                    'font-size: 0.7rem; color: var(--caution);')

        _joint_cell(state, index, entry)

        tone = {'matched': 'var(--text-muted)',
                'ambiguous': 'var(--caution)',
                'unidentified': 'var(--text-faint)'}[match.state]
        ui.label(match.why).classes('sheet-text').style(
            f'color: {tone}; font-size: 0.75rem; overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')

        _status_cell(entry)

        ui.button(icon='close', on_click=lambda i=index: _remove_row(state, i)) \
            .props('flat dense size=sm').style('color: var(--text-faint);')


def _joint_cell(state: dict, index: int, entry: dict):
    """
    Which joint this file goes against, and a way to say so when nothing did.

    Every joint on the rig is offered rather than only the unmatched ones: a
    match can be wrong as well as missing, and correcting one should not mean
    removing the file and adding it again.
    """
    match = entry['match']
    options = {joint.riser_id: _joint_label(joint) for joint in state['joints']}
    if not options:
        ui.label('choose a rig first').classes('sheet-text') \
            .style('color: var(--text-faint); font-size: 0.75rem;')
        return

    picker = ui.select(options=options, with_input=True,
                       value=match.joint.riser_id if match.joint else None) \
        .props('outlined dense hide-bottom-space use-input options-dense') \
        .classes('sheet-cell w-full')
    picker.on_value_change(
        lambda event, i=index: _joint_picked(state, i, event.value))


def _joint_label(joint) -> str:
    if joint.joint_number and joint.serial:
        return f'{joint.joint_number}  ·  {joint.serial}'
    return joint.label


def _joint_picked(state: dict, index: int, riser_id):
    if index >= len(state['rows']) or not riser_id:
        return
    entry = state['rows'][index]
    # Nothing to do only when the joint is already the accepted answer. A
    # file naming several joints shows the first in the box, and choosing
    # that one is how somebody says "this one": skipped, it stayed unaccepted.
    if (entry['match'].state == 'matched'
            and entry['match'].joint.riser_id == riser_id):
        return
    joint = next((j for j in state['joints'] if j.riser_id == riser_id), None)
    if not joint:
        return
    entry['match'] = identify.Match(joint=joint, identifier=joint.label,
                                    where='what you chose')
    _render_table(state)
    _render_actions(state, state.get('_panels', {}))


def _status_cell(entry: dict):
    status = entry['status']
    if status == 'filed':
        with ui.row().classes('items-center gap-1 no-wrap'):
            ui.icon('check_circle').classes('text-sm') \
                .style('color: var(--positive);')
            ui.label('Filed').style('font-size: 0.75rem; color: var(--positive);')
    elif status == 'refused':
        ui.label(entry['outcome'] or 'Refused').classes('sheet-text').style(
            'color: var(--danger); font-size: 0.75rem; overflow: hidden;'
            'text-overflow: ellipsis; white-space: nowrap;')
    elif status == 'filing':
        ui.spinner(size='sm')
    else:
        ui.label('Ready' if entry['match'].state == 'matched' else '-') \
            .style('font-size: 0.75rem; color: var(--text-faint);')


def _chosen(state: dict) -> List[int]:
    return sorted(i for i in state['selected'] if i < len(state['rows']))


def _select_all(state: dict, wanted: bool):
    state['selected'] = set(range(len(state['rows']))) if wanted else set()
    _render_table(state)
    _render_actions(state, state.get('_panels', {}))


def _toggle_row(state: dict, index: int, wanted: bool):
    if wanted:
        state['selected'].add(index)
    else:
        state['selected'].discard(index)
    table = state.get('_panels', {}).get('table')
    if table:
        table['counts'].text = _counts_text(state)
    _render_actions(state, state.get('_panels', {}))


def _remove_row(state: dict, index: int):
    if not 0 <= index < len(state['rows']):
        return
    state['rows'].pop(index)
    state['selected'] = {position - (1 if position > index else 0)
                         for position in state['selected'] if position != index}
    _render_table(state)
    _render_actions(state, state.get('_panels', {}))


def _clear(state: dict):
    state['rows'].clear()
    state['selected'].clear()
    _render_table(state)
    _render_actions(state, state.get('_panels', {}))


# ------------------------------------------------------------- actions

def _render_actions(state: dict, panels: dict):
    holder = panels.get('actions')
    if not holder:
        return
    holder.clear()

    chosen = _chosen(state)
    ready = [i for i in chosen if state['rows'][i]['match'].state == 'matched'
             and state['rows'][i]['status'] != 'filed']

    with holder:
        with ui.element('div').classes('panel w-full') \
                .props('data-tour=db-actions'):
            with ui.element('div').classes('panel-body'):
                section('Check and file', 3, _filed_everything(state))
                if state['busy']:
                    _busy_line(state['busy'])
                else:
                    if state['message']:
                        _message_line(state)
                    with ui.row().classes('w-full items-center gap-2 no-wrap') \
                            .style('margin-top: 10px;'):
                        _action('Match again', 'search',
                                lambda: _match_all(state), bool(state['rows']),
                                'Look for the joints again, reading inside if '
                                'that is turned on')
                        _action('Clear', 'clear_all', lambda: _clear(state),
                                bool(state['rows']), 'Take every file off the list')
                        ui.element('div').style('flex: 1;')
                        _primary(f'File {len(ready)} in Merit' if ready
                                 else 'File in Merit', 'cloud_upload',
                                 lambda: _file_them(state, panels), bool(ready)) \
                            .props('data-tour=db-file')


def _busy_line(what: str):
    with ui.row().classes('w-full items-center gap-3 no-wrap busy') \
            .style('margin-top: 8px;'):
        ui.spinner(size='sm').style(f'color: {ACCENT};')
        ui.label(what).style('font-size: 0.83rem; color: var(--text-muted);')


def _message_line(state: dict):
    icons = {'neutral': 'info', 'positive': 'check_circle',
             'caution': 'error_outline', 'critical': 'cancel'}
    colours = {'neutral': 'var(--text-muted)', 'positive': 'var(--positive)',
               'caution': 'var(--caution)', 'critical': 'var(--danger)'}
    tone = state['tone']
    with ui.row().classes('w-full items-center gap-2 no-wrap'):
        ui.icon(icons[tone]).classes('text-base').style(f'color: {colours[tone]};')
        ui.label(state['message']).style(
            f'font-size: 0.82rem; color: {colours[tone]};')


def _action(label, icon, on_click, enabled: bool, tip: str = ''):
    button = ui.button(label, on_click=on_click).props('flat no-caps dense') \
        .style(f'color: {ACCENT}; height: 34px; padding: 0 10px;')
    button.set_enabled(enabled)
    if tip:
        button.tooltip(tip)
    return button


def _primary(label, icon, on_click, enabled: bool):
    button = ui.button(label, icon=icon, on_click=on_click) \
        .props('unelevated no-caps') \
        .style(f'background: {ACCENT}; height: 34px; padding: 0 16px;')
    button.set_enabled(enabled)
    return button


def _say(state: dict, message: str, tone: str = 'neutral'):
    state['message'] = message
    state['tone'] = tone
    _render_actions(state, state.get('_panels', {}))


# ------------------------------------------------------------- filing

def _file_them(state: dict, panels: dict):
    site_id = state['site'].value
    if not site_id:
        _say(state, 'Choose the rig first', 'caution')
        return

    ready = [i for i in _chosen(state)
             if state['rows'][i]['match'].state == 'matched'
             and state['rows'][i]['status'] != 'filed']
    if not ready:
        _say(state, 'Nothing selected that has a joint', 'caution')
        return

    clashes = _clashing(state)
    if clashes:
        named = ', '.join(sorted(n for names in clashes.values() for n in names))
        _say(state, f'Two files claim the same joint ({named}). Remove one or '
                    f'change what it is matched to before filing.', 'caution')
        return

    def go(issued_by):
        state['busy'] = f'Filing {len(ready)} data books in Merit'
        _render_actions(state, panels)
        asyncio.create_task(_run_filing(
            state=state, panels=panels, indices=ready, site_id=site_id,
            issued_by=issued_by, auth=session.get_auth(),
            owner=state['owner'], attachment_type=_chosen_type(state)))

    _who_is_filing(state, len(ready), go)


def _who_is_filing(state: dict, count: int, on_confirm):
    """
    Merit records who filed a data book, and it used to record a colleague.

    Asked once and remembered, as on the COS page, because it is the same
    person filing every time and a field they never see is a field that says
    somebody else's name.
    """
    previous = state.pop('_who_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    try:
        remembered = str(app.storage.user.get(ISSUED_BY_KEY) or '')
    except Exception:
        remembered = ''

    with ui.dialog() as dialog, ui.card().classes('p-0') \
            .style('width: 460px; max-width: 94vw;'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap') \
                    .style('padding: 16px 22px 14px;'
                           'border-bottom: 1px solid var(--border);'):
                ui.label(f'Filing {count} data book'
                         + ('' if count == 1 else 's')).style(
                    'font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close) \
                    .props('flat dense size=sm').style('color: var(--text-faint);')

            with ui.column().classes('w-full gap-0') \
                    .style('padding: 6px 22px 10px;'):
                with row('Filed as'):
                    ui.label(DATA_BOOK_TYPES.get(_chosen_type(state),
                                                 'Data book')) \
                        .style('font-size: 0.85rem;')
                    hint('Change it in step 2 if that is not right')

                with row('Issued by'):
                    who = ui.input(value=remembered,
                                   placeholder='The name Merit records '
                                               'against these') \
                        .props('outlined dense hide-bottom-space').classes('w-full')

            with ui.row().classes('w-full items-center justify-end gap-2') \
                    .style('padding: 14px 22px 16px;'
                           'border-top: 1px solid var(--border);'):
                note = ui.label().style('font-size: 0.76rem; color: var(--danger);'
                                        'margin-right: auto;')
                ui.button('Cancel', on_click=dialog.close) \
                    .props('flat no-caps dense').style('color: var(--text-muted);')

                def confirm():
                    name = (who.value or '').strip()
                    if not name:
                        note.text = 'Say who is filing these'
                        return
                    try:
                        app.storage.user[ISSUED_BY_KEY] = name
                    except Exception:
                        pass
                    dialog.close()
                    on_confirm(name)

                ui.button(f'File {count} in Merit', icon='cloud_upload',
                          on_click=confirm).props('unelevated no-caps dense') \
                    .style(f'background: {ACCENT}; padding: 0 18px; height: 32px;')

    state['_who_dialog'] = dialog
    dialog.open()


async def _run_filing(state, panels, indices, site_id, issued_by, auth, owner,
                      attachment_type=DEFAULT_DATA_BOOK_TYPE):
    job = job_manager.create_job(f'{len(indices)} data books to Merit',
                                 owner=owner, kind=KIND)

    def work(current_job, *_):
        uploader = DataBookUploader(auth)
        filed, refused = 0, 0
        for position, index in enumerate(indices, start=1):
            entry = state['rows'][index]
            current_job.progress.update(position, len(indices), entry['name'])
            entry['status'] = 'filing'

            joint = entry['match'].joint
            sent, why = uploader.create_data_book(
                riser_id=joint.riser_id, site_id=site_id,
                file_path=str(entry['path']),
                # The file's own name, without any folders it came in
                # under: those are whoever compiled the zip's filing.
                document_number=Path(entry['name']).name.rsplit('.', 1)[0],
                issued_by=issued_by, attachment_type=attachment_type)

            entry['status'] = 'filed' if sent else 'refused'
            entry['outcome'] = '' if sent else why
            filed += 1 if sent else 0
            refused += 0 if sent else 1

        current_job.record('Filed', filed)
        if refused:
            current_job.record('Refused', refused)
        return f'{filed} filed, {refused} refused' if refused else f'{filed} filed'

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Filing failed: {exc}")
        state['busy'] = None
        _say(state, f'Filing failed: {exc}', 'critical')
    _render_table(state)
    _render_actions(state, panels)


# ------------------------------------------------------------- results

def _results_panel(state: dict) -> dict:
    with ui.element('div').classes('panel w-full').props('data-tour=db-runs'):
        ui.label('Runs').classes('panel-header')
        body = ui.column().classes('w-full gap-0')
    return {'body': body}


def _render_results(state: dict):
    body = state.get('_panels', {}).get('results', {}).get('body')
    if body is None:
        return
    body.clear()
    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    with body:
        if not jobs:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('history').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('Nothing filed yet') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
            return
        for first, job in enumerate(jobs):
            _result_row(job, first == 0)


def _result_row(job, first: bool):
    if not first:
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')
    with ui.row().classes('w-full items-center gap-3 no-wrap') \
            .style('padding: 12px 18px;'):
        icon, colour = {
            JobStatus.RUNNING: ('sync', ACCENT),
            JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
            JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
            JobStatus.FAILED: ('cancel', 'var(--danger)'),
        }.get(job.status, ('help_outline', 'var(--text-faint)'))
        ui.icon(icon).classes('text-lg').style(f'color: {colour};')
        with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
            ui.label(job.name).style('font-size: 0.85rem; font-weight: 540;')
            detail = job.error if job.status == JobStatus.FAILED else (
                job.result or job.progress.message or '')
            if detail:
                ui.label(str(detail)).style(
                    'font-size: 0.75rem; color: var(--text-muted);')
        for label, count in (job.breakdowns or {}).items():
            ui.label(f'{count} {label}').style(
                'font-size: 0.75rem; color: var(--text-muted);')


#: The bands that carry a number, and what counts as having answered each.
#: Band three is not here: it is redrawn from scratch every time the actions
#: are, so it works out its own number as it goes.
STEPS = (
    ('rig', 1, lambda state: bool(state['site'].value)),
    ('files', 2, lambda state: bool(state['rows'])),
)


def _draw_steps(state: dict):
    """
    Fill in each band's number once that band has been answered.

    Written into the element the build kept rather than into the heading:
    these two are drawn once and never again, so a heading drawn with a
    number in it stays as drawn however far somebody gets.
    """
    for key, number, answered in STEPS:
        spot = state.get('steps', {}).get(key)
        if spot is not None:
            spot.content = step_html(number, answered(state))


def _filed_everything(state: dict) -> bool:
    """Band three is answered when every file on the list is in Merit."""
    return bool(state['rows']) and all(
        entry['status'] == 'filed' for entry in state['rows'])


def _tick(state: dict, panels: dict):
    """Follow whatever is running, as the COS page does."""
    # Before the signature check below, which returns early whenever no job
    # has moved -- and choosing a rig or dropping a file is not a job.
    _draw_steps(state)
    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    signature = (state.get('busy'),
                 tuple((job.id, job.status, job.progress.current,
                        job.progress.message) for job in jobs))
    if signature == state.get('_seen'):
        return
    state['_seen'] = signature
    _render_results(state)

    running = [job for job in jobs
               if job.status in (JobStatus.QUEUED, JobStatus.RUNNING)]
    if running:
        state['busy'] = running[0].progress.message or running[0].name
        _render_actions(state, panels)
        return

    if state['busy'] and not state['busy'].startswith('Matching'):
        state['busy'] = None
        _render_table(state)
        latest = jobs[0] if jobs else None
        if latest and latest.status == JobStatus.FAILED:
            _say(state, latest.error or 'That run failed', 'critical')
        elif latest:
            _say(state, str(latest.result or 'Done'), 'positive')
    elif state['busy']:
        _render_actions(state, panels)
