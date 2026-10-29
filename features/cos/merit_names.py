"""
The names a certificate is written for, as Merit holds them.

Sites and accounts from the roster, the codes Merit already publishes in its
own site names, and the field a name is picked or typed into. Shared by the
customer and rig pickers and by the codes dictionary.
"""

import re
from typing import Dict, List

from nicegui import ui

from core import sites
from features.cos import codes


def _site_for(rig: str) -> str:
    """
    The Merit site a rig name stands for.

    Matched exactly, because the name is a site name. It matched on a prefix
    once, which is how "Deepwater Corcovado" found one of three Corcovado sites
    and never said which of them the joints had been looked for on.
    """
    wanted = _squashed(rig)
    if not wanted:
        return ''
    for site in sites.sites():
        if _squashed(site.name) == wanted:
            return site.id
    return ''


def _squashed(text: str) -> str:
    """
    A name with its spacing and case taken out of the comparison.

    Merit spells one rig two ways, with one space and with two, so a rig name
    matched literally against a site name finds nothing for whichever spelling
    was not the one picked.
    """
    return ' '.join(str(text or '').split()).casefold()


def _merit_sites() -> List[str]:
    """
    Every site Merit holds, named exactly as Merit names it.

    Not a rig name derived by cutting the location off. A rig can be several
    sites and they hold different joints: this roster has Corcovado offshore and
    twice onshore, and fourteen rigs in all whose derived names collide. Deriving
    one name for them meant the fill searched whichever site came first, which
    is a wrong answer that looks like a right one.
    """
    return sorted({site.name.strip() for site in sites.sites() if site.name.strip()})


def _customer_names_in_merit() -> List[str]:
    """Every account Merit holds. A customer on a certificate is one of these."""
    return sorted({site.account.strip() for site in sites.sites()
                   if site.account and site.account.strip()})


def _name_field(choices: List[str], placeholder: str = ''):
    """
    A list to browse and a box to type in.

    Both halves are needed and each alone was wrong. A dropdown over what Merit
    holds cannot name a customer Merit has never heard of; a plain field that
    completes as you type shows no list at all, so there is nothing to pick from
    and no way to see what is already there.

    Quasar takes a name that is not on the list when Enter is pressed, and says
    so nowhere, which comes to the same thing as not taking one. The empty
    result is where a person finds out, so that is where it is said.
    """
    field = ui.select(options=sorted(choices), with_input=True,
                      new_value_mode='add-unique', label=placeholder or None) \
        .props('outlined dense hide-bottom-space use-input options-dense '
               'input-debounce=0')
    with field.add_slot('no-option'):
        with ui.row().classes('items-center gap-2 no-wrap') \
                .style('padding: 8px 14px;'):
            ui.icon('keyboard_return').classes('text-sm') \
                .style('color: var(--text-faint);')
            ui.label('Press Enter to use the name you typed') \
                .style('font-size: 0.76rem; color: var(--text-muted);')
    return field


def _known_and_merit(table: Dict[str, str], from_merit: List[str]) -> List[str]:
    """
    Everything with a code, and everything Merit knows, in one list.

    Offering only the names that already have a code hides the gap: a rig that
    is in Merit and not in the dictionary is simply not there to pick, and
    nothing on screen says why. Picking one without a code says so instead.
    """
    return sorted(set(table) | set(from_merit))


def _rigs_in_merit() -> Dict[str, codes.Code]:
    """
    Sites whose code Merit already publishes in its own name.

    "Deepwater Luanda (DSL) - Onshore" says the code is DSL and the rig is
    Deepwater Luanda. Both come out of it: the entry keeps the site's whole
    name, because that is what holds the joints, and the rig name without the
    code or the location is what the certificate prints. Reading it is not a
    guess; offering it rather than applying it is, because a certificate number
    depends on it.
    """
    found = {}
    for site in sites.sites():
        match = re.match(r'^(.*?)\s*\(([A-Z]{2,5})\)', site.name.strip())
        if not match:
            continue
        printed = ' '.join(match.group(1).split())
        found[site.name.strip()] = codes.Code(code=match.group(2), label=printed)
    return found
