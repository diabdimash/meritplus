"""
The Word templates a certificate is generated from.

They come from two places and the difference matters. The ones committed to the
repository ship inside the image, so they come back with every deploy and are
the same for everybody. One added through the app is written to DATA_DIR, which
a deployment points at a mounted volume -- put it beside the committed ones
instead and it would be gone the next time the container was rebuilt, which is
exactly the trap the codes dictionary was in.

So: built in templates are read from the application, added ones from the data
directory, and both are offered together. An added template with the same name
as a built in one replaces it, which is how a supplied layout gets corrected
without touching the repository.

Removing an added template deletes it. Removing a built in one cannot delete
anything -- the file returns with the next deploy -- so it is recorded as
hidden and can be brought back.
"""

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

from docx import Document

from config.settings import settings
from core.logger import logger

#: What the generator fills in. A template carrying none of these produces a
#: certificate with every field blank, and nothing downstream would notice.
REQUIRED_PLACEHOLDERS = {
    'certNum', 'SerialNum', 'CustomerRefNum', 'BuoyRating', 'Zones',
    'IssueDate', 'NextInspectDate', 'Customer', 'Rig', 'RiserType', 'ProjectNo',
}

#: Word writes these while a document is open. They are not templates.
LOCK_PREFIX = '~$'

#: How a placeholder is written, matching what the generator substitutes:
#: #certNum#, and the case modified forms #Customer@u#, @l and @p. Checking for
#: the plain form alone would call a template that uses only modified fields
#: empty, and refuse a document that works.
PLACEHOLDER = re.compile(r'#([^#@]+)(?:@[ulp])?#', re.IGNORECASE)


class TemplateProblem(ValueError):
    """A file that cannot be used as a template, and why."""


@dataclass(frozen=True)
class Template:
    """One template, and where it came from."""
    name: str
    path: Path
    built_in: bool

    @property
    def size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return 0

    @property
    def origin(self) -> str:
        return 'Built in' if self.built_in else 'Added'


def shipped_dir() -> Path:
    """Committed to the repository, and so inside the image."""
    return settings.BASE_DIR / 'cos_templates'


def added_dir() -> Path:
    """Written at runtime, and so on the volume a deployment mounts."""
    return settings.DATA_DIR / 'cos_templates'


def _hidden_file() -> Path:
    return settings.DATA_DIR / 'hidden_templates.json'


def _docx_in(folder: Path) -> List[Path]:
    if not folder.exists():
        return []
    return sorted((path for path in folder.glob('*.docx')
                   if not path.name.startswith(LOCK_PREFIX) and path.is_file()),
                  key=lambda path: path.name.casefold())


def hidden() -> Set[str]:
    """Built in templates somebody has removed."""
    try:
        if _hidden_file().exists():
            names = json.loads(_hidden_file().read_text(encoding='utf-8'))
            return {str(name) for name in names}
    except Exception as exc:
        logger.error(f"Could not read the hidden template list: {exc}")
    return set()


def _write_hidden(names: Set[str]):
    _hidden_file().parent.mkdir(parents=True, exist_ok=True)
    _hidden_file().write_text(json.dumps(sorted(names), indent=2),
                              encoding='utf-8')


def available() -> List[Template]:
    """
    Every template that can be generated from, added ones first on a clash.

    A name in both places is one template: the added file, because replacing a
    supplied layout by uploading a corrected one under the same name is the
    only way to change a built in template on a host where the repository is
    not editable.
    """
    found: Dict[str, Template] = {}
    for path in _docx_in(shipped_dir()):
        found[path.name] = Template(path.name, path, built_in=True)
    for path in _docx_in(added_dir()):
        found[path.name] = Template(path.name, path, built_in=False)

    out_of_sight = hidden()
    return [template for name, template in sorted(found.items(),
                                                  key=lambda item: item[0].casefold())
            if not (template.built_in and name in out_of_sight)]


def names() -> List[str]:
    return [template.name for template in available()]


def path_for(name: str) -> Optional[Path]:
    """Where to read a template from, or None if it is not one that is offered."""
    wanted = str(name or '').strip()
    for template in available():
        if template.name == wanted:
            return template.path
    return None


def hidden_built_ins() -> List[Template]:
    """Built in templates currently removed, so they can be brought back."""
    out_of_sight = hidden()
    return [Template(path.name, path, built_in=True)
            for path in _docx_in(shipped_dir()) if path.name in out_of_sight]


# -- checking one ----------------------------------------------------------

def placeholders_in(path) -> Set[str]:
    """Every placeholder a document carries, wherever it is written."""
    document = Document(str(path))
    pieces = [para.text for para in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            pieces.extend(cell.text for cell in row.cells)
    for section in document.sections:
        for part in (section.header, section.footer):
            pieces.extend(para.text for para in part.paragraphs)

    text = '\n'.join(pieces)
    written = {found.strip().casefold() for found in PLACEHOLDER.findall(text)}
    return {field for field in REQUIRED_PLACEHOLDERS
            if field.casefold() in written}


def check(path, name: Optional[str] = None) -> Set[str]:
    """
    Read a candidate template and give back what it fills in.

    `name` is what to call it, which is not always what it is called on disk:
    an upload is checked while still under a holding name, and checking the
    holding name's extension refused every file that was offered.

    Raises `TemplateProblem` with something a person can act on. A template
    that carries none of the placeholders generates a certificate with every
    field blank, which looks like a certificate and is not one.
    """
    path = Path(path)
    called = str(name or path.name)
    if Path(called).suffix.lower() != '.docx':
        raise TemplateProblem(
            f'{called} is not a Word document. A template has to be .docx; '
            f'Word saves one with File, Save As.')
    try:
        found = placeholders_in(path)
    except Exception as exc:
        raise TemplateProblem(
            f'{called} could not be opened as a Word document: {exc}')

    if not found:
        raise TemplateProblem(
            f'{called} carries none of the fields a certificate is built '
            f'from. They are written like #certNum# and #SerialNum#, and this '
            f'document has none of them.')
    return found


def missing_from(found: Set[str]) -> List[str]:
    """Which fields a template leaves out. Worth saying, not worth refusing."""
    return sorted(REQUIRED_PLACEHOLDERS - set(found))


# -- changing the set ------------------------------------------------------

def add(name: str, content: bytes) -> Template:
    """
    Keep an uploaded template. Raises `TemplateProblem` if it is not one.

    Written to the data directory rather than beside the built in ones, so it
    survives a deploy on a host that mounts a volume for it.
    """
    filename = Path(str(name or '')).name.strip()
    if not filename:
        raise TemplateProblem('That upload has no filename')

    # Refused before anything is written when the name alone settles it.
    if Path(filename).suffix.lower() != '.docx':
        raise TemplateProblem(
            f'{filename} is not a Word document. A template has to be .docx; '
            f'Word saves one with File, Save As.')

    added_dir().mkdir(parents=True, exist_ok=True)
    destination = added_dir() / filename

    # Checked where it will live, then kept or removed. python-docx reads a
    # file, and writing it first is what makes the check the real one.
    holding = destination.with_suffix(destination.suffix + '.checking')
    try:
        holding.write_bytes(content)
        check(holding, name=filename)
        holding.replace(destination)
    except TemplateProblem:
        holding.unlink(missing_ok=True)
        raise
    except OSError as exc:
        holding.unlink(missing_ok=True)
        raise TemplateProblem(f'Could not save {filename}: {exc}')

    # Adding one under a built in name un-hides it: the name is on offer again
    # and it would be odd for it to stay on the removed list.
    out_of_sight = hidden()
    if filename in out_of_sight:
        _write_hidden(out_of_sight - {filename})

    logger.info(f"Added COS template {filename}")
    return Template(filename, destination, built_in=False)


def remove(name: str):
    """
    Take a template out of the list.

    An added one is deleted. A built in one is recorded as hidden instead,
    because deleting the file would achieve nothing: it is part of the image
    and comes back with the next deploy.
    """
    wanted = Path(str(name or '')).name.strip()
    if not wanted:
        raise TemplateProblem('No template named')

    added = added_dir() / wanted
    if added.exists():
        try:
            added.unlink()
            logger.info(f"Removed added COS template {wanted}")
        except OSError as exc:
            raise TemplateProblem(f'Could not remove {wanted}: {exc}')
        return

    if (shipped_dir() / wanted).exists():
        _write_hidden(hidden() | {wanted})
        logger.info(f"Hid built in COS template {wanted}")
        return

    raise TemplateProblem(f'There is no template named {wanted}')


def restore(name: str):
    """Put a hidden built in template back on the list."""
    wanted = Path(str(name or '')).name.strip()
    out_of_sight = hidden()
    if wanted in out_of_sight:
        _write_hidden(out_of_sight - {wanted})
        logger.info(f"Restored built in COS template {wanted}")


def copy_out(name: str, destination: Path) -> Path:
    """A copy of a template, for somebody to edit and upload again."""
    source = path_for(name)
    if not source:
        raise TemplateProblem(f'There is no template named {name}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination
