"""
Merit's catalogues: what its numeric codes mean.

Merit sends codes rather than names in most places -- a riser's `status` is `4`,
its `riserMaterial` is `{"id": 1}`, an assessment's `riserState` is `3`. The
names live in a separate catalogue endpoint, so nothing in a riser or inspection
response says what any of it means.

`catalogs.json` holds that reference data. It is checked in because it is stable
and because a report should not need a second network call to print "Active"
instead of "3"; refresh it from Merit when the vocabulary changes.

Three severity scales exist and they are not the same:

- **Condition** (0-5) on a sub-component, where 0 means "Access Not Permitted"
  rather than "no damage" -- it is the absence of an inspection, not a good
  result, and must not sort as the mildest value.
- **Riser Status** (0-5), UNKNOWN then NONE..SEVERE.
- **Anomaly** (1-4), None / Slight / Moderate / Fail, used by assessments.
"""

import json
import pathlib
import re
from typing import Dict, Optional

_DATA = pathlib.Path(__file__).parent / 'catalogs.json'

#: Condition id meaning the sub-component could not be reached, not that it was
#: found undamaged.
ACCESS_NOT_PERMITTED = 0


def _load() -> Dict[str, Dict[int, str]]:
    raw = json.loads(_DATA.read_text())
    catalogs = raw.get('Catalogs', raw)
    return {
        name: {int(entry['ID']): entry['Name'] for entry in entries}
        for name, entries in catalogs.items()
    }


_CATALOGS: Optional[Dict[str, Dict[int, str]]] = None


def catalogs() -> Dict[str, Dict[int, str]]:
    global _CATALOGS
    if _CATALOGS is None:
        _CATALOGS = _load()
    return _CATALOGS


def name_of(catalog: str, code) -> str:
    """
    The name for a code, or '' when it is absent or unknown.

    Returns '' rather than guessing: an unrecognised code means Merit's
    vocabulary has moved on and catalogs.json needs refreshing, which is better
    surfaced as a blank than as a wrong label.
    """
    if code in (None, ''):
        return ''
    if isinstance(code, dict):
        code = code.get('id')
        if code in (None, ''):
            return ''
    try:
        return catalogs().get(catalog, {}).get(int(code), '')
    except (TypeError, ValueError):
        return ''


def condition_name(code) -> str:
    """Full condition text, e.g. '3- Moderate damage or deterioration...'."""
    return name_of('Conditions', code)


def condition_summary(code) -> str:
    """
    The short form of a condition, without the leading number and detail.

    "3- Moderate damage or deterioration, within acceptable limits, fit for
    use." becomes "Moderate damage or deterioration".
    """
    text = condition_name(code)
    if not text:
        return ''
    _, _, rest = text.partition('- ')
    # Merit's wording runs on: "3- Moderate damage or deterioration, within
    # acceptable limits, fit for use." Keep the leading clause only.
    head = (rest or text).split(',')[0].split('.')[0]
    return ' '.join(head.split()).strip()


def condition_short(code) -> str:
    """
    The severity in a word: Slight, Moderate, Significant, Severe.

    Merit writes every grade as "<severity> damage or deterioration, <what to do
    about it>". That is worth reading once in a form, where the choice is being
    made, and is noise in a chart legend where the grade number is already
    beside it.

    Derived from Merit's own text rather than kept as a second table, so
    refreshing catalogs.json cannot leave the two disagreeing. Two grades do not
    follow the pattern and are not forced into it: grade 1 shortens to a bare
    "No", which says nothing, and grade 0 is Access Not Permitted, which is not
    a severity at all.
    """
    summary = condition_summary(code)
    if not summary:
        return ''
    head = re.sub(r'\s*damage or deterioration.*$', '', summary,
                  flags=re.IGNORECASE).strip()
    if head.lower() == 'no':
        return 'No damage'
    return head or summary


#: How grade 0 is said in words. Merit's catalogue capitalises every word
#: of it; said beside "Slight" and "Moderate", that reads as a heading.
ACCESS_NOT_PERMITTED_WORDS = 'Access not permitted'


def condition_words(grade) -> str:
    """
    A sub-component's grade in words somebody can read: "No damage",
    "Slight", "Moderate", "Significant", "Severe" -- and, for 0, "Access
    not permitted".

    Merit's best grade shortens to a bare "No", which says nothing, and its
    riser status calls the same grade NONE, which title-cased reads as a
    missing value on a page of dates and numbers -- so the one grade that is
    good news looked like absent data. It is spelled out as "No damage".

    Grade 0 is said outright. The copy this replaced read the riser status
    catalogue, where 0 is UNKNOWN, so a part nobody could reach was shown on
    its record as "Unknown" -- and a fallback beside it that would have said
    "Access not permitted" never ran, because "Unknown" is not blank.

    Blank for no grade and for a code the catalogue does not hold, rather
    than a guess: see `name_of`.
    """
    if grade in (None, ''):
        return ''
    if is_access_not_permitted(grade):
        return ACCESS_NOT_PERMITTED_WORDS
    return condition_short(grade)


def riser_status_words(code) -> str:
    """
    A riser's status in the same words as a grade, for a riser.

    A riser's status (searchRisers' `status`, an assessment's present riser
    status) is a different catalogue from a sub-component's condition, but
    for 1 to 5 it names the same severities -- NONE, SLIGHT, MODERATE,
    SIGNIFICANT, SEVERE -- and is said the same way, by `condition_words`,
    so a riser at 3 and a part at 3 cannot be described differently. The
    two part company at 0: on a riser 0 is UNKNOWN, not a part nobody
    could reach, and is said as that.
    """
    if code in (None, ''):
        return ''
    try:
        code = int(code)
    except (TypeError, ValueError):
        return ''
    if code == 0:
        return riser_status_name(0).title()
    return condition_words(code)


def is_access_not_permitted(code) -> bool:
    """
    Whether a condition code means the sub-component could not be reached.

    Worth asking explicitly, because 0 sorts below 1 numerically while meaning
    something worse than a clean result: nobody looked.
    """
    try:
        return int(code) == ACCESS_NOT_PERMITTED
    except (TypeError, ValueError):
        return False


def condition_threshold_options() -> Dict[int, str]:
    """
    Condition grades, for a minimum condition filter.

    Merit's own wording, because inventing it goes wrong: the disposition page
    used to offer "2 - Good+" for a grade Merit defines as slight damage, on a
    tool that decides whether a riser is fit to run.

    Grade 0 is excluded. It means Access Not Permitted rather than a severity,
    so it does not belong on a scale of "and worse".
    """
    return {
        grade: f'{grade} · {condition_summary(grade) or "Grade " + str(grade)}'
        for grade in range(1, 6)
    }


def anomaly_name(code) -> str:
    """None / Slight / Moderate / Fail."""
    return name_of('Anomalies', code)


def riser_status_name(code) -> str:
    """UNKNOWN / NONE / SLIGHT / MODERATE / SIGNIFICANT / SEVERE."""
    return name_of('RiserStatuses', code)


def riser_state_name(code) -> str:
    """Unknown / Preserved / In Repair / Active / Scrapped / Not in Program."""
    return name_of('RiserStates', code)


def operator_name(code) -> str:
    """
    The oil company an operation was drilled for.

    Merit sends `operator` on an operation as a bare id. The names are in
    the Operators catalogue, which `/getAllCatalogs` returns alongside the
    twenty-three already in catalogs.json -- that file was captured before
    anything here read operations, so Operators is not in it and this
    returns '' for every code until it is refreshed.

    Blank rather than the number, which is `name_of`'s rule throughout: a
    column headed Operator showing 7 reads as data, and a blank reads as
    something missing, which is what it is.
    """
    return name_of('Operators', code)


def assessment_status_name(code) -> str:
    return name_of('AssessmentStatuses', code)


def inspection_status_name(code) -> str:
    return name_of('InspectionStatuses', code)


def inspection_type_name(code) -> str:
    return name_of('InspectionTypes', code)


def zone_name(code) -> str:
    return name_of('Zones', code)


def document_type_name(code) -> str:
    """e.g. 1 -> 'Merton Riser Certificate' (what a COS letter is filed as)."""
    return name_of('DocumentTypes', code)


def rejection_reason_name(code, assessment: bool = True) -> str:
    """
    NOTREJECTED is code 0 -- an assessment carrying it was not rejected at all.
    """
    catalog = ('AssessmentRejectionReasons' if assessment
               else 'InspectionRejectionReasons')
    return name_of(catalog, code)
