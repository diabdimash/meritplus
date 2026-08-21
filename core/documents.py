"""
Reading text out of a document.

Two features need this and neither may import the other, so it lives here. The
certificate reader pulls dates and numbers out of a PDF it generated; the data
book uploader reads a PDF somebody else generated, looking for a serial it
recognises.

Page by page rather than all at once, because a data book runs to hundreds of
pages and only the first few are worth reading to find out whose it is, and
because saying "page 3" is more use than saying "somewhere in the document".
"""

from pathlib import Path
from typing import List, Optional

from core.logger import logger


def pages_of(path, limit: Optional[int] = None) -> List[str]:
    """
    The text of each page, in order. Empty list if it cannot be read.

    `limit` stops after that many pages. A data book is mostly inspection
    records; whose it is appears on the cover.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        if suffix == '.pdf':
            from pypdf import PdfReader
            found = []
            for index, page in enumerate(PdfReader(str(path)).pages):
                if limit is not None and index >= limit:
                    break
                found.append(page.extract_text() or '')
            return found
        if suffix in ('.docx', '.doc'):
            from docx import Document
            document = Document(str(path))
            parts = [para.text for para in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
            return ['\n'.join(parts)]
    except Exception as exc:
        logger.error(f"Could not read {path.name}: {exc}")
    return []


def text_of(path, limit: Optional[int] = None) -> str:
    """The whole document as one string, or '' if it cannot be read."""
    return '\n'.join(pages_of(path, limit))
