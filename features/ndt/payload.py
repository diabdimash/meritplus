"""
What goes back up to saveInspection when NDT files are added or removed.

The one place a feature handles Merit's shape on purpose. Everything that
*reads* an inspection reads it through domain.model, which is where Merit's
spellings are known (docs/adr/0001). A write cannot: saveInspection takes the
whole record rather than a patch, so anything left out of what is sent is
left out of the inspection, and a field the domain has never heard of has to
survive the round trip. So the payload is the record Merit gave us, deep
copied, with one node changed -- and changing that node means naming
`components`, `subComponents`, `filesToSave` and `attachmentsToDelete` in
Merit's own words.

What it must look like is not guessed. tests/fixtures/save_inspection_ndt.json
is what Merit's own screen posts when somebody adds one NDT scan, and
test_ndt_like_merit compares whole payloads against it; the README beside the
fixture says what it pins. tests/test_architecture.py allows Merit's
vocabulary in this module, and in features/ndt nowhere else, for this reason.

Where the files go: all of them onto the main tube's NDT sub-component. See
filing.py for why that is the one rule.
"""

import copy
from typing import Dict, List, Optional

#: The component every scan is filed against, and the sub-component within it.
#: Merit calls the three components box, mainTube and pin; `zndt` is the NDT
#: sub-component each of them carries.
COMPONENT = 'mainTube'
NDT = 'zndt'


def body(inspection: Dict) -> Dict:
    """
    The inspection itself, out of whichever envelope Merit used.

    getInspection answers `{"data": {"inspection": {...}}}` on some calls and
    `{"inspection": {...}}` on others, and a search row is bare.
    """
    held = inspection if isinstance(inspection, dict) else {}
    if isinstance(held.get('data'), dict):
        held = held['data']
    if isinstance(held.get('inspection'), dict):
        held = held['inspection']
    return held


def with_attachments(inspection: Dict, stored: List[Dict]) -> Dict:
    """
    The inspection Merit gave us, with these files added to it.

    A deep copy, mutated. Not rebuilt: saveInspection takes a record rather
    than a patch, so a field this module has never heard of has to survive a
    round trip through it, and the only way to be sure of that is to keep the
    original and change the one thing.

    Added to what is already there rather than replacing it. An inspection
    that already holds a photograph must not lose it because a scan arrived.

    `filesToSave` is what Merit reads to know which attachments are new; the
    same entries go in both, which is what its own screen sends.
    """
    out = copy.deepcopy(body(inspection))
    components = out.setdefault('components', {})
    part = components.setdefault(COMPONENT, {})
    part.setdefault('name', 'Main-Tube')
    subs = part.setdefault('subComponents', {})
    ndt = subs.setdefault(NDT, {})
    ndt.setdefault('name', 'NDT')
    ndt.setdefault('notes', '')

    have = ndt.setdefault('attachments', [])
    if not isinstance(have, list):
        have = ndt['attachments'] = []
    # Merit keys an attachment by the name it stored it under, so the same
    # stored name twice is the same file twice. Sending it twice is how an
    # inspection ends up listing one scan four times after four retries.
    known = {a.get('generatedFilename') for a in have if isinstance(a, dict)}
    fresh = [a for a in stored if a.get('generatedFilename') not in known]
    have.extend(fresh)
    ndt['filesToSave'] = list(fresh)

    out['action'] = 'update'
    return out


def without_attachments(inspection: Dict,
                        stored: Optional[List[str]] = None) -> Dict:
    """
    The inspection with NDT files taken off it, by the name Merit stored them
    under.

    `stored` names which to remove. Given none, every file in the NDT section
    goes -- which is a different and much larger thing, and the screen makes
    somebody say which they mean rather than defaulting to the wide one.

    Only the main tube's NDT is touched, because that is the only place this
    tool ever writes. A scan under the box or pin end was put there by
    somebody working differently and is none of this tool's business to
    remove.

    Built the same way as the adding: a deep copy of what Merit gave us with
    one node changed, so nothing else on the record is disturbed by the
    round trip.

    Two things are said, because Merit's own screen says both. The
    attachment comes out of the component's list, which is what stops it
    being shown; and its id goes into `attachmentsToDelete` at the top of the
    record, which is what actually deletes it. Dropping it from the list
    alone leaves the file in Merit -- the inspection stops pointing at it and
    nothing removes it, which is not what anybody pressing "remove" means.
    """
    out = copy.deepcopy(body(inspection))
    part = (out.get('components') or {}).get(COMPONENT)
    if not isinstance(part, dict):
        return _as_update(out)
    ndt = (part.get('subComponents') or {}).get(NDT)
    if not isinstance(ndt, dict):
        return _as_update(out)

    have = [a for a in (ndt.get('attachments') or []) if isinstance(a, dict)]
    if stored is None:
        keep, going = [], list(have)
    else:
        named = set(stored)
        keep = [a for a in have if a.get('generatedFilename') not in named]
        going = [a for a in have if a.get('generatedFilename') in named]
    ndt['attachments'] = keep
    # Nothing is being added, and Merit reads this as what is new.
    ndt['filesToSave'] = []
    _also_delete(out, going)
    return _as_update(out)


def _also_delete(held: Dict, going: List[Dict]) -> None:
    """
    Ask Merit to delete these attachments, by the id it knows them by.

    A list at the top of the record rather than per component: that is where
    Merit's own screen puts it, and it is flat across the whole inspection.
    Anything already on it is kept -- it would be somebody else's deletion
    read off the record we were handed, and dropping it would quietly undo
    their work.

    An attachment with no id cannot be asked for. It still comes out of the
    component's list, so it stops being shown, and the caller is not told a
    file was deleted when only the pointer to it was.
    """
    asked = [a for a in (held.get('attachmentsToDelete') or [])
             if isinstance(a, str)]
    for one in going:
        ident = one.get('id')
        if isinstance(ident, str) and ident and ident not in asked:
            asked.append(ident)
    if asked:
        held['attachmentsToDelete'] = asked


def _as_update(held: Dict) -> Dict:
    held['action'] = 'update'
    return held


def attachment(original: str, generated: str, size: int) -> Dict:
    """One attachment, in the shape Merit's own screen sends."""
    return {
        'originalFilename': original,
        'generatedFilename': generated,
        'generatedThumbnailFilename': None,
        'sizeInBytes': int(size or 0),
    }
