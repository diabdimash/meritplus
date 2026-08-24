"""
Data books, filed against the joint they belong to.

A data book is a library document like a certificate is, told apart only by its
attachment type, so everything about talking to Merit -- uploading the file,
building the document, posting it, finding the joint -- is the shared client's
and not this module's. This had its own copy of all four, which is why the
fixes made to the certificate path (retries, timeouts, a roster read once
rather than once per file, a serial matched with its punctuation stripped)
had never reached data books.

What is left here is what is actually particular to a data book: reading the
serial out of a filename, and being willing to accept a shortened serial.
"""

import os
import re
from typing import Dict, List, Optional, Tuple

from core.api_client import MeritAPIClient
from core.auth import AuthManager
from core.logger import logger
from domain.serials import same_serial, strip_dashes


#: The document types Merit calls a data book, and what it calls them. Which
#: one a file is filed under is the person's to choose: this app filed every
#: data book as 4, Re-Manufacture, which is a particular kind rather than the
#: usual one, and nothing on screen said so.
DATA_BOOK_TYPES = {
    '2': 'Riser Data Book',
    '4': 'Re-Manufacture Data Book',
    '12': 'Bolt / Insert Data Book',
}

#: What a data book is unless somebody says otherwise. The ordinary kind.
DEFAULT_DATA_BOOK_TYPE = '2'


class DataBookUploader:
    """Files data books against risers, one site at a time."""

    #: How a serial is written into a data book's filename. Ordered longest
    #: first: the short forms match inside the long ones, so trying them the
    #: other way round reads half a serial out of a name that carries all of it.
    #:
    #: Each ends in (?!\d) so a pattern cannot stop in the middle of a longer
    #: number. Without it, 20091483-10450 read as 20091483-1045 -- a serial one
    #: digit short, which matches no riser and reads as a joint Merit has not
    #: got rather than as a name this could not parse.
    SERIAL_PATTERNS = [
        r'SN-(\d{8}-\d{3}-\d{5})(?!\d)',   # SN-XXXXXXXX-XXX-XXXXX
        r'(\d{8}-\d{3}-\d{5})(?!\d)',      # the same without the SN
        r'SN-(\d{8}-\d{5})(?!\d)',          # SN-XXXXXXXX-XXXXX
        r'(\d{8}-\d{5})(?!\d)',
        r'SN-(\d{8}-\d{3,4})(?!\d)',        # SN-XXXXXXXX-XXX or XXXX
        r'(\d{8}-\d{3,4})(?!\d)',
    ]

    def __init__(self, auth_manager: AuthManager):
        self.auth_manager = auth_manager
        self.merit = MeritAPIClient(auth_manager)

    # -- reading the filename ---------------------------------------------

    def extract_serial_from_filename(self, filename: str) -> Optional[str]:
        """
        The serial a data book is for, read out of its name.

        None rather than a guess when the name carries none. Filing a document
        against the wrong riser is silent and permanent, so a name this cannot
        read is one to report and skip.
        """
        try:
            for pattern in self.SERIAL_PATTERNS:
                match = re.search(pattern, filename)
                if match:
                    serial = match.group(1)
                    logger.debug(f"Read serial {serial!r} from {filename!r}")
                    return serial
            logger.warning(f"Could not read a serial from filename: {filename}")
            return None
        except Exception as exc:
            logger.error(f"Error reading serial from filename: {exc}")
            return None

    # -- finding the joint -------------------------------------------------

    def find_riser_by_serial(self, site_id: str,
                             serial_number: str) -> Optional[Dict]:
        """
        The riser this data book belongs to.

        Tried exactly first, punctuation aside, which is how a certificate is
        matched and the only match that is certainly right.

        Failing that, a data book names a serial Merit holds only part of --
        ``11053607-001-76192`` in the filename against ``11053607`` on the
        riser -- and a partial match is accepted, but only when exactly one
        riser on the site matches. It used to take the first of however many
        matched, which on a site where several joints share the first eight
        digits filed the book against whichever came back first.
        """
        if not serial_number:
            return None
        if not self.auth_manager.is_authenticated():
            logger.error("Not signed in to Merit")
            return None

        exact = self.merit.find_riser_by_serial(site_id, serial_number)
        if exact:
            return exact

        partial = self._partial_matches(site_id, serial_number)
        if len(partial) == 1:
            found = partial[0]
            logger.info(f"Serial {serial_number} matched riser "
                        f"{found['serialNumber']} on part of the number alone")
            return found
        if partial:
            logger.warning(
                f"Serial {serial_number} matches {len(partial)} risers on this "
                f"site on part of the number "
                f"({', '.join(r['serialNumber'] for r in partial)}). "
                f"Refusing rather than choosing one.")
        return None

    def _partial_matches(self, site_id: str, serial_number: str) -> List[Dict]:
        """Risers whose serial is a leading or trailing part of this one."""
        pieces = {strip_dashes(part) for part in str(serial_number).split('-')}
        pieces = {piece for piece in pieces if len(piece) >= 4}
        if not pieces:
            return []

        found = []
        for riser in self.merit.risers_on_site(site_id):
            held = str(riser.get('serialNumber') or '').strip()
            if any(same_serial(held, piece) for piece in pieces):
                found.append({
                    'id': riser['id'],
                    'serialNumber': held,
                    'jointNumber': str(riser.get('jointNumber') or '').strip(),
                    'status': (riser.get('status') or {}).get('id', 'N/A'),
                    'rig_name': (riser.get('rig') or {}).get('name', 'N/A'),
                })
        return found

    # -- filing it ---------------------------------------------------------

    def create_data_book(self, riser_id: str, site_id: str, file_path: str,
                         document_number: str, issued_by: str = '',
                         issue_date=None,
                         attachment_type: str = DEFAULT_DATA_BOOK_TYPE
                         ) -> Tuple[bool, str]:
        """
        Record one data book against a riser.

        `attachment_type` is which of Merit's data book types this is, and it
        is chosen rather than fixed. Every data book this app filed went in as
        4, Re-Manufacture -- a particular kind, not the usual one -- and Merit
        counts the three separately, so they landed in the wrong bucket with
        nothing on screen to show it.

        A data book does not expire and does not supersede anything, so it
        carries no expiry and is not marked as the certificate in force.
        """
        return self.merit.file_library_document(
            file_path,
            riser_id=riser_id, site_id=site_id,
            number=document_number,
            attachment_type=str(attachment_type or DEFAULT_DATA_BOOK_TYPE),
            issued_by=issued_by,
            issue_date=issue_date,
            expiry_date=None,
            is_current=False,
        )

    def upload_databook(self, file_path: str, serial_number: str, site_id: str,
                        issued_by: str = '',
                        attachment_type: str = DEFAULT_DATA_BOOK_TYPE
                        ) -> Tuple[bool, str, Optional[Dict]]:
        """
        Find the joint and file the book against it.

        Returns whether it went, why not if it did not, and the riser it was
        filed against so the page can name the joint rather than the serial.
        """
        try:
            riser_info = self.find_riser_by_serial(site_id, serial_number)
            if not riser_info:
                return False, f"No riser {serial_number} on that site", None

            # The filename, less its extension. A data book has no number of
            # its own the way a certificate does.
            document_number = os.path.splitext(os.path.basename(file_path))[0]

            sent, why = self.create_data_book(
                riser_id=riser_info['id'], site_id=site_id,
                file_path=file_path, document_number=document_number,
                issued_by=issued_by, attachment_type=attachment_type)
            return (True, '', riser_info) if sent else (False, why, riser_info)

        except Exception as exc:
            logger.error(f"Upload workflow error: {exc}")
            return False, str(exc), None
