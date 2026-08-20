"""
The two dictionaries a certificate number is built from.

A certificate number opens with a customer code and a rig abbreviation:
``1003-AMS-...`` is Constellation on the Amaralina Star. Neither code appears
anywhere in Merit, so they cannot be derived; they are agreed with the customer
and they change when a rig moves or a new customer is signed.

That is why they live in a file that the page can edit rather than in this
source. Adding a rig should not need a deployment.

Nothing is ever guessed. An unknown customer or rig stops the fill and says so,
because a certificate carrying a code invented by this app is worse than no
certificate at all: it looks right, it goes to a client, and nothing about it
reads as wrong until someone tries to find it by number.
"""

import json
import threading
from typing import Dict, Optional

from config.settings import settings
from core.logger import logger

#: Where the dictionaries live. Beside the site cache rather than in the source
#: tree, so editing them is data and not a code change.
CODES_FILE = settings.BASE_DIR / 'config' / 'cos_codes.json'

#: What the file starts as. Seeded only with pairings this repository can
#: evidence: the two customer codes were given directly, and each rig code
#: appears in a certificate number on a document in cos_templates or is named in
#: features/disposition/cvd.py. Everything else is for the user to add.
DEFAULTS: Dict[str, Dict[str, str]] = {
    'customers': {
        'Transocean': '1001',
        'Constellation': '1003',
    },
    'rigs': {
        'Deepwater Aquila': 'DAQ',
        'Deepwater Corcovado': 'CVD',
        'Amaralina Star': 'AMS',
        'Brava Star': 'BVS',
    },
}

_lock = threading.RLock()
_cache: Optional[Dict[str, Dict[str, str]]] = None


class UnknownCode(LookupError):
    """A customer or rig with no agreed code. Never substituted for a guess."""


def _read() -> Dict[str, Dict[str, str]]:
    try:
        if CODES_FILE.exists():
            raw = json.loads(CODES_FILE.read_text(encoding='utf-8'))
            return {
                'customers': dict(raw.get('customers') or {}),
                'rigs': dict(raw.get('rigs') or {}),
            }
    except Exception as exc:
        logger.error(f"Could not read {CODES_FILE.name}, using defaults: {exc}")
    return {kind: dict(entries) for kind, entries in DEFAULTS.items()}


def all_codes() -> Dict[str, Dict[str, str]]:
    """Both dictionaries, read from disk once and then held."""
    global _cache
    with _lock:
        if _cache is None:
            _cache = _read()
        return {kind: dict(entries) for kind, entries in _cache.items()}


def customers() -> Dict[str, str]:
    """Customer name to the four digits a certificate number opens with."""
    return all_codes()['customers']


def rigs() -> Dict[str, str]:
    """Rig name, as Merit spells it, to its abbreviation."""
    return all_codes()['rigs']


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


def save(customers_table: Dict[str, str], rigs_table: Dict[str, str]):
    """
    Replace both dictionaries.

    Written whole rather than merged: the page edits a complete table, and a
    merge would make deleting an entry impossible.
    """
    cleaned = {
        'customers': _clean(customers_table),
        'rigs': _clean(rigs_table),
    }
    global _cache
    with _lock:
        CODES_FILE.parent.mkdir(parents=True, exist_ok=True)
        CODES_FILE.write_text(json.dumps(cleaned, indent=2), encoding='utf-8')
        _cache = cleaned
    logger.info(f"Saved {len(cleaned['customers'])} customer and "
                f"{len(cleaned['rigs'])} rig codes")


def _clean(table: Dict[str, str]) -> Dict[str, str]:
    return {
        str(name).strip(): str(code).strip()
        for name, code in (table or {}).items()
        if str(name).strip() and str(code).strip()
    }


def reload():
    """Forget the held copy. For tests, and after an edit made outside the app."""
    global _cache
    with _lock:
        _cache = None
