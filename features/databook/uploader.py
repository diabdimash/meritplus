"""
Data books, filed against the joint they belong to.

A data book is a library document like a certificate is, told apart only by its
attachment type, so everything about talking to Merit -- uploading the file,
building the document, posting it -- is the shared client's and not this
module's. This had its own copy of all of it, which is why the fixes made to
the certificate path (retries, timeouts, a roster read once rather than once
per file) had never reached data books.

What is left here is what is actually particular to a data book: which kind
of data book Merit is told it is, and that it neither expires nor supersedes
anything. Which joint a file belongs to is decided before this is reached, by
features/databook/identify.py, and arrives as a riser id.
"""

from typing import Tuple

from core.api_client import MeritAPIClient
from core.auth import AuthManager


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

    def __init__(self, auth_manager: AuthManager):
        self.auth_manager = auth_manager
        self.merit = MeritAPIClient(auth_manager)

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
