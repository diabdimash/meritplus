"""
The NDT file loader: a campaign's scans, sorted onto the joints they belong to.

An NDT campaign comes back as several hundred files with no usable folder
structure and no two inspectors naming things the same way. What somebody needs
from that pile is one answer -- which joints are finished -- and then for the
finished ones to reach Merit without being dragged there by hand.

The page is built around that, in the order the work happens:

    1  which rig      so there is a roster to match against
    2  the files      dropped in, however they are organised
    3  what they are  every joint, what it owes, and what could not be placed

Reading is deliberately separate from filing. Nothing is sent to Merit until
somebody has looked at the third panel and pressed the button, because the
matching is a judgement about somebody else's fieldwork and it should be seen
before it is acted on.

The parts that decide anything are not here. Reading a filename is in
naming.py, laying a pile out as joints is in gather.py, and placing those
joints on the rig is in match.py -- all three pure, none of them importing
NiceGUI, all three tested on the filenames that actually turn up. This module
draws the answer and takes the instructions.
"""

import asyncio
from typing import List

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import dropzone, gather, match
from ui.controls import group, hint, row, section
from ui.layout import app_shell, require_sign_in

def create_ndt_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('NDT File Loader',
              'Scans sorted onto the joints they belong to, and filed')

    state = {
        'filenames': [],     # every name dropped in, in the order it arrived
        'risers': [],        # the chosen rig's roster, from Merit
        'gathering': None,   # gather.Gathering
        'matches': [],       # match.Match
        'again': 0,
        'busy': False,
        'owner': session.current().id,
    }

    dropzone.wire(lambda names: _take(state, names))

    with ui.column().classes('w-full gap-4 page-width'):
        with ui.element('div').classes('panel w-full'):
            with ui.element('div').classes('panel-body'):
                section('1  WHICH RIG')
                with group():
                    _rig_fields(state)

                section('2  THE FILES')
                with group():
                    _file_fields(state)

        state['answer'] = ui.element('div').classes('w-full')

    _draw(state)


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
        ui.button('Start again', on_click=lambda: _forget(state))             .props('flat dense no-caps')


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
    _rematch(state)


# ----------------------------------------------------------------- the work

def _rematch(state: dict):
    """Re-read the pile and re-place it. Cheap: it is all strings."""
    names = state['filenames']
    again = state.get('again') or 0
    state['file_note'].text = (
        f'{len(names)} file{"" if len(names) == 1 else "s"} read'
        + (f', {again} already seen and ignored' if again else '')
        if names else 'Nothing dropped in yet')

    state['gathering'] = gather.gather(names) if names else None
    state['matches'] = (
        match.resolve(state['gathering'].joints, state['risers'])
        if state['gathering'] and state['risers'] else [])
    _draw(state)


def _draw(state: dict):
    holder = state.get('answer')
    if holder is None:
        return
    holder.clear()
    with holder:
        found = state['gathering']
        if not found or not found.seen:
            return
        _accounting(found)
        _joints(state, found)
        if found.calibrations:
            _aside_panel('Calibration runs', found.calibrations,
                         'Kept because they were in the folder. A calibration '
                         'proves the kit was working, not that a joint was '
                         'scanned, so none of these count towards a joint.')
        if found.review:
            _aside_panel('Set aside', found.review,
                         'Nothing here was thrown away. Each says why it could '
                         'not be read, so a name typed wrong can be fixed at '
                         'the source rather than guessed at here.')


def _accounting(found: gather.Gathering):
    """
    What the pile came to, and the proof that none of it was lost.

    The second line is the one that matters. Every count on this page is only
    worth reading if every file went somewhere, so that is asserted and shown
    rather than assumed.
    """
    ok, out = found.accounted
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('panel-body'):
            ui.label(found.summary()).classes('text-base font-medium')
            if ok:
                hint(f'{out} of {found.seen} files accounted for: every one is '
                     f'against a joint, in the calibration list, or set aside.')
            else:
                ui.label(f'{out} of {found.seen} files accounted for. '
                         f'{found.seen - out} went missing, which is a bug in '
                         f'this tool. Do not trust the counts above.') \
                    .classes('status status-critical')


def _joints(state: dict, found: gather.Gathering):
    """
    Every joint, once.

    Once a rig is chosen the matched list is what is drawn, not the gathered
    one, because matching is what merges the piles that turned out to be the
    same joint. Drawn from the gathered list a joint typed two ways appears
    twice, each half looking unfinished.
    """
    with ui.element('div').classes('panel w-full'):
        ui.label('The joints').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            if state['matches']:
                hint(match.summary(state['matches']))
                for placed in state['matches']:
                    _joint_row(placed.joint, placed)
                return
            if not state['risers']:
                hint('Choose a rig above to place these on the joints Merit holds. '
                     'Until then a joint typed two ways is listed twice, '
                     'because only the roster can say they are one joint.')
            for joint in found.joints:
                _joint_row(joint, None)


def _joint_row(joint: gather.Joint, found):
    tone = ('positive' if joint.complete
            else 'caution' if joint.part_done else 'critical')
    with ui.element('div').classes('w-full').style(
            'display: flex; gap: 16px; align-items: baseline; '
            'padding: 8px 0; border-top: 1px solid var(--border);'):
        ui.label(joint.id).classes('font-medium').style('min-width: 190px')
        ui.label(joint.words()).classes(f'status status-{tone}') \
            .style('min-width: 260px')
        ui.label(_placing(found)).classes('text-sm')
        if len(joint.spellings) > 1:
            ui.label('typed ' + ', '.join(sorted(joint.spellings))) \
                .classes('text-xs')
        if joint.welds:
            ui.label(f'{len(joint.welds)} girth weld'
                     f'{"" if len(joint.welds) == 1 else "s"}') \
                .classes('text-xs')


def _placing(found) -> str:
    if found is None:
        return ''
    if found.placed:
        return f'joint {found.riser.number} · {found.riser.serial}'
    if found.ambiguous:
        return (f'{len(found.candidates)} joints could be meant — '
                f'needs a choice')
    return found.how


def _aside_panel(heading: str, items: List[gather.Aside], why: str):
    with ui.element('div').classes('panel w-full'):
        ui.label(f'{heading} ({len(items)})').classes('panel-header')
        with ui.element('div').classes('panel-body'):
            hint(why)
            for item in items:
                with ui.element('div').classes('w-full').style(
                        'display: flex; gap: 16px; padding: 4px 0;'):
                    ui.label(item.filename).style('min-width: 320px') \
                        .classes('text-sm')
                    ui.label(item.why).classes('text-sm')
