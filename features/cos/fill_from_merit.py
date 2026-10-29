"""
Filling the joint list from Merit: *Fill the gaps* and *Fill everything*.

The rules are in fill.py. This is the run: one site, the joints the sheet
names, a worker thread, and what came of it said in the footer.
"""

import asyncio
from datetime import datetime
from typing import List

from core import session
from core.logger import logger
from features.cos import codes, fill, source
from features.cos.merit_names import _site_for
from features.cos.state import _busy, _redraw_mode, _say
from features.cos.table import _chosen


def _fill(state: dict, panels: dict, overwrite: bool):
    """Fill the sheet from Merit, on a worker thread, against one site."""
    customer = state['customer'].value or ''
    rig = state['rig'].value or ''
    if not customer or not rig:
        _say(state, 'Choose the customer and the rig first', 'caution')
        return
    try:
        codes.customer_code(customer)
        codes.rig_code(rig)
    except codes.UnknownCode as exc:
        _say(state, str(exc), 'caution')
        return

    site_id = _site_for(rig)
    if not site_id:
        _say(state, f'No Merit site matches {rig}. Pick the rig by its Merit name.',
               'caution')
        return

    state['_fill_running'] = True
    _busy(state, 'Reading the joints from Merit')
    asyncio.create_task(_run_fill(
        state=state, panels=panels, overwrite=overwrite, site_id=site_id,
        customer=customer, rig=rig, auth=session.get_auth(),
        year=int(state['year'].value or datetime.now().year),
        revision=int(state['revision'].value or 1),
    ))


def _keys_in_sheet(state: dict) -> List[str]:
    """
    Every serial and customer reference the selected rows name.

    What the fill is actually about. Passed to Merit so it reads those joints
    and not the whole rig.
    """
    chosen = set(_chosen(state))
    keys = []
    for index, entry in enumerate(state['rows']):
        if index not in chosen:
            continue
        for column in ('SerialNum', 'CustomerRefNum'):
            value = str(entry.get(column) or '').strip()
            if value:
                keys.append(value)
    return keys


async def _run_fill(state, panels, overwrite, site_id, customer, rig,
                    auth, year, revision):
    """Gather from Merit, then apply the rules row by row."""
    try:
        # Written from the worker thread and drawn by the page's own timer.
        # Reading a big rig is a minute of one unchanging message otherwise,
        # which reads as a page that has stopped.
        def note(done, total, message):
            state['busy'] = f'{message} ({done} of {total})'

        # Only the joints this sheet names. Merit is asked for the buoyancy of
        # one joint at a time, so filling four rows on a rig of two hundred
        # used to make two hundred of those requests and use four.
        wanted = _keys_in_sheet(state)
        roster = await asyncio.to_thread(source.gather, auth, site_id, wanted,
                                         note)
        if not len(roster):
            _say(state, 'Merit returned no joints for that site', 'caution')
            return

        chosen = set(_chosen(state))
        filled, problems, touched, unmatched = [], {}, 0, 0
        for index, entry in enumerate(state['rows']):
            if index not in chosen:
                filled.append(entry)
                continue
            facts = roster.find(serial=str(entry.get('SerialNum') or ''),
                                joint=str(entry.get('CustomerRefNum') or ''))
            if facts is None:
                filled.append(entry)
                problems[index] = ['This joint is not on that site in Merit']
                unmatched += 1
                continue
            result = fill.fill_row(entry, facts, customer, rig,
                                   year=year, revision=revision,
                                   overwrite=overwrite)
            if facts.riser_id:
                result.row['_riser_id'] = facts.riser_id
            filled.append(result.row)
            if result.problems:
                problems[index] = result.problems
            touched += len(result.changed)

        state['rows'] = filled
        state['problems'] = problems

        done = len(chosen) - len(problems)
        message = (f'{touched} cells filled across {done} joints')
        if problems:
            message += f', {len(problems)} need a look'
        if unmatched:
            message += f' ({unmatched} not on that site)'
        _say(state, message,
               'caution' if problems else 'positive')
    except Exception as exc:
        logger.error(f"Fill failed: {exc}")
        _say(state, f'Could not fill from Merit: {exc}', 'critical')
    finally:
        state['busy'] = None
        state['_fill_running'] = False
    _redraw_mode(state, panels)
