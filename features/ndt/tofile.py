"""
Step four: putting the sorted scans onto Merit.

Everything before this reads. This is the part that writes to the customer's
asset system, and the shape of the screen follows from that rather than from
what would be quickest to use.

    nothing happens without being asked for      no joint is filed because it
                                                 looked ready
    every joint says where it is going           the inspection, by kind and
                                                 date, before anything is sent
    every joint says what happened to it         step by step, kept on screen,
                                                 rather than one count at the
                                                 end
    the confirming is somebody else's            a second sign-in, and it
                                                 refuses the first person

Only ad hoc and major inspections take NDT files, so those are the only ones
offered. Only finished joints are offered: filing half a joint's evidence
records it as inspected, which is the mistake this whole tool exists to stop.

The files go browser to Merit one at a time through `route`, so a campaign of
seventy gigabytes never sits in this process. What happens here is the
choosing, the ordering and the reporting.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from nicegui import ui

from core import session
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import carry, filing, report, sending

#: How far back "the recent ones" reaches. A campaign is filed within days of
#: being run, and a year of inspections is a list nobody can read.
RECENT_DAYS = 120


def note(state: dict) -> str:
    """What the step says on its own heading, without being opened."""
    ready = [m for m in state.get('matches') or []
             if getattr(m, 'placed', False) and m.joint.complete]
    if not ready:
        return 'nothing ready'
    done = len(state.get('filed') or {})
    if done:
        return f'{done} of {len(ready)} filed'
    return f'{len(ready)} ready'


def joints_ready(state: dict) -> List:
    """
    The joints that could be filed: finished, and placed on a Merit riser.

    Unfinished ones are left out rather than shown greyed. Filing half a
    joint's evidence records it as inspected, and a row somebody can see is a
    row somebody eventually finds a way to press.
    """
    return [m for m in state.get('matches') or []
            if getattr(m, 'placed', False) and m.joint.complete]


def suggest(state: dict) -> Dict[str, List[filing.Candidate]]:
    """
    For each joint, the inspections it could go on, best first.

    Narrowed to that joint's own riser. An inspection belongs to one riser,
    so offering a rig's whole list against every joint would be offering the
    wrong answer two hundred times over.
    """
    found = state.get('inspections') or []
    out = {}
    for placed in joints_ready(state):
        out[placed.joint.id] = filing.candidates(found,
                                                 riser_id=placed.riser.id)
    return out


def chosen_for(state: dict, joint_id: str) -> Optional[str]:
    """
    Which inspection a joint is going on: what somebody picked, else the best
    suggestion.

    A suggestion is used rather than nothing so that the common case is one
    button; it is shown on the row rather than applied silently, so that the
    uncommon case is visible.
    """
    picked = (state.get('pick') or {}).get(joint_id)
    if picked:
        return picked
    offered = suggest(state).get(joint_id) or []
    return offered[0].id if offered else None


async def look_for_inspections(state: dict) -> None:
    """
    Ask Merit which inspections could take these scans.

    The window is either the recent months or a range somebody typed. Both
    end up as the same two dates; the choice exists because "the recent ones"
    is what somebody wants nine times in ten and typing two dates for it is
    work.
    """
    sites = state.get('sites') or []
    if not sites:
        state['file_note'] = 'Choose a rig first.'
        return
    since, until = window(state)
    state['file_note'] = 'Asking Merit...'
    state['inspections'] = []
    try:
        import asyncio
        auth = session.get_auth()
        rows = await asyncio.to_thread(
            lambda: MeritAPIClient(auth).find_inspections(
                list(sites), since=since, until=until))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not read inspections: {exc}')
        state['file_note'] = f'Could not read inspections: {exc}'
        return
    state['inspections'] = rows or []
    state['file_note'] = _found_note(state, rows or [])


def _found_note(state: dict, rows: List) -> str:
    if not rows:
        return ('No ad hoc or major inspections in that window. Only those '
                'two kinds take NDT files.')
    placed = sum(1 for j in suggest(state).values() if j)
    ready = len(joints_ready(state))
    return (f'{len(rows)} inspection{"" if len(rows) == 1 else "s"} found. '
            f'{placed} of {ready} finished joints have somewhere to go.')


def window(state: dict):
    """The two dates the search runs between, whichever way it was asked."""
    if (state.get('window') or 'recent') == 'recent':
        return datetime.now() - timedelta(days=RECENT_DAYS), None
    return _date(state.get('from')), _date(state.get('to'))


def _date(raw) -> Optional[datetime]:
    text = str(raw or '').strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def to_send(state: dict) -> List:
    """The joints ticked for filing, in the order they are shown."""
    ticked = state.get('ticked') or set()
    return [m for m in joints_ready(state)
            if m.joint.id in ticked
            and m.joint.id not in (state.get('filed') or {})
            and chosen_for(state, m.joint.id)]


def open_run(state: dict, placed) -> Optional[carry.Run]:
    """
    Open the door for one joint's files and say what will come through it.

    The run knows the paths before the browser sends them, so the route can
    refuse anything else. Nothing is written until every one of them is
    through.
    """
    inspection_id = chosen_for(state, placed.joint.id)
    if not inspection_id:
        return None
    ready = filing.to_file(placed.joint, inspection_id)
    if not ready.files:
        return None
    state.setdefault('ready', {})[placed.joint.id] = ready
    return carry.carrier.open(placed.joint.id, inspection_id,
                              [p for p, _n in ready.files])


async def write_record(state: dict, token: str) -> filing.Outcome:
    """
    Once the files are all on Merit, write the inspection and submit it.

    Fetched fresh rather than reusing whatever was read earlier: saveInspection
    takes the whole record, so writing back a copy read ten minutes ago would
    quietly undo anything anyone else changed in between.
    """
    import asyncio
    run = carry.carrier.get(token)
    if run is None:
        return filing.Outcome(joint_id='', inspection_id='',
                              steps=[filing.Step('file', False,
                                                 'That run has expired.')])
    ready = (state.get('ready') or {}).get(run.joint_id)
    if ready is None:
        return filing.Outcome(joint_id=run.joint_id,
                              inspection_id=run.inspection_id,
                              steps=[filing.Step('file', False,
                                                 'Nothing to write.')])
    try:
        auth = session.get_auth()
        api = MeritAPIClient(auth)
        held = await asyncio.to_thread(
            lambda: api.get_inspection_detail(run.inspection_id))
        if not held:
            raise RuntimeError('Merit would not give the inspection back')
        out = await asyncio.to_thread(
            lambda: sending.finish(api, held, run, ready, state.get('sizes')))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Filing {run.joint_id} failed: {exc}')
        out = filing.Outcome(joint_id=run.joint_id,
                             inspection_id=run.inspection_id,
                             steps=[filing.Step('file', False, str(exc))])
    finally:
        carry.carrier.close(token)
    state.setdefault('filed', {})[run.joint_id] = out
    return out


def awaiting(state: dict) -> List[str]:
    """The inspections written and submitted, still wanting a second person."""
    out = []
    for done in (state.get('filed') or {}).values():
        if done.ok and done.inspection_id not in out:
            out.append(done.inspection_id)
    return out


async def confirm(state: dict, email: str, password: str):
    """
    Hand the submitted inspections to a second person to confirm.

    The credentials go straight through to `sending.confirm_as`, which makes
    one session of them and drops it. They are not put on the page state, not
    logged, and not kept after this returns.
    """
    import asyncio
    ids = awaiting(state)
    if not ids:
        return [], 'Nothing is waiting to be confirmed.'
    try:
        filed_by = session.current().auth.get_user_email() or ''
    except Exception:                                         # noqa: BLE001
        filed_by = ''
    try:
        got = await asyncio.to_thread(
            lambda: sending.confirm_as(ids, email, password, filed_by))
    except sending.NotASecondPerson as refused:
        return [], str(refused)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Confirming failed: {exc}')
        return [], f'Could not confirm: {exc}'
    for ident, ok, _said in got:
        if not ok:
            continue
        for done in (state.get('filed') or {}).values():
            if done.inspection_id == ident:
                done.steps.append(filing.Step('confirmed', True))
    return got, ''


def rows_html(state: dict) -> str:
    """
    The joints, where each is going, and what happened to it.

    Markup with one delegated handler, like every other list on this page. Two
    hundred joints each carrying a picker would be the thing that broke the
    renderer, one more time.
    """
    offered = suggest(state)
    ticked = state.get('ticked') or set()
    filed = state.get('filed') or {}
    out = []
    for placed in joints_ready(state):
        joint = placed.joint
        done = filed.get(joint.id)
        picked = chosen_for(state, joint.id)
        where = next((c for c in offered.get(joint.id, []) if c.id == picked),
                     None)
        out.append(
            f'<div class="ndt-file-row{" done" if done else ""}">'
            f'<label class="ndt-file-tick">'
            f'<input type="checkbox" data-ndt-tick="{report._esc(joint.id)}"'
            f'{" checked" if joint.id in ticked else ""}'
            f'{" disabled" if done else ""}>'
            f'<span class="ndt-file-id">'
            f'{report._esc(placed.riser.number or joint.id)}</span></label>'
            f'<span class="ndt-file-n">{joint.files} files</span>'
            + _where(where, joint.id)
            + _said(done)
            + '</div>')
    if not out:
        return ('<div class="ndt-aside-none">No finished joint is placed on a '
                'Merit riser yet. Choose a rig, and put right anything in '
                '"did not count".</div>')
    return ''.join(out)


def _where(where: Optional[filing.Candidate], joint_id: str) -> str:
    if where is None:
        return ('<span class="ndt-file-where none">no inspection in this '
                'window</span>')
    when = where.when.strftime('%d %b %Y') if where.when else 'undated'
    held = (f' · {where.already} already on it' if where.already else '')
    return (f'<button type="button" class="ndt-file-where" '
            f'data-ndt-where="{report._esc(joint_id)}">'
            f'{report._esc(where.kind_name)} · {when}'
            f'{report._esc(held)}</button>')


def _said(done: Optional[filing.Outcome]) -> str:
    """
    What happened to this joint, step by step.

    Kept on the row rather than counted up at the end: "eighteen filed" over a
    campaign somebody has to answer for is not something anybody can act on,
    and the one that failed is the only row that matters.
    """
    if done is None:
        return '<span class="ndt-file-said"></span>'
    if done.ok:
        return ('<span class="ndt-file-said ok">filed, waiting to be '
                'confirmed</span>')
    bad = done.failed_at
    return (f'<span class="ndt-file-said bad" '
            f'title="{report._esc(bad.said if bad else "")}">'
            f'{report._esc(bad.what if bad else "failed")}</span>')
