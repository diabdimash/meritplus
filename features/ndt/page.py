"""
The NDT file loader: a campaign's scans, sorted onto the joints they belong to.

An NDT campaign comes back as several hundred files with no usable folder
structure and no two inspectors naming things the same way. What somebody needs
from that pile is one answer, which joints are finished, and then for the
finished ones to reach Merit without being dragged there by hand.

The page is built around that, in the order the work happens:

    1  which rig      so there is a roster to match against
    2  the files      dropped in, however they are organised
    3  what they are  every joint, tube by tube, with the filenames written out

The third part is a table rather than a summary because at sixty joints and
eight hundred files a summary answers nothing. The question is which files
landed on which joint, and a gap in a column is the thing being looked for, so
every tube gets a row whether or not there is a file for it.

Anything the parser got wrong can be corrected, and the correction changes the
counts. Corrections are decisions kept in an Edits and applied on a fresh read
of the filenames, never written over the parse, so one can be undone and a bad
one costs nothing.

The parts that decide anything are not here. Reading a filename is in
naming.py, laying the pile out is in gather.py, placing it on the rig is in
match.py and the corrections are in edits.py, all four pure and none importing
NiceGUI. This module draws the answer and takes the instructions.
"""

import asyncio
from types import SimpleNamespace
from typing import Dict, List

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import (dropzone, gather, layout, match, naming,
                          report)
from features.ndt import edits as corrections
from ui.controls import group, hint, row, section
from ui.layout import app_shell, require_sign_in


def create_ndt_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('NDT File Loader',
              'Scans sorted onto the joints they belong to, and filed')

    # The work is held on the browser's session rather than in this closure,
    # so a reconnect finds it again. A NiceGUI page that loses its socket is
    # rebuilt from scratch, and eight hundred filenames and an afternoon of
    # corrections are not something to lose to one dropped connection.
    mine = session.current()
    state = mine.notes.get('ndt')
    if state is None:
        state = mine.notes['ndt'] = {
            'filenames': [],  # every path dropped in, in the order it arrived
            'risers': [],     # the chosen rig's roster, from Merit
            'edits': corrections.Edits(),
            'plan': layout.Plan(),
            'again': 0,       # duplicates ignored on the last drop
            'view': 'lines',  # which table is showing
            'hide_done': False,
            'owner': mine.id,
        }
    # Never carried across: these are rebuilt from the filenames every draw,
    # and holding them would keep a page's worth of objects alive for nothing.
    state['gathering'] = None
    state['survey'] = None
    state['matches'] = []
    state['asides'] = []

    ui.add_head_html(report.CSS)
    dropzone.wire(lambda names: _take(state, names))
    _fix_wiring(state)

    with ui.column().classes('w-full gap-4 page-width'):
        with ui.element('div').classes('panel w-full'):
            with ui.element('div').classes('panel-body'):
                section('1  WHICH RIG')
                with group():
                    _rig_fields(state)

                section('2  THE FILES')
                with group():
                    _file_fields(state)

        state['setup'] = ui.element('div').classes('w-full')
        state['answer'] = ui.element('div').classes('w-full')

    # Whatever was read before the reload is still here; put it back on screen.
    _rematch(state) if state['filenames'] else _draw(state)


# ------------------------------------------------------------------ the rig

def _rig_fields(state: dict):
    with row('Rig'):
        state['site'] = ui.select(options=sites.options(), with_input=True) \
            .props('outlined dense hide-bottom-space use-input options-dense') \
            .classes('w-full')
        state['site'].on_value_change(lambda _: _site_chosen(state))
        state['site_note'] = hint(
            'Files are matched against the joints on this rig, which is what '
            'settles a joint number somebody mistyped')


def _site_chosen(state: dict):
    site_id = state['site'].value
    if not site_id:
        return
    state['risers'] = []
    state['site_note'].text = 'Reading the joints on that rig from Merit...'
    asyncio.create_task(_load_roster(state, site_id))


async def _load_roster(state: dict, site_id: str):
    try:
        auth = session.get_auth()
        rows = await asyncio.to_thread(
            lambda: MeritAPIClient(auth).risers_on_site(site_id))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not read the joints: {exc}")
        state['site_note'].text = f'Could not read that rig from Merit: {exc}'
        return
    state['risers'] = rows or []
    state['site_note'].text = (
        f'{len(state["risers"])} joints on that rig'
        if state['risers'] else 'Merit returned no joints for that rig')
    _rematch(state)


# ---------------------------------------------------------------- the files

def _file_fields(state: dict):
    """
    The drop target, and what has been dropped on it so far.

    No upload widget. Nothing here needs a byte of a .scn file, so asking the
    browser for the names and stopping there is both the honest thing and the
    fast one. It is also the only thing that works: a file input cannot take a
    folder, which is why dropping one on the old uploader did nothing at all.
    """
    dropzone.draw()
    with ui.element('div').classes('w-full').style(
            'display: flex; align-items: baseline; gap: 12px; '
            'margin-top: 10px;'):
        state['file_note'] = hint('Nothing dropped in yet')
        ui.button('Start again', on_click=lambda: _forget(state)) \
            .props('flat dense no-caps')


def _take(state: dict, names: List[str]) -> None:
    """
    Add what was just dropped to what is already there.

    A campaign often arrives in several drops, so they accumulate. The same
    filename twice is the same evidence twice, and counting it twice would put
    a second scan against a tube that only had one, so duplicates are dropped
    and said out loud rather than silently.
    """
    already = set(state['filenames'])
    fresh = [n for n in names if n not in already]
    state['again'] = len(names) - len(fresh)
    state['filenames'].extend(fresh)
    _rematch(state)


def _forget(state: dict):
    state['filenames'] = []
    state['edits'] = corrections.Edits()
    _rematch(state)


# ------------------------------------------------------------ what to scan

def _setup(state: dict):
    """
    What was found in the drop, and which part of it is the campaign.

    Shown rather than asked. Describing a folder layout in the abstract is
    hard and answering "which of these is the campaign" is easy, so this
    counts what arrived and offers it: these are the folders at the top with
    this many files under each, and this is the depth whose names look like
    joints. Everything is a default that can be overruled, and nothing here
    reads a filename.
    """
    found = state.get('survey')
    if found is None or not found.files:
        return
    plan = state['plan']

    with ui.element('div').classes('panel w-full'):
        ui.label('3  WHAT TO SCAN').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            if len(found.roots) > 1:
                _roots(state, found, plan)
            _depth(state, found, plan)


def _roots(state: dict, found, plan):
    """
    The folders at the top of the drop, with what is under each.

    Only drawn when there is more than one, because ticking the single folder
    somebody just dropped is a question with one answer.
    """
    hint('More than one folder was dropped. Untick anything that is not part '
         'of this campaign.')
    with ui.element('div').style('display: flex; gap: 18px; flex-wrap: wrap;'):
        for name, count in sorted(found.roots.items(),
                                  key=lambda kv: -kv[1]):
            shown = name or '(loose files)'
            ui.checkbox(f'{shown}  ·  {count}',
                        value=name not in plan.skip,
                        on_change=lambda e, n=name: _skip(state, n, e.value))                 .props('dense')


def _skip(state: dict, name: str, wanted: bool):
    if wanted:
        state['plan'].skip.discard(name)
    else:
        state['plan'].skip.add(name)
    _rematch(state)


def _depth(state: dict, found, plan):
    """
    Which folder level names the joints, when the filenames do not.

    The levels are listed with what is actually in them, so the answer is a
    recognition rather than a description. Auto is the nearest folder that
    looks like a joint, which is what happens with no plan at all and is
    right most of the time; the point of the list is the times it is not.
    """
    options = {'auto': 'Work it out per file'}
    for level in found.levels:
        options[str(level.depth)] = (
            f'Level {level.depth + 1}: {level.sample}')
    options['-1'] = 'Never: the filename or nothing'

    value = ('auto' if plan.joint_depth is None else str(plan.joint_depth))
    with row('Joint named on'):
        ui.select(options=options, value=value,
                  on_change=lambda e: _set_depth(state, e.value))             .props('outlined dense options-dense hide-bottom-space')             .classes('w-full')
        guess = found.joint_depth
        hint('Only used when a filename cannot say which joint it is. '
             + (f'Level {guess + 1} looks like the joints: '
                f'{found.levels[guess].count} folders, one per joint.'
                if guess is not None else
                'No level here looks like one folder per joint.'))


def _set_depth(state: dict, value):
    state['plan'].joint_depth = None if value == 'auto' else int(value)
    _rematch(state)


# ----------------------------------------------------------------- the work

def _rematch(state: dict):
    """
    Read the pile again and place it again. Cheap: it is all strings.

    Read from the filenames every time, with the corrections applied on the
    way through, rather than edited in place. That is what lets a correction
    be undone, and what lets the same folder be dropped again without losing
    the work somebody has done on it.
    """
    names = state['filenames']
    again = state.get('again') or 0
    state['file_note'].text = (
        f'{len(names)} file{"" if len(names) == 1 else "s"} read'
        + (f', {again} already seen and ignored' if again else '')
        if names else 'Nothing dropped in yet')

    fixes, plan = state['edits'], state['plan']
    state['survey'] = layout.survey(names) if names else None
    state['gathering'] = gather.gather(names, fixes, plan) if names else None
    state['matches'] = (
        match.merge(match.resolve(state['gathering'].joints,
                                  state['risers'], fixes))
        if state['gathering'] and state['risers'] else [])
    _draw(state)


def _shown(state: dict) -> List:
    """
    The joints to draw: matched where a rig is chosen, gathered otherwise.

    Before a rig is chosen there is nothing to match against, so the gathered
    joints stand in with a placed=False shape the tables can read the same way.
    Absorbed joints are left out: they hold no files, having given them to the
    joint they turned out to be.
    """
    if state['matches']:
        return state['matches']
    found = state['gathering']
    return [SimpleNamespace(joint=j, placed=False, riser=None,
                            how='no rig chosen', ambiguous=False)
            for j in (found.joints if found else []) if not j.absorbed]


def _draw(state: dict):
    setup = state.get('setup')
    if setup is not None:
        setup.clear()
        with setup:
            _setup(state)

    holder = state.get('answer')
    if holder is None:
        return
    holder.clear()
    state['asides'] = []
    with holder:
        found = state['gathering']
        if not found or not found.seen:
            return
        _headline(state, found)
        _tables(state, found)
        _unplaced(state, found)
        if found.calibrations:
            _aside_panel(state, 'Calibration runs', found.calibrations,
                         'Kept because they were in the folder. A calibration '
                         'proves the kit was working, not that a joint was '
                         'scanned, so none of these count towards a joint.')
        if found.review:
            _aside_panel(state, 'Set aside', found.review,
                         'Nothing here was thrown away. Each says why it could '
                         'not be read. Put one right and the counts above '
                         'change.')


def _headline(state: dict, found: gather.Gathering):
    """
    What is outstanding, per tube.

    Per tube rather than per joint on purpose. "Two joints unfinished" sends
    somebody to find out what is unfinished about them; "eleven kill lines
    outstanding" sends them to do eleven scans.
    """
    shown = _shown(state)
    tally = report.counts(shown, found)
    ok, out = found.accounted

    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('panel-body'):
            with ui.element('div').style(
                    'display: flex; gap: 30px; flex-wrap: wrap; '
                    'align-items: baseline;'):
                _figure(f'{tally["complete"]} of {tally["joints"]}',
                        'joints complete')
                for what in gather.OWED:
                    owed = tally['joints'] - tally[what]
                    _figure(str(tally[what]), naming.LINES[what].lower(),
                            f'{owed} owed' if owed else 'all in')
                _figure(str(tally['welds']), 'girth welds')

            # Say what was not scanned as well as what was. Otherwise the
            # page reads 451 files read and 450 of 450 accounted for, and the
            # one that is missing is unexplained -- which is exactly the kind
            # of small unexplained gap this whole panel exists to avoid.
            skipped = len(state['filenames']) - found.seen
            note = (f'{out} of {found.seen} files accounted for'
                    + (f', {skipped} in folders you left out' if skipped else '')
                    + (f', {found.dropped} left out by hand'
                       if found.dropped else '') + '.')
            if ok:
                hint(note + ' Every one is against a joint, in the '
                            'calibration list, or set aside.')
            else:
                ui.label(f'{note} {found.seen - out} went missing, which is a '
                         f'bug in this tool. Do not trust the counts above.') \
                    .classes('status status-critical')

            if state['edits']:
                _corrections_note(state)


def _corrections_note(state: dict):
    made = state['edits'].count
    with ui.element('div').style('display: flex; gap: 10px; '
                                 'align-items: baseline;'):
        hint(f'{made} correction{"" if made == 1 else "s"} applied by hand.')
        ui.button('Undo all', on_click=lambda: _undo_all(state)) \
            .props('flat dense no-caps')


def _figure(number: str, label: str, note: str = ''):
    with ui.element('div'):
        ui.label(number).style('font-size: 1.5rem; font-weight: 620; '
                               'line-height: 1.1;')
        ui.label(label).classes('text-xs').style('color: var(--text-muted);')
        if note:
            ui.label(note).classes('text-xs ndt-dim')


def _unplaced(state: dict, found: gather.Gathering):
    """
    The joints nothing on the rig answers to, and what to do about them.

    Two different things end up here and the difference matters. Some are real
    joints the roster does not have, and want a joint chosen for them. Some are
    not joints at all, invented by a name read wrongly, and want disowning.
    Only somebody who knows the campaign can tell which, so both are offered
    and neither is guessed.
    """
    lost = [m for m in _shown(state)
            if not getattr(m, 'placed', False)] if state['matches'] else []
    if not lost:
        return
    with ui.element('div').classes('panel w-full'):
        ui.label(f'Not on this rig ({len(lost)})').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            hint('Either a joint the roster does not have, which wants a joint '
                 'chosen for it, or not a joint at all. A name read wrongly '
                 'can invent one.')
            for placed in lost:
                _unplaced_row(state, placed)


def _unplaced_row(state: dict, placed):
    """
    One unplaced joint, with the choice behind a button rather than on it.

    A select of every joint on the rig is four hundred options. Drawn once per
    unplaced joint that is thousands of options in a single update, which is
    the same way the set-aside list used to break the page.
    """
    joint = placed.joint
    chosen = state['edits'].riser.get(joint.id)
    with ui.element('div').style(
            'display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; '
            'padding: 6px 0; border-bottom: 1px solid var(--border);'):
        ui.label(joint.id).classes('font-medium').style('min-width: 210px')
        ui.label(f'{joint.files} file{"" if joint.files == 1 else "s"}')             .classes('text-xs ndt-dim').style('min-width: 60px')
        ui.label(placed.how).classes('text-xs ndt-dim').style('min-width: 230px')
        if chosen:
            ui.label(_riser_choices(state).get(chosen, chosen))                 .classes('text-xs')
        ui.button('Which joint is it?',
                  on_click=lambda j=joint.id: _choose_riser(state, j))             .props('flat dense no-caps')
        ui.button('Not a joint',
                  on_click=lambda j=joint.id: _disown(state, j))             .props('flat dense no-caps')


def _choose_riser(state: dict, joint_id: str):
    """The rig's joints, in one select, in one dialog, for one joint."""
    fixes = state['edits']
    with ui.dialog() as dialog, ui.card().style('min-width: 460px'):
        ui.label(f'Which joint is {joint_id}?').classes('font-medium')
        hint('Every joint on the rig. Choosing one files this pile against it.')
        pick = ui.select(options=_riser_choices(state), with_input=True,
                         value=fixes.riser.get(joint_id), label='joint')             .props('outlined dense options-dense use-input').classes('w-full')

        def keep():
            if pick.value:
                fixes.riser[joint_id] = pick.value
            else:
                fixes.riser.pop(joint_id, None)
            dialog.close()
            _rematch(state)

        with ui.row().classes('w-full justify-end'):
            ui.button('Clear', on_click=lambda: (fixes.riser.pop(joint_id, None),
                                                 dialog.close(),
                                                 _rematch(state)))                 .props('flat dense no-caps')
            ui.button('Use this joint', on_click=keep).props('dense no-caps')
    dialog.open()


def _riser_choices(state: dict) -> Dict[str, str]:
    """Every joint on the rig, by the number a person would look for."""
    out = {}
    for row in state['risers']:
        rid = str(row.get('id') or '')
        if not rid:
            continue
        number = str(row.get('jointNumber') or '').strip()
        serial = str(row.get('serialNumber') or '').strip()
        out[rid] = f'{number} - {serial}' if number else serial or rid
    return out


def _disown(state: dict, joint_id: str):
    state['edits'].not_a_joint.add(joint_id)
    _rematch(state)


def _tables(state: dict, found: gather.Gathering):
    shown = _shown(state)
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('panel-header').style(
                'display: flex; gap: 16px; align-items: center;'):
            ui.label('The files, joint by joint')
            ui.space()
            ui.toggle({'lines': 'Lines', 'welds': 'Girth welds'},
                      value=state['view'],
                      on_change=lambda e: _set(state, 'view', e.value)) \
                .props('dense unelevated no-caps')
            ui.checkbox('Only unfinished', value=state['hide_done'],
                        on_change=lambda e: _set(state, 'hide_done', e.value)) \
                .props('dense')
        with ui.element('div').classes('panel-body'):
            if not state['matches']:
                hint('Choose a rig above to place these on the joints Merit '
                     'holds. Until then a joint typed two ways is listed '
                     'twice, because only the roster can say they are one.')
            if state['view'] == 'welds':
                report.welds_table(shown)
            else:
                report.joints_table(shown, found, state['hide_done'], None)


def _set(state: dict, key: str, value):
    state[key] = value
    _draw(state)


def _undo_all(state: dict):
    state['edits'] = corrections.Edits()
    _rematch(state)


# ------------------------------------------------------- correcting a file

def _aside_panel(state: dict, heading: str, items, why: str):
    """
    The files that count towards nothing, and the means to change that.

    A list, not a form. This drew a row of widgets per file with two selects of
    every joint on each, which at seventy-eight files was a hundred and fifty
    widgets in one update: enough to stall the renderer, time out the socket
    and have NiceGUI reload the page, taking the campaign with it. The list is
    markup now and the controls live in one dialog.
    """
    # One flat list across every panel, so the index a button carries means the
    # same thing wherever it was drawn.
    held = state.setdefault('asides', [])
    offset = len(held)
    held.extend(items)

    with ui.element('div').classes('panel w-full'):
        ui.label(f'{heading} ({len(items)})').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            hint(why)
            report.aside_table(list(items), state['edits'], offset)


def _fix_wiring(state: dict):
    """One handler for every put-it-right button, and one dialog behind it."""
    ui.add_head_html(report.WIRING)
    ui.on('ndt_fix',
          lambda event: _open_fix(state, getattr(event, 'args', None)))


def _open_fix(state: dict, at):
    """
    Open the dialog on the file that button belongs to.

    Guarded rather than trusted: the button was drawn against a list that a
    redraw may have replaced, so a stale click has to do nothing instead of
    correcting whichever file now holds that place.
    """
    held = state.get('asides') or []
    try:
        item = held[int(at)]
    except (TypeError, ValueError, IndexError):
        return
    state['fixing'] = item
    _show_fix(state)


def _show_fix(state: dict):
    item = state.get('fixing')
    if item is None:
        return
    fixes = state['edits']
    with ui.dialog() as dialog, ui.card().style('min-width: 460px'):
        ui.label(item.shown).classes('ndt-file')
        if item.folder:
            ui.label(item.folder).classes('text-xs ndt-dim')
        ui.label(item.why).classes('text-xs ndt-dim')

        joint = ui.select(options=_joint_choices(state), label='joint',
                          value=fixes.joint.get(item.filename), with_input=True)             .props('outlined dense options-dense use-input')             .classes('w-full')
        line = ui.select(options=_type_choices(), label='line',
                         value=fixes.what.get(item.filename))             .props('outlined dense options-dense').classes('w-full')

        def keep():
            if joint.value:
                fixes.joint[item.filename] = joint.value
            if line.value:
                fixes.what[item.filename] = line.value
            if not joint.value and not line.value:
                fixes.kept.add(item.filename)
            fixes.dropped.discard(item.filename)
            dialog.close()
            _rematch(state)

        def leave_out():
            fixes.dropped.add(item.filename)
            fixes.kept.discard(item.filename)
            dialog.close()
            _rematch(state)

        def undo():
            fixes.clear(item.filename)
            dialog.close()
            _rematch(state)

        with ui.row().classes('w-full justify-end'):
            if fixes.touched(item.filename):
                ui.button('Undo', on_click=undo).props('flat dense no-caps')
            ui.button('Leave it out', on_click=leave_out)                 .props('flat dense no-caps')
            ui.button('Read it anyway', on_click=keep).props('dense no-caps')
    dialog.open()


def _joint_choices(state: dict) -> Dict[str, str]:
    """Every joint already known, so a file is moved onto a real one."""
    found = state['gathering']
    return {j.id: j.id for j in (found.joints if found else [])
            if not j.absorbed}


def _type_choices() -> Dict[str, str]:
    out = {w: naming.LINES[w] for w in gather.OWED}
    out[naming.WELD] = 'Girth weld'
    return out


def _put(state: dict, where: dict, filename: str, value):
    if value:
        where[filename] = value
    else:
        where.pop(filename, None)
    _rematch(state)


def _keep(state: dict, filename: str):
    state['edits'].kept.add(filename)
    state['edits'].dropped.discard(filename)
    _rematch(state)


def _drop(state: dict, filename: str):
    state['edits'].dropped.add(filename)
    state['edits'].kept.discard(filename)
    _rematch(state)


def _undo(state: dict, filename: str):
    state['edits'].clear(filename)
    _rematch(state)
