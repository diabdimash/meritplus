"""
Running a joint's scans up to Merit, in the order Merit accepts them.

`filing` works out what to send; this sends it. Kept apart because one is
arithmetic over dictionaries and the other reaches the customer's asset
system, and the two want completely different care taken over them.

The order is fixed and every step is reported on its own:

    1  upload      each file, one call each, giving back the name Merit
                   stored it under
    2  save        the whole inspection with the attachments added, which
                   drops it to DRAFT
    3  submit      DRAFT to PENDING
    4  confirm     PENDING to CONFIRMED, under a second person's sign-in

Step 4 is deliberately not part of the run. The point of it is that somebody
other than the person who filed the scans looked at them and said yes, and a
tool that does both halves itself has not recorded a second opinion, it has
recorded one person pressing a button twice. So `send` stops at PENDING and
`confirm_as` is a separate call that takes a different sign-in.

Nothing is saved unless every file went up. A half-filed inspection that
reports itself as filed is the failure that costs a return trip offshore, and
it is worth leaving a few unreferenced uploads behind on Merit to avoid it.

The approver's credentials are used to make one session and are never stored,
never logged and never put on the page state. They exist for the length of
this call.
"""

from typing import Callable, Dict, List, Optional, Tuple

from core.auth import AuthManager
from core.logger import logger
from features.ndt import filing


def send(api, inspection: Dict, ready: filing.Ready,
         bytes_for: Callable[[str], Optional[bytes]],
         sizes: Optional[Dict[str, int]] = None) -> filing.Outcome:
    """
    Upload the files, write the record, and submit it for confirming.

    `bytes_for` is asked for one file's content at a time rather than handed
    a folder: the bytes come from the browser that dropped them and were
    never on this machine, and holding a campaign's worth of them at once is
    not something to do for the sake of a tidier signature.

    Stops at PENDING. Confirming is somebody else's to do.
    """
    sizes = sizes or {}
    out = filing.Outcome(joint_id=ready.joint_id,
                         inspection_id=ready.inspection_id)
    if not ready.files:
        out.steps.append(filing.Step('upload', False,
                                     'This joint has no files to send.'))
        return out

    attached = []
    for path, name in ready.files:
        blob = bytes_for(path)
        if not blob:
            out.steps.append(filing.Step(
                f'upload {name}', False,
                'The file could not be read from the browser. Drop the '
                'folder again and retry.'))
            return out
        stored = api.upload_inspection_file(name, blob)
        if not stored:
            out.steps.append(filing.Step(
                f'upload {name}', False, 'Merit would not take the file.'))
            return out
        out.stored.append(stored)
        attached.append(filing.attachment(name, stored,
                                          sizes.get(path) or len(blob)))
    out.steps.append(filing.Step(
        f'uploaded {len(attached)} file{"" if len(attached) == 1 else "s"}',
        True))

    payload = filing.with_attachments(inspection, attached)
    ok, said = api.save_inspection(payload)
    out.steps.append(filing.Step('saved the inspection', ok, said))
    if not ok:
        return out

    ok, said = api.change_inspection_status(ready.inspection_id,
                                            filing.PENDING)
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
