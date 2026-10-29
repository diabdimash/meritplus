"""
The two dictionaries a certificate is named from.

A certificate number opens with a customer code and a rig abbreviation:
``1003-AMS-...`` is Constellation on the Amaralina Star. Neither code appears
anywhere in Merit, so they cannot be derived; they are agreed with the customer
and they change when a rig moves or a new customer is signed.

Each entry holds two things, because a rig has two names. Merit calls one rig
"Noble Venturer Offshore", and that is the name the site search has to use,
but the certificate says "Venturer" and nothing about how Merit files its sites
belongs on a document sent to a customer. The key is Merit's name; the label is
what gets printed. Where they are the same the label is left out, so an entry
stays a plain code until somebody needs it not to be, and a file written before
any of this reads back unchanged.

That is why they live in a file the page can edit rather than in this source.
Adding a rig should not need a deployment.

Nothing is ever guessed. An unknown customer or rig stops the fill and says so,
because a certificate carrying a code invented by this app is worse than no
certificate at all: it looks right, it goes to a client, and nothing about it
reads as wrong until someone tries to find it by number.
"""

import json
import re
import threading
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, Mapping, Optional

from config.settings import settings
from core.logger import logger

#: Where the dictionaries live. Beside the site cache rather than in the source
#: tree, so editing them is data and not a code change.
#:
#: Under DATA_DIR, which a deployment points at a mounted volume. Left inside
#: the application, a dictionary somebody edited in the app would go back to
#: the built-in defaults on the next redeploy, and nothing would say so.
CODES_FILE = settings.DATA_DIR / 'cos_codes.json'

#: Where it used to live. Read once if DATA_DIR has none yet, so pointing
#: DATA_DIR somewhere new carries the existing dictionary across instead of
#: starting again from the defaults.
LEGACY_CODES_FILE = settings.BASE_DIR / 'config' / 'cos_codes.json'

#: What the file starts as. Seeded only with pairings this repository can
#: evidence: the two customer codes were given directly, and each rig code
#: appears in a certificate number on a document in cos_templates or is named in
#: features/disposition/cvd.py. Everything else is for the user to add.
DEFAULTS: Dict[str, Dict[str, str]] = {
    'customers': {
        'Transocean': '1001',
        'Constellation': '1003',
        # Added from the codes actually in use, so a container without a
        # volume still starts with the customers this is used for rather than
        # a subset of them.
        'Noble': '1009',
    },
    # Keyed on a Merit site, exactly as Merit names it. A rig is a site: the
    # site is what holds the joints and what a certificate is filed against, so
    # a code that is not attached to one cannot be used for either.
    #
    # One rig can be several sites -- Corcovado is three, offshore and two
    # onshore -- and they share a code and a printed name while holding
    # different joints. That is why each is its own entry rather than one entry
    # for a name derived by cutting the location off: derived that way,
    # fourteen of this roster's rigs collapsed into seven, and the fill silently
    # searched whichever of them came first.
    'rigs': {
        'Deepwater Aquila': 'DAQ',
        'Deepwater Corcovado - Offshore':
            {'code': 'CVD', 'name': 'Deepwater Corcovado'},
        'Deepwater Corcovado - Onshore Ex Paros':
            {'code': 'CVD', 'name': 'Deepwater Corcovado'},
        'Deepwater Corcovado - Onshore Brazil (Uninspected)':
            {'code': 'CVD', 'name': 'Deepwater Corcovado'},
        'Constellation Amaralina Star': {'code': 'AMS', 'name': 'Amaralina Star'},
        'Constellation Brava Star': {'code': 'BVS', 'name': 'Brava Star'},
    },
}


@dataclass(frozen=True)
class Code:
    """What a name is worth on a certificate: its code, and how it is printed."""
    code: str
    label: str

    def as_stored(self, name: str):
        """A plain code where the label adds nothing, otherwise both."""
        return (self.code if self.label == name
                else {'code': self.code, 'name': self.label})


_lock = threading.RLock()
_cache: Optional[Dict[str, Dict[str, Code]]] = None


class UnknownCode(LookupError):
    """A customer or rig with no agreed code. Never substituted for a guess."""


class InvalidCode(ValueError):
    """A code that cannot be a segment of a certificate number."""


#: What a code may be: letters and digits, and not many of them.
#:
#: Read off the number it goes into. A certificate number is six segments joined
#: by dashes, and naming.parse splits it apart again on exactly that, with each
#: segment letters and digits only. A code with a dash in it builds a number
#: that cannot be read back, and the upload of existing certificates skips it as
#: not a certificate at all. Anything else -- a space, a quote, an angle bracket
#: -- has no place on a document sent to a customer, and the dictionary is
#: shown on a page every signed-in user opens, so it is not somewhere markup
#: may be kept.
_CODE_SHAPE = re.compile(r'^[A-Za-z0-9]{1,16}$')


def check_code(code: str, name: str = '') -> str:
    """
    The code, stripped, or InvalidCode saying what is wrong with it.

    Said in the words the editor shows, because that is where it is read.
    """
    code = str(code or '').strip()
    if not _CODE_SHAPE.match(code):
        whose = f' for {name}' if name else ''
        raise InvalidCode(
            f"The code{whose} can only be letters and digits, at most 16 of "
            f"them: it becomes part of the certificate number, which is split "
            f"on its dashes when it is read back.")
    return code


def _entry(name: str, value) -> Code:
    """
    One entry, however the file spells it.

    A bare string is a code with no separate label, which is what every entry
    was before a rig needed one. A mapping carries both.
    """
    name = str(name).strip()
    if isinstance(value, Mapping):
        return Code(code=str(value.get('code', '')).strip(),
                    label=str(value.get('name') or '').strip() or name)
    return Code(code=str(value).strip(), label=name)


def _source() -> Optional[Path]:
    """The file to read: the current one, or the one it moved from."""
    if CODES_FILE.exists():
        return CODES_FILE
    if LEGACY_CODES_FILE != CODES_FILE and LEGACY_CODES_FILE.exists():
        logger.info(f"Reading codes from {LEGACY_CODES_FILE}; they will be "
                    f"written to {CODES_FILE} when next saved")
        return LEGACY_CODES_FILE
    return None


def _read() -> Dict[str, Dict[str, Code]]:
    try:
        source = _source()
        if source:
            raw = json.loads(source.read_text(encoding='utf-8'))
            return {kind: _readable(raw.get(kind) or {}, kind)
                    for kind in ('customers', 'rigs')}
    except Exception as exc:
        logger.error(f"Could not read {CODES_FILE.name}, using defaults: {exc}")
    return {kind: {name: _entry(name, value) for name, value in entries.items()}
            for kind, entries in DEFAULTS.items()}


def _readable(table: Mapping, kind: str) -> Dict[str, Code]:
    """
    The entries of a file, leaving out any whose code is not a code.

    The file is edited outside the app too, and one written before codes were
    checked may hold anything. An entry left out is a customer or rig that says
    it has no code, which stops a fill and says why; an entry kept would put
    whatever it holds on a certificate and on the page.
    """
    entries = {}
    for name, value in table.items():
        entry = _entry(name, value)
        try:
            check_code(entry.code, str(name).strip())
        except InvalidCode:
            logger.error(f"Ignoring the {kind[:-1]} code stored for "
                         f"{str(name).strip()!r} in {CODES_FILE.name}: it is not "
                         f"letters and digits")
            continue
        entries[str(name).strip()] = entry
    return entries


def all_codes() -> Dict[str, Dict[str, Code]]:
    """Both dictionaries, read from disk once and then held."""
    global _cache
    with _lock:
        if _cache is None:
            _cache = _read()
        return {kind: dict(entries) for kind, entries in _cache.items()}


def customers() -> Dict[str, str]:
    """Customer name to the four digits a certificate number opens with."""
    return {name: entry.code for name, entry in all_codes()['customers'].items()}


def rigs() -> Dict[str, str]:
    """Rig name, as Merit spells it, to its abbreviation."""
    return {name: entry.code for name, entry in all_codes()['rigs'].items()}


def customer_code(name: str) -> str:
    """
    The code for a customer, or raise.

    Matched without regard to case or surrounding space, because the name
    arrives from a form and from Merit's site list, which do not agree about
    either.
    """
    return _lookup(customers(), name, 'customer')


def rig_code(name: str) -> str:
    """The abbreviation for a rig, or raise."""
    return _lookup(rigs(), name, 'rig')


def customer_label(name: str) -> str:
    """What a certificate prints for this customer."""
    return _label(all_codes()['customers'], name)


def rig_label(name: str) -> str:
    """
    What a certificate prints for this rig.

    Merit's name for a rig is not always the customer's. "Noble Venturer
    Offshore" is how Merit files the site and "Venturer" is what belongs on the
    certificate: the first is what joints are searched by, the second is what is
    printed. Falls back to the name given, so a rig with no separate label
    prints as it is known.
    """
    return _label(all_codes()['rigs'], name)


def _lookup(table: Dict[str, str], name: str, kind: str) -> str:
    wanted = str(name or '').strip().casefold()
    if not wanted:
        raise UnknownCode(f"No {kind} given, so a certificate number cannot be built")
    for known, code in table.items():
        if known.strip().casefold() == wanted:
            return code
    raise UnknownCode(
        f"No code for {kind} {name!r}. Add it to the codes dictionary; "
        f"a certificate number is never guessed."
    )


def _label(table: Dict[str, Code], name: str) -> str:
    wanted = str(name or '').strip().casefold()
    for known, entry in table.items():
        if known.strip().casefold() == wanted:
            return entry.label or known
    return str(name or '').strip()


def known_customer(name: str) -> bool:
    try:
        customer_code(name)
        return True
    except UnknownCode:
        return False


def known_rig(name: str) -> bool:
    try:
        rig_code(name)
        return True
    except UnknownCode:
        return False


def save(customers_table: Dict, rigs_table: Dict):
    """
    Replace both dictionaries.

    Written whole rather than merged: the page edits a complete table, and a
    merge would make deleting an entry impossible.

    Raises InvalidCode, writing nothing, if any code is not letters and digits.
    """
    cleaned = {'customers': _clean(customers_table),
               'rigs': _clean(rigs_table)}

    global _cache
    with _lock:
        CODES_FILE.parent.mkdir(parents=True, exist_ok=True)
        CODES_FILE.write_text(
            json.dumps({kind: {name: entry.as_stored(name)
                               for name, entry in entries.items()}
                        for kind, entries in cleaned.items()}, indent=2),
            encoding='utf-8')
        _cache = cleaned
    logger.info(f"Saved {len(cleaned['customers'])} customer and "
                f"{len(cleaned['rigs'])} rig codes")


def _clean(table: Dict) -> Dict[str, Code]:
    """
    Whatever the caller passed, as entries, without the empty ones.

    A code that is there but is not a code is refused rather than dropped: the
    person saving it would otherwise be told it was saved and find it gone.
    """
    cleaned = {}
    for name, value in (table or {}).items():
        name = str(name).strip()
        entry = value if isinstance(value, Code) else _entry(name, value)
        if name and entry.code:
            cleaned[name] = Code(code=check_code(entry.code, name),
                                 label=entry.label or name)
    return cleaned


def use(customers_table: Dict, rigs_table: Dict):
    """
    Hold these dictionaries without writing them to disk.

    For tests and for the probe harness, which need a known set of codes and
    must not touch the file the running app reads. Takes the same shapes `save`
    does, so a test cannot hold a dictionary in a form the app would reject.
    """
    global _cache
    with _lock:
        _cache = {'customers': _clean(customers_table),
                  'rigs': _clean(rigs_table)}


def reload():
    """Forget the held copy. For tests, and after an edit made outside the app."""
    global _cache
    with _lock:
        _cache = None
