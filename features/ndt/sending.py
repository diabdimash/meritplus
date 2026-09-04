"""
Running a joint's scans up to Merit, in the order Merit accepts them.

`filing` works out what to send; this sends it. Kept apart because one is
arithmetic over dictionaries and the other reaches the customer's asset
system, and the two want completely different care taken over them.

The order is fixed and every step is reported on its own:

    1  upload      each file, one call each, giving back the name Merit
                   stored it under. This happens in `route`, as the browser
                   sends them, so that nothing accumulates here
    2  save        the whole inspection with the attachments added, which
                   drops it to DRAFT
    3  submit      DRAFT to PENDING
    4  confirm     PENDING to CONFIRMED, under a second person's sign-in

Steps 2 and 3 are `finish`. Step 1 is not here because a campaign is up to
seventy gigabytes and this process must never be holding it: the files go
browser to Merit through one route, and what reaches this module is the list
of names Merit gave them.

Step 4 is deliberately not part of the run. The point of it is that somebody
other than the person who filed the scans looked at them and said yes, and a
tool that does both halves itself has not recorded a second opinion, it has
recorded one person pressing a button twice. So `finish` stops at PENDING and
`confirm_as` is a separate call that takes a different sign-in.

Nothing is saved unless every file went up. A half-filed inspection that
reports itself as filed is the failure that costs a return trip offshore, and
it is worth leaving a few unreferenced uploads behind on Merit to avoid it.

The approver's credentials are used to make one session and are never stored,
never logged and never put on the page state. They exist for the length of
this call.
"""

from typing import Dict, List, Optional, Tuple

from core.auth import AuthManager
from core.logger import logger
from features.ndt import filing


def finish(api, inspection: Dict, run, ready: filing.Ready,
           sizes: Optional[Dict[str, int]] = None) -> filing.Outcome:
    """
    Write the record for a joint whose files are already on Merit.

    The uploading happened one file at a time as the browser sent them, so by
    the time this runs the only thing left of them here is the name Merit
    stored each under. That is the whole point: seventy gigabytes went past
    this process without any of it staying.

    Nothing is written unless every file got there. A half-filed inspection
    that reports itself as filed is the failure that costs a return trip
    offshore, and a few unreferenced uploads left on Merit is a cheap price
    for never doing it.
    """
    sizes = sizes or {}
    out = filing.Outcome(joint_id=ready.joint_id,
                         inspection_id=ready.inspection_id)
    if not ready.files:
        out.steps.append(filing.Step('upload', False,
                                     'This joint has no files to send.'))
        return out

    short = [name for path, name in ready.files if path not in run.stored]
    if short:
        out.steps.append(filing.Step(
            f'upload {len(ready.files)} files', False,
            f'{len(short)} did not get there: ' + ', '.join(short[:3])
            + (' and others' if len(short) > 3 else '')))
        return out

    attached = [
        filing.attachment(name, run.stored[path],
                          sizes.get(path) or run.sizes.get(path) or 0)
        for path, name in ready.files]
    out.stored = [a['generatedFilename'] for a in attached]
    out.steps.append(filing.Step(
        f'uploaded {len(attached)} file{"" if len(attached) == 1 else "s"}',
        True))

    payload = filing.with_attachments(inspection, attached)
    ok, said = api.save_inspection(payload)
    out.steps.append(filing.Step('saved the inspection', ok, said))
    if not ok:
        return out

    # What Merit actually did with it, rather than what saving is supposed
    # to do. The first live run failed here with three 500s and no reason,
    # because the transition being asked for was decided in advance instead
    # of read off the record: an inspection already past DRAFT cannot be
    # moved to PENDING, and asking anyway is a refusal with no explanation.
    now = _status_of(api, ready.inspection_id)
    out.steps.append(filing.Step(
        f'saved as {filing.NAMES.get(now, now or "unknown")}', True))

    if now == filing.PENDING:
        out.steps.append(filing.Step(
            'already waiting to be confirmed', True))
        return out
    if now == filing.CONFIRMED:
        out.steps.append(filing.Step(
            'Merit left it confirmed. Nothing further was sent.', True))
        return out

    ok, said = api.change_inspection_status(ready.inspection_id,
                                            filing.PENDING)
    out.steps.append(filing.Step('submitted for confirming', ok, said))
    return out


def _status_of(api, inspection_id: str) -> Optional[int]:
    """
    The status Merit is holding an inspection at, as a number.

    Read back rather than assumed. Saving is said to drop an inspection into
    DRAFT; if that is ever untrue, or untrue for one kind of inspection, the
    next call asks for a transition that cannot happen and Merit answers with
    a 500 that explains nothing.
    """
    try:
        held = api.get_inspection_detail(inspection_id) or {}
    except Exception:                                         # noqa: BLE001
        return None
    body = held.get('data') if isinstance(held.get('data'), dict) else held
    if isinstance(body.get('inspection'), dict):
        body = body['inspection']
    raw = (body or {}).get('status')
    if isinstance(raw, dict):
        raw = raw.get('id')
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def confirm_now(api, inspection_ids: List[str]) -> List[Tuple[str, bool, str]]:
    """
    Confirm under the sign-in already in use.

    The second-person rule is a rule about the record rather than about who
    is sitting at the machine. When the approver is the person already signed
    in, saying so plainly is better than sending them to Merit to do the same
    thing by hand, and the record shows the same account either way.
    """
    out = []
    for one in inspection_ids:
        ok, said = api.change_inspection_status(one, filing.CONFIRMED)
        out.append((one, ok, said))
    return out


def take_off(api, inspection: Dict, inspection_id: str,
             stored: Optional[List[str]] = None) -> filing.Outcome:
    """
    Take NDT files off an inspection, and leave it where filing leaves it.

    The same three calls as filing, in the same order and for the same
    reasons: the whole record goes back with one node changed, saving drops
    it to DRAFT, and it is submitted for somebody else to confirm. A removal
    is a change to the record like any other and gets the same second pair of
    eyes.

    It is a deletion, not an unlinking. The record goes back with the
    attachment out of its component and its id in `attachmentsToDelete`,
    which is both halves of what Merit's own screen sends when somebody
    removes a file there.

    The record is read again immediately before this, which matters more here
    than it does for a filing: an attachment is asked for by the id Merit
    gave it, and this session only has those ids because it read them back.
    """
    out = filing.Outcome(joint_id='', inspection_id=inspection_id)
    going = filing.would_go(inspection, stored)
    if not going:
        out.steps.append(filing.Step(
            'remove', False, 'There is nothing in this inspection\'s NDT '
                             'section to remove.'))
        return out

    payload = filing.without_attachments(inspection, stored)
    ok, said = api.save_inspection(payload)
    out.steps.append(filing.Step(
        f'took off {len(going)} file{"" if len(going) == 1 else "s"}',
        ok, said))
    if not ok:
        return out

    now = _status_of(api, inspection_id)
    out.steps.append(filing.Step(
        f'saved as {filing.NAMES.get(now, now or "unknown")}', True))
    if now in (filing.PENDING, filing.CONFIRMED):
        return out
    ok, said = api.change_inspection_status(inspection_id, filing.PENDING)
    out.steps.append(filing.Step('submitted for confirming', ok, said))
    return out


class NotASecondPerson(Exception):
    """The approver signed in as the person who filed the scans."""


def confirm_as(inspection_ids: List[str], email: str, password: str,
               filed_by: str = '') -> List[Tuple[str, bool, str]]:
    """
    Confirm inspections under a second person's sign-in.

    A session of its own, from credentials used once. They are not stored,
    not logged and not put on the page state; the session is closed in every
    case, including the ones that raise.

    Refuses to run as the person who filed the scans. That is the whole
    purpose of the step: one person's word confirmed by another. Allowing the
    same sign-in through would leave a record saying two people agreed when
    one did, which is worse than having no second step at all.

    Gives back one (inspection id, went, what Merit said) per inspection
    rather than one answer for the lot, because a run of twenty can fail on
    the third and somebody has to know which.
    """
    from core.api_client import MeritAPIClient

    who = (email or '').strip()
    if not who or not password:
        raise NotASecondPerson('The approver has to sign in.')
    if filed_by and who.lower() == filed_by.strip().lower():
        raise NotASecondPerson(
            'These scans were filed by this account. Confirming needs a '
            'different person, which is the point of the step.')

    auth = AuthManager()
    try:
        # The password reaches AuthManager and goes no further. Nothing below
        # this line has it, and nothing logs it: the only thing said out loud
        # about this sign-in is the address.
        if not auth.login(who, password):
            raise NotASecondPerson(
                'Merit did not accept that sign-in.')
        logger.info(f"Confirming {len(inspection_ids)} inspection(s) as {who}")
        api = MeritAPIClient(auth)
        out = []
        for one in inspection_ids:
            ok, said = api.change_inspection_status(one, filing.CONFIRMED)
            out.append((one, ok, said))
        return out
    finally:
        auth.logout()
