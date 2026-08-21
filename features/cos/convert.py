"""
Turning a Word document into a PDF, on whatever the app is running on.

The generator drives Microsoft Word through COM, which is Windows only and is
the right thing on the machine these are written on today: Word lays the
template out exactly as the person who built it sees it.

On a Linux container there is no Word, and there was no second way. The code
read ``if output_pdf and word_app:`` -- so with no Word, asking for a PDF
produced no PDF, reported success, and left a run of certificates that looked
complete and had nothing in it. That is the worst shape a failure can take on a
document going to a customer.

LibreOffice converts the same file well enough for a certificate, which is a
form with fields filled in rather than a designed page, and it runs headless in
a container. It is used when Word is not there, and when neither is there the
run is refused and says so.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from core.logger import logger

#: What LibreOffice is called, across the distributions and installs it comes
#: in. Checked in this order and the first that exists is used.
SOFFICE_NAMES = ('soffice', 'libreoffice', 'soffice.bin')

#: Where a Windows install puts it, which is not on PATH.
SOFFICE_GUESSES = (
    r'C:\Program Files\LibreOffice\program\soffice.exe',
    r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
    '/usr/bin/soffice',
    '/usr/bin/libreoffice',
    '/opt/libreoffice/program/soffice',
)

#: Long enough for a slow first run, which loads the whole suite, and short
#: enough that a conversion that has hung does not hold a worker for ever.
TIMEOUT_SECONDS = 120


def word_available() -> bool:
    """Whether Microsoft Word can be driven here."""
    if os.name != 'nt':
        return False
    try:
        import win32com.client  # noqa: F401
        return True
    except Exception:
        return False


def soffice_path() -> Optional[str]:
    """Where LibreOffice is, or None."""
    for name in SOFFICE_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for guess in SOFFICE_GUESSES:
        if Path(guess).exists():
            return guess
    return None


def converter() -> str:
    """
    What will be used to make a PDF: 'word', 'libreoffice', or '' for neither.

    Word first where it is there, because the template was laid out in it.
    """
    if word_available():
        return 'word'
    return 'libreoffice' if soffice_path() else ''


def describe() -> str:
    """What to tell somebody about how their PDFs will be made."""
    return {'word': 'Microsoft Word',
            'libreoffice': 'LibreOffice',
            '': 'nothing on this machine'}[converter()]


def to_pdf(document, into=None) -> Optional[Path]:
    """
    Convert one Word document to a PDF beside it, with LibreOffice.

    Returns the PDF, or None with the reason logged. Converts into a directory
    of its own and then moves the result, because LibreOffice names the output
    after the input and would otherwise overwrite a PDF of the same name that
    a previous run had put there.
    """
    document = Path(document)
    into = Path(into) if into else document.parent
    binary = soffice_path()
    if not binary:
        logger.error("No LibreOffice on this machine, so no PDF can be made")
        return None
    if not document.exists():
        logger.error(f"{document.name} is not there to convert")
        return None

    into.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cos-pdf-') as workspace:
        command = [binary, '--headless', '--norestore', '--nolockcheck',
                   '--nodefault', '--nofirststartwizard',
                   '--convert-to', 'pdf', '--outdir', workspace, str(document)]
        try:
            finished = subprocess.run(command, capture_output=True,
                                      timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            logger.error(f"LibreOffice gave up on {document.name} after "
                         f"{TIMEOUT_SECONDS}s")
            return None
        except OSError as exc:
            logger.error(f"Could not run LibreOffice: {exc}")
            return None

        made = next(Path(workspace).glob('*.pdf'), None)
        if not made:
            detail = (finished.stderr or finished.stdout or b'').decode(
                'utf-8', 'replace').strip()
            logger.error(f"LibreOffice wrote no PDF for {document.name}"
                         + (f": {detail}" if detail else ''))
            return None

        destination = into / f'{document.stem}.pdf'
        try:
            shutil.move(str(made), str(destination))
        except OSError as exc:
            logger.error(f"Could not keep the PDF for {document.name}: {exc}")
            return None

    logger.info(f"Converted {document.name} with LibreOffice")
    return destination
