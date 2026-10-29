"""
Step one: which rigs the files belong to, and the joints Merit holds on them.

The roster is what every filename is matched against, so it is read for the
rigs chosen and rebuilt, not added to, whenever the choice changes.
"""

import asyncio
from typing import Dict, List

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.logger import logger
from features.ndt import answer
from features.ndt.pagestate import Page
from ui import sitepicker


def rig_fields(state: Page):
    """
    Which rigs the files belong to: what is chosen, and a box to add another.

    The shared picker (ui/sitepicker.py), which was lifted out of this page:
    chips and a plain input rather than a select, because a select puts what
    is chosen behind a control that has to be opened to be read, and the rigs
    a campaign covers are the first thing somebody checks against the folder
    in front of them. Only the chips are redrawn; the box and the list are
    drawn once, so typing in the box never loses the caret.
    """
    state.picker = rig_picker(state)
    state.picker.draw()
    ui.html('<p class="ndt-hint">Files are matched against the joints on '
            'these rigs, which is what settles a joint number somebody '
            'mistyped.</p>')
    state.site_note = ui.label('').classes('ndt-hint')


def rig_picker(state: Page) -> sitepicker.Picker:
    """Every rig, the ones chosen, and how many joints each is known to have."""
    return sitepicker.Picker(
        rig_names(state), list(state.work.sites),
        lambda chosen: sites_chosen(state, chosen),
        counts=joint_counts(state), unit=' joints', noun='rig',
        add_label='Add a rig',
        empty_words='No rig chosen. Nothing can be matched.')


def rig_names(state: Page) -> dict:
    """
    Every rig, id to name.

    The rig's own name rather than the picker label, which carries the
    customer in brackets after it. In a rail this narrow "Deepwater Aquila
    (Transocean)" is ellipsised down to the customer being invisible and the
    rig being half readable, and the customer is not what is being chosen.
    """
    try:
        return {one.id: one.name or one.label for one in sites.sites()}
    except Exception:                                         # noqa: BLE001
        return {}


def joint_counts(state: Page) -> dict:
    """
    How many joints each rig has, as far as anybody here knows.

    Merit is not asked for this. There are fifty two rigs and no count-only
    call, so a number beside every name would cost fifty two roster reads to
    fill a column nobody has looked at yet. What is shown instead is what has
    already been read: choose a rig once and its count is known for the rest
    of the session, which is the case that matters, because the rigs somebody
    picks between are the ones they work on.
    """
    return state.work.rig_joints


def learn_counts(state: Page) -> None:
    """
    Remember what the roster just read came to, per rig, and show it.

    Counted by the rig each joint names rather than by which rigs were asked
    for, so reading four at once teaches four numbers rather than one total
    divided four ways. The picker puts them into its list in place rather
    than drawing it again.
    """
    kept = joint_counts(state)
    by_name: Dict[str, int] = {}
    for r in state.work.risers:
        rig = r.get('rig')
        name = str(rig.get('name', '')) if isinstance(rig, dict) else ''
        if name:
            by_name[name] = by_name.get(name, 0) + 1
    for rid, name in rig_names(state).items():
        if name in by_name:
            kept[rid] = by_name[name]
    picker = state.picker
    if picker is not None:
        picker.show_counts(kept)


def _roster_note(state: Page):
    rigs = {r.get('rig', {}).get('name') for r in state.work.risers
            if isinstance(r.get('rig'), dict)}
    rigs.discard(None)
    state.site_note.text = (
        f'{len(state.work.risers)} joints across '
        f'{len(rigs) or len(state.work.sites)} rig'
        f'{"" if len(rigs) == 1 else "s"}.')


def sites_chosen(state: Page, chosen):
    """
    Read every chosen rig's joints, and forget the ones no longer wanted.

    The roster is rebuilt from the choice rather than added to, so unticking a
    rig actually removes its joints. Added to, a joint would go on matching
    against a rig somebody had taken off the list, which is the sort of thing
    nobody notices until a scan is filed in the wrong place.
    """
    wanted = [s for s in (chosen or []) if s]
    state.work.sites = wanted
    if not wanted:
        state.work.risers = []
        state.site_note.text = 'No rigs chosen'
        answer.rematch(state)
        return
    state.site_note.text = (f'Reading the joints on {len(wanted)} rig'
                               f'{"" if len(wanted) == 1 else "s"}...')
    asyncio.create_task(_load_roster(state, wanted))


async def _load_roster(state: Page, site_ids: List[str]):
    """
    Every chosen rig's roster, in one request rather than one each.

    search_risers takes a list of sites and pages through the lot, which is
    what the analytics page learned the hard way: asked one rig at a time,
    reading ten rigs was ten round trips for an answer Merit will give in one.

    Every lifecycle state, not Merit's default. Its default leaves out
    scrapped and not-in-program joints, which is right for a page asking what
    the working fleet owes and wrong here: this roster is what filenames are
    matched against, and a scan taken before a joint was scrapped is still
    that joint's scan. Left on the default, those joints simply were not
    found, and their files went to the "not on this rig" pile with nothing
    saying why.
    """
    try:
        auth = session.get_auth()
        rows = await asyncio.to_thread(
            lambda: MeritAPIClient(auth).search_risers(
                list(site_ids), state=MeritAPIClient.EVERY_STATE))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f"Could not read the joints: {exc}")
        state.site_note.text = f'Could not read those rigs from Merit: {exc}'
        return
    # A late answer for rigs nobody wants any more is dropped rather than
    # shown: two changes in quick succession would otherwise land out of order
    # and leave the roster describing the earlier choice.
    if list(site_ids) != list(state.work.sites):
        return
    state.work.risers = rows or []
    learn_counts(state)
    if state.work.risers:
        _roster_note(state)
    else:
        state.site_note.text = 'Merit returned no joints for those rigs'
    answer.rematch(state)
