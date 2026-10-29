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
offered. Every joint is offered, finished or not: whether a missing scan
matters is the crew's call and not this tool's, and what a joint is short of
is said on its row rather than used to hide it.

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
from features.ndt import (carry, filing, gather, naming, report,
                          sending)

#: How far back a dated search reaches when somebody has not said. Only used
#: for the typed window's open end; the default asks for everything and takes
#: the latest, because a campaign can be filed long after it was run.
RECENT_DAYS = 120


def note(state: dict) -> str:
    """What the step says on its own heading, without being opened."""
    here = joints_here(state)
    if not here:
        return 'nothing read yet'
    done = len(state.get('filed') or {})
    if done:
        return f'{done} of {len(here)} filed'
    ticked = len(state.get('ticked') or set())
    if ticked:
        return f'{ticked} of {len(here)} ticked'
    return f'{len(here)} joints'


def joints_here(state: dict) -> List:
    """
    Every joint the campaign found, finished or not.

    This used to offer only finished joints, on the reasoning that filing
    half a joint's evidence records it as inspected. That was the tool making
    a judgement that is not its to make. A tube may have gone unscanned
    because it did not need scanning, a joint may be finished in a second
    drop that has not happened yet, and either way the scans that do exist
    are worth having on the record. What is owed is said on the row, loudly,
    and the decision is left where it belongs.

    A joint no Merit riser claims is still shown. It cannot be filed, because
    there is no inspection to file it against, and the row says exactly that
    rather than the joint quietly not being there. That is also why this
    reads `shown` rather than `matches`: before a rig is chosen there is
    nothing to match against, and a screen that is empty until then looks
    broken rather than unready.

    Absorbed joints are left out. They hold no files, having given them to
    the joint they turned out to be.
    """
    here = [m for m in (state.get('shown') or []) if not m.joint.absorbed]
    # In the order a person counts, by the name the row shows. The matches
    # arrive in the order the gathered ids sort as text, and the rows show
    # Merit's numbers, so the list read 1, 10, 100, 101, 102, 11.
    return sorted(here, key=lambda m: report._natural(shown_as(m)))


def forget_suggestions(state: dict) -> None:
    """
    Throw away the worked-out suggestions.

    Called at the top of a draw and wherever the things they are worked out
    from change. Everything that changes them redraws, so this is enough.
    """
    state.pop('_suggest', None)
    state.pop('_suggest_at', None)


def suggest(state: dict) -> Dict[str, List[filing.Candidate]]:
    """
    For each joint, the inspections it could go on, best first.

    Narrowed to that joint's own riser. An inspection belongs to one riser,
    so offering a rig's whole list against every joint would be offering the
    wrong answer two hundred times over.

    Worked out once per draw and kept. It used to be worked out again for
    every row that asked, through `chosen_for`, and a hundred and fifteen
    joints asking a hundred and fifteen times each is thirteen thousand
    passes over the roster: nine seconds to draw the filing table, three more
    to tick the box in its heading, three more to see what still wanted
    reading, all of it on the thread that answers the browser. That is what
    "trying to reconnect" was.
    """
    found = state.get('inspections') or []
    # Kept against a stamp as well as thrown away by hand. The explicit
    # clearing says when the answer is stale and is the honest half; this
    # catches the case where somebody adds an inspection or reads one and
    # forgets to say so, which is a bug that shows as an answer quietly one
    # step behind rather than as anything failing.
    # The stored objects themselves, not `or {}` copies of them: a default
    # built here is a new object every call, so its identity never matches
    # and the answer is worked out again every time. That cost twice over
    # what it should have until it was measured.
    held = (state.get('shown'), state.get('inspections'), state.get('detail'),
            state.get('pick'))
    stamp = tuple(len(one or ()) for one in held) + tuple(id(one)
                                                          for one in held)
    cached = state.get('_suggest')
    if cached is not None and state.get('_suggest_at') == stamp:
        return cached
    out = {}
    for placed in joints_here(state):
        riser = getattr(placed, 'riser', None) if \
            getattr(placed, 'placed', False) else None
        if riser is None:
            # Nothing to offer: an inspection belongs to a riser, and this
            # joint is not on one yet.
            out[placed.joint.id] = []
            continue
        out[placed.joint.id] = [_with_detail(state, c)
                                for c in filing.candidates(found,
                                                           riser_id=riser.id)]
    state['_suggest'] = out
    state['_suggest_at'] = stamp
    return out


def _with_detail(state: dict, one: filing.Candidate) -> filing.Candidate:
    """
    A candidate with its counts taken from the record rather than the search.

    The search row carries no components, so its counts are nought whatever
    the inspection actually holds. Once the record has been read the real
    numbers replace them.
    """
    body = detail_of(state, one.id)
    if body is None:
        return one
    one.already = filing.count_attachments(body)
    one.already_here = filing.count_here(body)
    return one


def detail_of(state: dict, inspection_id: str) -> Optional[Dict]:
    """
    The full inspection, if it has been read.

    searchInspections answers with summary rows: an id, a kind, a date and a
    riser, and no components. So what is in an inspection's NDT section is
    not knowable from the search at all, and a count taken off a search row
    is always nought. It has to be fetched, one inspection at a time, and
    what comes back is kept here so it is fetched once.
    """
    return (state.get('detail') or {}).get(str(inspection_id or ''))


def read_yet(state: dict, inspection_id: str) -> bool:
    """Whether anybody has looked inside this one."""
    return detail_of(state, inspection_id) is not None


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
    best = best_of(suggest(state).get(joint_id) or [])
    return best.id if best else None


def best_of(offered: List[filing.Candidate]) -> Optional[filing.Candidate]:
    """
    The one to suggest: the latest major, else the latest ad hoc.

    Major first rather than newest first. A major inspection is the fuller
    record and the one a scan belongs on when there is a choice; an ad hoc
    raised afterwards for something unrelated should not take the scans off
    it just for being more recent. Within a kind the latest wins, which is
    the ordering the list is already in.
    """
    if not offered:
        return None
    major = [c for c in offered if c.kind == filing.MAJOR]
    return (major or offered)[0]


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
    forget_suggestions(state)
    state['file_note'] = _found_note(state, rows or [])


def _found_note(state: dict, rows: List) -> str:
    if not rows:
        return ('No ad hoc or major inspections found. Only those two kinds '
                'take NDT files.')
    # Counted by what each joint is actually headed for, which includes an
    # inspection somebody picked by hand. Counting suggestions alone said
    # "0 of 2 joints have somewhere to go" above two rows that each named
    # where they were going.
    here = len(joints_here(state))
    placed = sum(1 for m in joints_here(state)
                 if chosen_for(state, m.joint.id))
    return (f'{len(rows)} inspection{"" if len(rows) == 1 else "s"} found. '
            f'{placed} of {here} joints have somewhere to go.')


def window(state: dict):
    """The two dates the search runs between, whichever way it was asked."""
    if (state.get('window') or 'latest') != 'range':
        # No floor. A campaign can be filed long after it was run, and the
        # thing being looked for is the latest inspection that exists rather
        # than the ones inside an arbitrary few months.
        return None, None
    return _date(state.get('from')), _date(state.get('to'))


def _date(raw) -> Optional[datetime]:
    text = str(raw or '').strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def plan_for(state: dict, placed) -> Optional[filing.Ready]:
    """
    What would go up for this joint: its files, less what the inspection
    already holds by name.

    Read off the record where the record has been read. Unread, nothing is
    left out, because nothing is known to be there.
    """
    picked = chosen_for(state, placed.joint.id)
    if not picked:
        return None
    body = detail_of(state, picked)
    held = filing.names_here(body) if body else None
    return filing.to_file(placed.joint, picked, weld_reports(state), held)


def sendable(state: dict, placed) -> bool:
    """
    Whether a joint has anything to send: somewhere to go, and at least one
    file that is not already there.

    A joint filed this session used to be done with, full stop. That made
    a forgotten girth weld report unaddable: the joint could not be ticked
    again, and sending it again would have put every file up a second time
    under a second stored name. Now the question is what is missing, and a
    joint with nothing missing is the one that cannot be ticked.

    While the inspection is unread the answer is not known, and a joint
    filed this session waits for the re-read rather than being offered on
    the strength of a record that predates its own filing.
    """
    picked = chosen_for(state, placed.joint.id)
    if not picked:
        return False
    if not read_yet(state, picked):
        return placed.joint.id not in (state.get('filed') or {})
    plan = plan_for(state, placed)
    return bool(plan and plan.files)


def tickable(state: dict) -> List[str]:
    """
    Every joint that could actually be sent if it were ticked.

    Which is every joint with somewhere to go and something not yet there.
    Completeness does not come into it; having an inspection to attach to
    does, because there is nothing to attach to without one.
    """
    return [m.joint.id for m in joints_here(state) if sendable(state, m)]


def already_filed(state: dict) -> List[str]:
    """
    The ticked joints whose inspection already holds NDT files.

    Named so somebody can be told before the run rather than after it. Not
    blocked: a second campaign on one inspection is a real thing, and so is
    adding the export a week after the scan.
    """
    out = []
    for placed in to_send(state):
        picked = chosen_for(state, placed.joint.id)
        where = next((c for c in suggest(state).get(placed.joint.id, [])
                      if c.id == picked), None)
        if where is not None and where.already_here:
            out.append(placed.joint.id)
    return out


def unchecked(state: dict) -> List[str]:
    """The inspections the ticked joints are headed for that nobody has read."""
    out = []
    for placed in to_send(state):
        picked = chosen_for(state, placed.joint.id)
        if picked and not read_yet(state, picked) and picked not in out:
            out.append(picked)
    return out


def headed_for(state: dict) -> List[str]:
    """
    Every inspection any joint here is headed for, ticked or not.

    What the background reading works through. Not only the ticked ones,
    because what is already in an inspection is part of deciding whether to
    tick it, and a check that waits to be asked for is a check somebody does
    after they have decided.
    """
    out = []
    for placed in joints_here(state):
        picked = chosen_for(state, placed.joint.id)
        if picked and picked not in out:
            out.append(picked)
    return out


def still_to_read(state: dict) -> List[str]:
    """Of those, the ones nobody has read yet."""
    return [i for i in headed_for(state) if not read_yet(state, i)]


async def read_some(state: dict, ids: List[str]) -> str:
    """
    Read a handful of inspections at once.

    Several at once because getInspection takes one at a time and a rig of
    two hundred joints is two hundred of them; a few at a time because this
    is somebody else's API and it is running behind a page they are still
    using.
    """
    import asyncio
    held = state.setdefault('detail', {})
    wanted = [i for i in dict.fromkeys(ids) if i and i not in held]
    if not wanted:
        return ''
    try:
        auth = session.get_auth()
        api = MeritAPIClient(auth)
        got = await asyncio.to_thread(
            lambda: api.spread([_reader(api, i) for i in wanted]))
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not read inspections: {exc}')
        return f'Could not read those inspections: {exc}'
    # What each inspection holds is part of a suggestion, so reading one
    # makes the worked-out set stale.
    forget_suggestions(state)
    short = 0
    for ident, body in zip(wanted, got):
        # Taken out and put back, so the newest read is last in the dict and
        # the oldest is what `_let_go` reaches first.
        before = held.pop(ident, None)
        if body:
            held[ident] = body
        else:
            short += 1
            # Remembered as read-and-unreadable, so the loop does not come
            # back to it for ever.
            held[ident] = before or {}
    _let_go(state, held, keep=wanted)
    return (f'{short} inspection{"" if short == 1 else "s"} could not be read.'
            if short else '')


#: Inspections kept beyond the ones this campaign is headed for. Each is a
#: whole getInspection body -- every reading and attachment record of every
#: component -- held in the session for as long as it lives, and nothing
#: let any go: change rigs a few times in an afternoon and every inspection
#: of every rig looked at was still there.
KEEP_OTHERS = 16


def _let_go(state: dict, held: dict, keep=()) -> None:
    """
    Forget the bodies nothing on screen is headed for, oldest first, past a
    few.

    What a joint here is headed for is never let go: the reading loop would
    only read it again, and the row it belongs to would sit at "not checked"
    meanwhile. Nor is what was just read, which somebody may be about to
    look inside. Everything else is a cache of a rig somebody has moved on
    from, and a few of those are kept in case they move back.
    """
    try:
        needed = set(headed_for(state)) | set(keep)
    except Exception as exc:                                  # noqa: BLE001
        # Tidying a cache must never be the reason a read fails.
        logger.warning(f'Could not tidy the inspections read: {exc}')
        return
    others = [ident for ident in held if ident not in needed]
    for ident in others[:max(0, len(others) - KEEP_OTHERS)]:
        held.pop(ident, None)


def _reader(api, ident: str):
    return lambda: api.get_inspection_detail(ident)


def to_send(state: dict) -> List:
    """The joints ticked for filing, in the order they are shown."""
    ticked = state.get('ticked') or set()
    return [m for m in joints_here(state)
            if m.joint.id in ticked and sendable(state, m)]


def _owed(joint) -> str:
    """
    What this joint is still short of, in words, or nothing if it is whole.

    Said on the row rather than used to hide it. Somebody filing an unfinished
    joint should know they are doing it; they should not be stopped from
    doing it.
    """
    if joint.complete:
        return ''
    short = [naming.LINES[w] for w in gather.OWED
             if not (joint.pieces.get(w) and joint.pieces[w].complete)]
    if not short:
        return 'incomplete'
    if len(short) > 2:
        return f'{len(short)} lines owed'
    return f'{" and ".join(short)} owed'


def weld_reports(state: dict) -> List[str]:
    """
    The campaign's girth weld reports, if it has any.

    One file for the whole drop rather than one per joint, so it is found
    here and handed to every joint that has a weld. Plural because a campaign
    that ran over two yards can arrive with one from each.

    From the gathering rather than the pile of filenames, so a report inside
    a folder that was left out, or dropped by hand, is not quietly filed
    against eighteen joints anyway. The pile is the fallback for a caller
    that has not gathered yet.
    """
    found = state.get('gathering')
    if found is not None:
        return [a.filename for a in found.weld_reports]
    return [one for one in (state.get('filenames') or [])
            if naming.is_weld_report(one)]


def open_run(state: dict, placed) -> Optional[carry.Run]:
    """
    Open the door for one joint's files and say what will come through it.

    The run knows the paths before the browser sends them, so the route can
    refuse anything else. Nothing is written until every one of them is
    through.
    """
    ready = plan_for(state, placed)
    if ready is None or not ready.files:
        return None
    state.setdefault('ready', {})[placed.joint.id] = ready
    return carry.carrier.open(placed.joint.id, ready.inspection_id,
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
    if out.ok:
        # What was on that inspection is not what is on it now. Kept, the
        # copy read before the filing had the row still saying "NDT empty"
        # about an inspection the file had just gone onto, and the removal
        # tool reading the same stale copy could not see the files it had
        # itself just put there -- so the undo did not offer the joint it
        # was written for.
        (state.get('detail') or {}).pop(run.inspection_id, None)
    return out


def written(state: dict) -> List[filing.Outcome]:
    """
    Everything this session wrote to Merit: filings and removals alike.

    Both leave an inspection saved and submitted, so both want confirming,
    and the buttons that offer to confirm should not care which it was.
    """
    return (list((state.get('filed') or {}).values())
            + list((state.get('removed') or {}).values()))


def awaiting(state: dict) -> List[str]:
    """
    The inspections written and submitted, still wanting somebody to confirm.

    Still wanting is the point, and it was missing: one already confirmed
    stayed on the list, so the buttons stayed up and pressing them asked
    Merit to move a confirmed inspection to confirmed. Merit answered
    "Invalid State Transition", which was the right answer to a question that
    should never have been put.
    """
    out = []
    for done in written(state):
        if not done.ok or done.inspection_id in out:
            continue
        if any(step.what == 'confirmed' for step in done.steps):
            continue
        out.append(done.inspection_id)
    return out


def confirmed(state: dict) -> List[str]:
    """The inspections that are done with, for saying so."""
    out = []
    for done in written(state):
        if done.inspection_id in out:
            continue
        if any(step.what == 'confirmed' for step in done.steps):
            out.append(done.inspection_id)
    return out


def filed_here(state: dict) -> Dict[str, List[str]]:
    """
    What this session put on each inspection, by the name Merit stored it
    under.

    Kept from the run itself rather than worked out from the record, because
    only the run knows which of an inspection's files it was responsible for.
    That is what makes an undo precise instead of a clear-out.
    """
    out: Dict[str, List[str]] = {}
    for done in (state.get('filed') or {}).values():
        if done.ok and done.stored:
            out.setdefault(done.inspection_id, []).extend(done.stored)
    return out


def to_remove(state: dict, mine_only: bool = True) -> List[Dict]:
    """
    Every joint whose inspection has NDT files, and which files would go.

    Named rather than counted. Taking a file off somebody's inspection is not
    undone by pressing something else, so the screen has to say exactly what
    is about to be lost before anybody presses anything.

    `mine_only` is the difference between an undo and a clear-out: what this
    session filed, or everything in the section whoever put it there. It is
    asked rather than assumed, and the narrow one is what the screen offers
    first.

    Aimed at the ticked joints when any are ticked, like the sending. It used
    to sweep the whole campaign whichever joints were ticked, so there was no
    way to take the files off one joint that had gone wrong -- and no way to
    try the thing on one joint before trusting it with eighteen. With nothing
    ticked it still covers everything, which is the clear-the-campaign case,
    and the screen says which of the two it is.
    """
    ticked = state.get('ticked') or set()
    ours = filed_here(state)
    out = []
    for placed in joints_here(state):
        if ticked and placed.joint.id not in ticked:
            continue
        picked = chosen_for(state, placed.joint.id)
        body = detail_of(state, picked) if picked else None
        if not picked or body is None:
            continue
        stored = ours.get(picked) if mine_only else None
        if mine_only and not stored:
            continue
        going = filing.would_go(body, stored)
        if not going:
            continue
        out.append({
            'joint': placed.joint.id,
            'inspection': picked,
            'stored': stored,
            'names': [str(a.get('originalFilename')
                          or a.get('generatedFilename') or '?')
                      for a in going],
        })
    return out


async def remove_from(state: dict, jobs: List[Dict]):
    """
    Take the named files off, one inspection at a time.

    Fresh each time, like the filing: the record is read again at the moment
    of writing, because writing back a copy read ten minutes ago would undo
    whatever anyone else changed in between -- and that matters more here,
    where the change is a removal.
    """
    import asyncio
    auth = session.get_auth()
    api = MeritAPIClient(auth)
    out = []
    for job in jobs:
        ident = job['inspection']
        try:
            held = await asyncio.to_thread(
                lambda i=ident: api.get_inspection_detail(i))
            if not held:
                raise RuntimeError('Merit would not give the inspection back')
            done = await asyncio.to_thread(
                lambda h=held, i=ident, st=job.get('stored'):
                sending.take_off(api, h, i, st))
        except Exception as exc:                              # noqa: BLE001
            logger.error(f'Removing from {ident} failed: {exc}')
            done = filing.Outcome(joint_id=job['joint'], inspection_id=ident,
                                  steps=[filing.Step('remove', False,
                                                     str(exc))])
        done.joint_id = job['joint']
        out.append(done)
        # What was on it is no longer what we last read.
        (state.get('detail') or {}).pop(ident, None)
        # And the joint is no longer filed, so it can be sent again.
        if done.ok:
            (state.get('filed') or {}).pop(job['joint'], None)
        # Kept, though, and apart from the filing. A removal leaves the
        # inspection submitted and waiting exactly as a filing does, so it
        # has to reach the confirming buttons; dropping it out of the
        # filed pile alone left eighteen inspections sitting at "waiting
        # to be confirmed" with nothing on this page offering to confirm
        # them.
        state.setdefault('removed', {})[ident] = done
    forget_suggestions(state)
    return out


async def confirm_here(state: dict, ids: List[str]):
    """Confirm under the sign-in already in use."""
    import asyncio
    auth = session.get_auth()
    api = MeritAPIClient(auth)
    got = await asyncio.to_thread(lambda: sending.confirm_now(api, ids))
    for ident, ok, _said in got:
        if not ok:
            continue
        for done in written(state):
            if done.inspection_id == ident:
                done.steps.append(filing.Step('confirmed', True))
    return got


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
        for done in written(state):
            if done.inspection_id == ident:
                done.steps.append(filing.Step('confirmed', True))
    return got, ''


def shown_as(placed) -> str:
    """
    What a joint is called on the screen: the Merit number where it is on a
    rig, the gathered id where it is not.

    One rule, because there were two. The row said 109 and the run line said
    NOB-VAK-DDS2-083, and somebody reading both had to work out they were
    the same joint.
    """
    if getattr(placed, 'placed', False) and placed.riser is not None:
        return str(placed.riser.number or placed.joint.id)
    return str(placed.joint.id)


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
    every = tickable(state)
    all_on = bool(every) and set(every) <= set(ticked)
    out.append(
        '<div class="ndt-file-row head">'
        '<label class="ndt-file-tick">'
        f'<input type="checkbox" data-ndt-tickall{" checked" if all_on else ""}'
        f'{" disabled" if not every else ""}>'
        f'<span class="ndt-file-id">Joint</span></label>'
        '<span class="ndt-file-n">Files</span>'
        '<span class="ndt-file-owed">Owed</span>'
        '<span class="ndt-file-where head">Inspection</span>'
        '<span class="ndt-file-said"></span></div>')
    for placed in joints_here(state):
        joint = placed.joint
        done = filed.get(joint.id)
        picked = chosen_for(state, joint.id)
        where = next((c for c in offered.get(joint.id, []) if c.id == picked),
                     None)
        on_rig = getattr(placed, 'placed', False)
        shown = shown_as(placed)
        owed = _owed(joint)
        out.append(
            f'<div class="ndt-file-row{" done" if done else ""}" '
            f'data-ndt-frow="{report._esc(joint.id)}">'
            f'<label class="ndt-file-tick">'
            f'<input type="checkbox" data-ndt-tick="{report._esc(joint.id)}"'
            f'{" checked" if joint.id in ticked else ""}'
            f'{" disabled" if done or where is None else ""}>'
            f'<span class="ndt-dot {"done" if joint.complete else "part"}">'
            f'</span>'
            f'<span class="ndt-file-id">{report._esc(shown)}</span></label>'
            + _files_cell(state, placed)
            + f'<span class="ndt-file-owed">{report._esc(owed)}</span>'
            + _where(state, where, joint.id, on_rig)
            + _said(done)
            + '</div>')
    if len(out) == 1:
        return ('<div class="ndt-aside-none">Nothing read yet. Drop the '
                'campaign folder in.</div>')
    return ''.join(out)


def _files_cell(state: dict, placed) -> str:
    """
    How many files, or how many would actually go.

    "9 files" over a joint whose inspection already holds eight of them is
    a number that sends somebody to check. "1 to send" is the answer, and
    the eight are in the tooltip. "All on it" is the joint that cannot be
    ticked, saying why.
    """
    joint = placed.joint
    plan = plan_for(state, placed)
    if plan is None or not plan.skipped:
        return (f'<span class="ndt-file-n">{joint.files} '
                f'file{"" if joint.files == 1 else "s"}</span>')
    there = (f'{len(plan.skipped)} already on the inspection, left alone: '
             + ', '.join(plan.skipped))
    if not plan.files:
        return (f'<span class="ndt-file-n on" title="{report._esc(there)}">'
                f'all on it</span>')
    return (f'<span class="ndt-file-n" title="{report._esc(there)}">'
            f'{len(plan.files)} to send</span>')


def _where(state: dict, where: Optional[filing.Candidate],
           joint_id: str, on_rig: bool = True) -> str:
    if where is None:
        # The two reasons a joint has nowhere to go are different problems
        # and want different answers, so they are not one message.
        return ('<span class="ndt-file-where none">'
                + ('no major or ad hoc inspection' if on_rig else
                   'not on a chosen rig')
                + '</span>')
    when = where.when.strftime('%d %b %Y') if where.when else 'undated'
    tone = _looked(state, where)
    # The NDT section is the answer; anything elsewhere on the record is a
    # footnote to it, and a footnote is not a reason to drop the answer.
    said = {'unread': ' · not checked',
            'empty': ' · NDT empty',
            'holds': _holds(where)}[tone]
    if tone == 'empty' and where.already:
        said += f' · {where.already} elsewhere on it'
    return (f'<button type="button" class="ndt-file-where {tone}" '
            f'data-ndt-where="{report._esc(joint_id)}" '
            f'title="Click to see what is on this inspection">'
            f'{report._esc(where.kind_name)} · {when}'
            f'{report._esc(said)}</button>')


def _holds(where: filing.Candidate) -> str:
    """
    What is already in the NDT field this would write into.

    Said on the row rather than found out afterwards. Adding to an inspection
    that already holds scans is sometimes exactly right and sometimes a
    campaign going up twice, and the difference is not knowable from a count
    of files elsewhere on the record.
    """
    if where.already_here:
        return (f' · {where.already_here} file'
                f'{"" if where.already_here == 1 else "s"} already in NDT')
    if where.already:
        return f' · {where.already} elsewhere on it'
    return ''


def _looked(state: dict, where: Optional[filing.Candidate]) -> str:
    """
    Whether anybody has looked inside this inspection yet.

    Three states, not two. "Nothing in NDT" and "nobody has checked" look the
    same on a screen that only counts, and they are opposite answers to the
    question somebody asks before sending.
    """
    if where is None:
        return ''
    if not read_yet(state, where.id):
        return 'unread'
    return 'holds' if where.already_here else 'empty'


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
        # Confirmed is its own answer, not a shade of filed. The row said
        # "waiting to be confirmed" after it had been, which is the one thing
        # somebody looks at the list to find out.
        if any(step.what == 'confirmed' for step in done.steps):
            return ('<span class="ndt-file-said done">confirmed</span>')
        return ('<span class="ndt-file-said ok">filed, waiting to be '
                'confirmed</span>')
    bad = done.failed_at
    # Merit's own words on the row, not only in a tooltip. The first live run
    # failed with a reason that was in the server log and nowhere a person
    # would look, so the screen said "submitted for confirming" and stopped.
    said = (bad.said if bad else '') or (bad.what if bad else 'failed')
    return (f'<span class="ndt-file-said bad" '
            f'title="{report._esc(said)}">{report._esc(said)}</span>')
