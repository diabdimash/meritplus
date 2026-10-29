"""
What Merit recorded on a part of an inspection, named and laid flat.

An inspection is three levels deep: the end (box, main tube, pin), the
part (Riser Hardware, Choke Line, Buoyancy Module...) and what was recorded
on the part. That last level has no fixed shape. A choke line carries seal
depths and widths, a wall condition per zone, surface finish per zone and
per kind -- pitting and scoring -- and dimensions per zone at nought and
ninety degrees; a kill line at the pin end carries a thread condition; the
riser hardware carries a grade and a note. Which fields a part has depends
on the part and on the kind of inspection, and parsing only the ones known
here is how everything else came to be silently dropped (see
domain.model.SubComponent.recorded).

So this names what it knows -- the vocabulary the inspection viewer and the
report builder share, so a field is called the same thing on screen and in
a spreadsheet -- and names the rest from Merit's own key; and it lays a
nested block out flat, one value a path:

    Surface finish, before repair > Pitting > A        2
    Dimensions, before repair > At 0 deg > B1          21.03

Here in domain/ because two places need it and features may not import
each other: ui/inspection_form.py draws a part, and the report builder
puts it in columns.
"""

import math
import re
from typing import Any, Dict

#: Merit's keys for what was recorded on a part, in words.
FIELD_WORDS = {
    'preRepair': 'Wall conditions, before repair',
    'preRepairSurfaceFinish': 'Surface finish, before repair',
    'postRepairSurfaceFinish': 'Surface finish, after repair',
    'preRepairReading': 'Dimensions, before repair',
    'postRepairReading': 'Dimensions, after repair',
    'postRemovedReading': 'Dimensions, seal sub removed',
    'preRepairThreadCondition': 'Thread condition',
    'preRepairBallCamCondition': 'Ball cam condition',
    'preRepairCamRing': 'Cam ring',
    'preRepairLockingDogProfile': 'Locking dog profile',
    'preRepairMudSealCondition': 'Mud seal condition',
    'preRepairSecondaryLatch': 'Secondary latch',
    'preRepairAlignmentKey': 'Alignment key',
    'postRepairCondition': 'Condition after repair',
    'liftingToolProfile': 'Lifting tool profile',
    'liftingToolId': 'Lifting tool bore',
    'throughBoreId': 'Through bore',
    'sealGrooveDepth': 'Seal groove depth',
    'innerSealDepth': 'Inner seal depth',
    'innerSealWidth': 'Inner seal width',
    'innerThirdSeal1': 'Inner third seal 1',
    'innerThirdSeal2': 'Inner third seal 2',
    'outerSealDepth': 'Outer seal depth',
    'outerSealWidth': 'Outer seal width',
    'outerThirdSeal1': 'Outer third seal 1',
    'outerThirdSeal2': 'Outer third seal 2',
    'wallThickness': 'Wall thickness',
    'repairPerformed': 'Repair performed',
    'repairNotes': 'Repair notes',
    'sealChanged': 'Seal changed',
    'sealChangedDate': 'Seal changed on',
    'sealPartNumber': 'Seal part number',
    'sealSubRemoved': 'Seal sub removed',
    # A manual NDT test that either passes or fails. The code is kept
    # beside the words because LP is what it is called on the rig and in
    # Merit, and dropping it would make this row hard to tie back.
    'lP': 'Manual NDT (LP)',
    # Merit's own row keys inside a reading, which read as code otherwise.
    'degree0': 'At 0 deg',
    'degree90': 'At 90 deg',
    'pitting': 'Pitting',
    'scoring': 'Scoring',
    'nosePinOD': 'Nose pin OD',
    'surface': 'Surface',
}

#: The "after repair" family, which Merit sends filled with zeros whether or
#: not anything was repaired.
AFTER_REPAIR = ('postRepairReading', 'postRepairSurfaceFinish',
                'postRepairCondition', 'postRemovedReading', 'repairNotes')

#: Said between the levels of a flattened path.
STEP = ' › '

# -- as columns ---------------------------------------------------------------
#
# A report names a block of readings the way the viewer does, with two
# differences a column needs. A column's name cannot change with the row,
# so "before repair" is not dropped on a part nothing was repaired on the
# way the viewer drops it: the as-found readings are called plainly, and
# the after-repair ones say so. And a major (or ad hoc) records some blocks
# under the same keys as an annual but measures something else with them --
# the viewer reads them so, and a column must not put the two under one
# heading.

#: Major and ad hoc words for what an annual calls otherwise. The viewer's.
MAJOR_WORDS = {
    'preRepairReading': 'Wall ID Dimensions',
    'pitting': 'Seal groove',
    'scoring': 'Through bore',
}

#: The blocks whose rows a major names by MAJOR_WORDS.
SURFACE_FINISHES = ('preRepairSurfaceFinish', 'postRepairSurfaceFinish')

#: The seal readings an annual takes, laid out as the viewer lays them:
#: (table, row, column) for each of Merit's keys.
ANNUAL_SEALS = {
    'innerSealDepth': ('Seal dimensions', 'Inner seal', 'Depth'),
    'innerSealWidth': ('Seal dimensions', 'Inner seal', 'Width'),
    'outerSealDepth': ('Seal dimensions', 'Outer seal', 'Depth'),
    'outerSealWidth': ('Seal dimensions', 'Outer seal', 'Width'),
    'innerThirdSeal1': ('Third seal', 'Inner', 'Reading 1'),
    'innerThirdSeal2': ('Third seal', 'Inner', 'Reading 2'),
    'outerThirdSeal1': ('Third seal', 'Outer', 'Reading 1'),
    'outerThirdSeal2': ('Third seal', 'Outer', 'Reading 2'),
}

#: The same keys on a major: each groove's inside diameter at 0 and 90.
MAJOR_SEALS = {
    'innerSealDepth': ('Seal groove ID', 'Primary', 'At 0 deg'),
    'innerSealWidth': ('Seal groove ID', 'Primary', 'At 90 deg'),
    'outerSealDepth': ('Seal groove ID', 'Secondary', 'At 0 deg'),
    'outerSealWidth': ('Seal groove ID', 'Secondary', 'At 90 deg'),
    'innerThirdSeal1': ('Seal groove ID', 'Tertiary 1', 'At 0 deg'),
    'outerThirdSeal1': ('Seal groove ID', 'Tertiary 1', 'At 90 deg'),
    'innerThirdSeal2': ('Seal groove ID', 'Tertiary 2', 'At 0 deg'),
    'outerThirdSeal2': ('Seal groove ID', 'Tertiary 2', 'At 90 deg'),
}

#: What a block of readings is called as a column. Plain where the viewer
#: says "before repair", since that is what was found.
COLUMN_WORDS = {
    'preRepair': 'Wall conditions',
    'preRepairSurfaceFinish': 'Surface finish',
    'preRepairReading': 'Dimensions',
    'postRepairSurfaceFinish': 'Surface finish after repair',
    'postRepairReading': 'Dimensions after repair',
    'postRemovedReading': 'Dimensions with seal sub removed',
}

#: Readings that are measurements -- Merit sends them as text, "6.500" --
#: and belong in a sheet as numbers, so they sort and sum. Anything else
#: that looks like a number (a seal part number) is left as sent.
MEASURED = frozenset(
    ('preRepairReading', 'postRepairReading', 'postRemovedReading',
     'throughBoreId', 'liftingToolId', 'wallThickness')
    + tuple(ANNUAL_SEALS))


def words_for(key: str) -> str:
    """What to call one of Merit's keys: known words, or its own spelled out."""
    if key in FIELD_WORDS:
        return FIELD_WORDS[key]
    spaced = re.sub(r'(?<!^)(?=[A-Z])', ' ', str(key)).replace('_', ' ')
    return spaced[:1].upper() + spaced[1:].lower()


def grade_of(value) -> Any:
    """
    A recorded value as a value: a grade Merit wraps as {"id": "3"} comes
    out as 3, everything else as sent.
    """
    if isinstance(value, dict) and set(value) <= {'id', 'name'}:
        held = value.get('id')
        if held in (None, '') or isinstance(held, dict):
            return None
        try:
            return int(held)
        except (TypeError, ValueError):
            return held
    return value


def worth_having(value) -> bool:
    """
    Whether a recorded value says anything.

    Merit fills an unused block with zeros and nulls rather than leaving it
    out, so "has a value" and "has something to say" are different
    questions: a bore reading of 0.000 across every zone is the first and
    not the second. A grade of nought is kept -- it is Access Not
    Permitted, a finding about the joint -- and so is a test that failed.
    """
    if value is None or value == '':
        return False
    if isinstance(value, bool):
        return True
    text = str(value).strip()
    if not text:
        return False
    try:
        return float(text) != 0.0
    except ValueError:
        return True


def as_number(value):
    """
    A measurement Merit sent as text, "6.500", as the number it is.

    Text that is not a number stays the text it is -- and that includes
    "NaN" and "inf", which Python reads as floats. As floats they compared
    false with everything, so a reading of "NaN" passed every bound put on
    it, and Excel calls a sheet holding one damaged.
    """
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return value
        return number if math.isfinite(number) else value
    return value


def flat(recorded: Dict, repaired: bool = False,
         annual: bool = True) -> Dict[str, Any]:
    """
    Everything recorded on a part, one value a path, in the order Merit
    sent it, each path named as a column: "Surface finish › Pitting › A".

    `annual` is which way to read it -- see MAJOR_WORDS. The after-repair
    family is left out where no repair was done, and values that say
    nothing -- see `worth_having` -- are left out too. Lists (photographs,
    files) are not readings and are left to whoever shows them.
    """
    out: Dict[str, Any] = {}
    seals = ANNUAL_SEALS if annual else MAJOR_SEALS

    def words(key: str, top: str, depth: int) -> str:
        if depth == 0:
            if key in seals:
                return STEP.join(seals[key])
            if not annual and key in MAJOR_WORDS:
                return MAJOR_WORDS[key]
            return COLUMN_WORDS.get(key) or words_for(key)
        if not annual and top in SURFACE_FINISHES and key in MAJOR_WORDS:
            return MAJOR_WORDS[key]
        return words_for(key)

    def walk(prefix: str, key: str, value, top: str, depth: int):
        if key in ('attachments', 'filesToSave'):
            return
        if not repaired and key in AFTER_REPAIR:
            return
        said = words(key, top, depth)
        label = f'{prefix}{STEP}{said}' if prefix else said
        value = grade_of(value)
        if isinstance(value, dict):
            for inner, held in value.items():
                walk(label, inner, held, top, depth + 1)
            return
        if isinstance(value, list):
            return
        if top in MEASURED:
            value = as_number(value)
        if key == 'condition' or worth_having(value):
            if value is not None and value != '':
                out[label] = value

    for key, value in (recorded or {}).items():
        walk('', key, value, key, 0)
    return out


class Readings:
    """
    A part's top-level recorded values by Merit's key, as attributes, for a
    column or a condition to name: `readings.wallThickness`. A key a part
    does not have reads as None, as a missing reading should.
    """

    def __init__(self, recorded: Dict):
        self._held = {}
        for key, value in (recorded or {}).items():
            if isinstance(value, dict) and set(value) <= {'id', 'name'}:
                # A grade: nought is Access Not Permitted, and kept.
                self._held[key] = grade_of(value)
            elif not isinstance(value, (dict, list)) and worth_having(value):
                # A reading: Merit's zero filling an unused field is not one.
                self._held[key] = as_number(value) if key in MEASURED \
                    else value

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return self._held.get(name)
