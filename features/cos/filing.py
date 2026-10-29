"""
Putting finished certificates into Merit, which is the part that cannot be
taken back.

The app files certificates by two routes -- ones somebody uploaded, and ones
it has just generated from a joint list -- and the two were written
separately, inside the page, each in a closure inside an async handler. They
did the same four things in the same order:

    find the riser by its serial, on the site in hand
    work out what number Merit records the document under
    read the revision out of the certificate number
    send it, and keep what Merit said rather than only that it said no

Nothing of that is about a screen, and none of it could be tested: the only
way in was a function that created a job first. `find_riser_by_serial` has
tests. `file_library_document` has tests. What decided *which riser gets
which document* had none, and features/cos/reader.py opens by saying a
certificate filed against the wrong riser is silent, permanent, and
discovered by a customer.

The job, the progress bar and the spinner stay in the page. This takes a
list and a callback and returns what happened to each one.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import ATTACHMENT_CERTIFICATE
from features.cos import naming


@dataclass
class ToFile:
    """One document, and everything Merit has to be told about it."""

    #: What to call it in a progress message or a refusal. The file's name.
    name: str

    #: The file itself.
    document: Path

    #: Which riser this belongs to. Looked up on the site being filed against.
    serial: str

    #: Its own number, which is also where the revision is read from.
    certificate_number: str

    #: The customer reference, which is what Merit records the document
    #: under when that is the column chosen.
    #:
    #: It is the joint number. One field, two names for it: fill.py declares
    #: `SERIAL, JOINT = 'SerialNum', 'CustomerRefNum'` and writes Merit's
    #: jointNumber straight into that column, so the joint list, the printed
    #: certificate and Merit all carry the same value under three different
    #: headings. Worth knowing before reading the two routes below as though
    #: they disagreed.
    reference: str = ''

    #: Which of the riser's fields to read the reference from instead, for a
    #: document that does not carry one: a domain.Riser attribute, which for
    #: the customer reference is `joint_number`.
    #:
    #: Filing uploaded certificates uses this, because reader.Certificate
    #: reads the customer reference off the document and then does not keep
    #: it. Same number either way; reading it from Merit at filing time has
    #: the small advantage of being current, where a joint list can be months
    #: old or hand-edited.
    reference_from_riser: str = ''

    issue_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None


@dataclass
class Outcome:
    """What became of one of them."""

    item: ToFile
    filed: bool
    #: Merit's own words when it refused, or why this never reached Merit.
    said: str = ''


@dataclass
class Filed:
    """What became of all of them."""

    outcomes: List[Outcome] = field(default_factory=list)

    @property
    def filed(self) -> int:
        return sum(1 for o in self.outcomes if o.filed)

    @property
    def refused(self) -> int:
        return sum(1 for o in self.outcomes if not o.filed)

    @property
    def reasons(self) -> List[str]:
        """One line per refusal, named, for a run that has to report itself."""
        return [f'{o.item.name}: {o.said}'
                for o in self.outcomes if not o.filed]

    @property
    def filed_names(self) -> List[str]:
        """Named rather than counted, so a run resumed knows what it sent."""
        return [o.item.name for o in self.outcomes if o.filed]


def document_number(choices: Dict, *, certificate_number: str = '',
                    serial: str = '', reference: str = '') -> str:
    """
    What Merit records this document's number as.

    Empty when the column chosen is empty for this joint. The caller refuses
    that row rather than quietly falling back to the certificate number: a
    document filed under a number nobody chose is only ever found by somebody
    searching for the number they expected and getting nothing back.
    """
    source = choices.get('number_source') or 'certNum'
    if source == 'SerialNum':
        return str(serial or '').strip()
    if source == 'CustomerRefNum':
        return str(reference or '').strip()
    return str(certificate_number or '').strip()


#: Told how far along a run is: (position, total, name). The page draws it.
Told = Optional[Callable[[int, int, str], None]]


def file_all(api, items: Sequence[ToFile], *, site_id: str, choices: Dict,
             told: Told = None) -> Filed:
    """
    File each of them against the riser carrying its serial on that site.

    Runs on a worker thread. It is handed an API client rather than making
    one, and reports progress through `told` rather than knowing what a job
    is, so that none of this has to be reached through the page to be run.

    One refusal never stops the rest: a run of sixty where one serial is not
    on the site should file the fifty-nine.
    """
    out = Filed()
    for position, item in enumerate(items, start=1):
        if told:
            told(position, len(items), item.name)
        out.outcomes.append(_file_one(api, item, site_id=site_id,
                                      choices=choices))
    return out


def _attribute(name: str) -> str:
    """
    A riser field named as a domain.Riser attribute.

    Temporary: features/cos/page.py still names the field the way Merit's
    row spells it, from when `find_riser_by_serial` handed back that row.
    Its camelCase is the attribute's snake_case, so it is translated rather
    than refused. Goes once the page says `joint_number` itself.
    """
    return re.sub(r'(?<=[a-z0-9])([A-Z])', r'_\1', name).lower()


def _file_one(api, item: ToFile, *, site_id: str, choices: Dict) -> Outcome:
    riser = api.find_riser_by_serial(site_id, item.serial)
    if not riser:
        # Merit's own roster leaves out scrapped and not-in-programme joints,
        # so this is already where a certificate for one is stopped. Asking
        # why turns "no riser on that site", which sends somebody to check
        # the site, into the reason it actually was.
        say = getattr(api, 'why_no_riser', None)
        return Outcome(item, False, say(site_id, item.serial) if say else
                       f'No riser {item.serial} on that site. Check the site '
                       f'is the one this joint belongs to.')

    # Checked again here although the gate upstream stops it, because the
    # cost of being wrong is a certificate dated today on a customer's joint,
    # which nothing downstream would ever query.
    if not item.issue_date or not item.expiry_date:
        return Outcome(item, False, 'Its dates do not read as dates')

    reference = item.reference
    if not reference and item.reference_from_riser:
        reference = str(getattr(riser, _attribute(item.reference_from_riser),
                                '') or '')

    number = document_number(choices,
                             certificate_number=item.certificate_number,
                             serial=item.serial, reference=reference)
    if not number:
        return Outcome(item, False,
                       'Nothing to file it under: the column chosen for the '
                       'document number is empty for this joint.')

    parsed = naming.parse(item.certificate_number)
    sent, why = api.file_library_document(
        item.document,
        riser_id=riser.id, site_id=site_id,
        number=number, attachment_type=ATTACHMENT_CERTIFICATE,
        issue_date=item.issue_date, expiry_date=item.expiry_date,
        issued_by=choices['issued_by'],
        is_current=choices['is_current'],
        revision=int(parsed.revision) if parsed else 1)
    return Outcome(item, bool(sent), 'Filed in Merit' if sent else why)
