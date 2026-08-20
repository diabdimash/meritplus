"""
Certificate numbers: how one is built, and how one is read back.

The number is the certificate's identity. It is on the document, it is the
filename, and it is what the certificate is filed under in Merit, so all three
have to agree.

The shape came from the spreadsheet formula that produced it by hand::

    ="1001-DAQ-"&SUBSTITUTE(E79,"-","")&"-"&SUBSTITUTE(C79,"-","")&"-26-1"

which is::

    {customer}-{rig}-{joint}-{serial}-{yy}-{revision}
     1003       AMS   AMS087  2009148510613  26  2

The two SUBSTITUTE calls matter more than they look. Dashes are stripped from
the joint number and from the serial, so the number always has exactly six
segments and can be split apart again. It also means the serial in a
certificate number is *not* the serial in Merit: Merit holds ``11053607-001``
and the certificate says ``11053607001``. Anything matching one against the
other has to compare them stripped, which is what `same_serial` is for.

Reading a number back is what makes it possible to upload certificates this app
did not generate: the filename carries the customer, the rig, the joint and the
serial, and only the dates have to come from inside the document.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

#: What generate_bulk puts in front of the certificate number when naming a file.
FILE_PREFIX = 'COS Letter_'

#: Six segments: customer, rig, joint, serial, two digit year, revision.
_PATTERN = re.compile(
    r'^(?P<customer>[A-Za-z0-9]+)-(?P<rig>[A-Za-z0-9]+)-(?P<joint>[A-Za-z0-9]+)'
    r'-(?P<serial>[A-Za-z0-9]+)-(?P<year>\d{2})-(?P<revision>\d+)$'
)


def strip_dashes(value) -> str:
    """
    A joint number or serial as it appears inside a certificate number.

    The spreadsheet did this with SUBSTITUTE(x,"-",""). Any whitespace goes too,
    because a serial pasted out of Merit sometimes carries a trailing space and
    that would otherwise produce a different number for the same joint.
    """
    return re.sub(r'[\s-]+', '', str(value or ''))


def same_serial(one, other) -> bool:
    """
    Whether two serials are the same joint, ignoring how they are punctuated.

    Merit holds ``11053607-001-76192``; a certificate number and therefore a
    filename holds ``1105360700176192``. Comparing them literally finds nothing.
    """
    return (strip_dashes(one).casefold() == strip_dashes(other).casefold()
            and strip_dashes(one) != '')


@dataclass(frozen=True)
class CertificateNumber:
    """A certificate number taken apart."""

    customer: str
    rig: str
    joint: str
    serial: str
    year: str
    revision: str

    def __str__(self) -> str:
        return (f'{self.customer}-{self.rig}-{self.joint}-'
                f'{self.serial}-{self.year}-{self.revision}')

    @property
    def filename_stem(self) -> str:
        return f'{FILE_PREFIX}{self}'


def build(customer_code: str, rig_code: str, joint, serial,
          year=None, revision: int = 1) -> str:
    """
    A certificate number.

    `year` is the two digit year the certificate is issued in, defaulting to
    this one; `revision` counts re issues of the same certificate and starts at
    one. Both are supplied rather than derived from the inspection date, because
    a certificate re issued in January for an inspection last November carries
    the year it was written.
    """
    if year is None:
        year = datetime.now().year
    two_digit = f'{int(year) % 100:02d}'
    return (f'{customer_code}-{rig_code}-{strip_dashes(joint)}-'
            f'{strip_dashes(serial)}-{two_digit}-{int(revision)}')


def parse(text) -> Optional[CertificateNumber]:
    """
    A certificate number taken from a string, or None if it is not one.

    Accepts the bare number, the filename this app writes, and a filename with
    an extension, because the same string arrives from all three places.
    """
    candidate = str(text or '').strip()
    if not candidate:
        return None

    # Drop a directory, an extension, and the "COS Letter_" the generator adds.
    candidate = candidate.replace('\\', '/').rsplit('/', 1)[-1]
    candidate = re.sub(r'\.(pdf|docx?|xlsx?)$', '', candidate, flags=re.IGNORECASE)
    if candidate.upper().startswith(FILE_PREFIX.upper()):
        candidate = candidate[len(FILE_PREFIX):]
    candidate = candidate.strip()

    match = _PATTERN.match(candidate)
    if not match:
        return None
    return CertificateNumber(**match.groupdict())


def serial_from_filename(name) -> str:
    """
    The serial a file is for, read out of its name.

    Returns '' rather than a guess when the name is not a certificate number.
    Uploading a document against the wrong riser is silent and permanent, so a
    name this cannot read is a file to skip and report, not one to interpret.
    """
    parsed = parse(name)
    return parsed.serial if parsed else ''
