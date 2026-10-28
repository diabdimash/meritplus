"""
What a report can put in a column, what each one holds, and what it costs.

Written out rather than derived from the dataclasses. Deriving them would
give every attribute a column, including the ones nobody wants in a
spreadsheet and the ones that are objects rather than values, and would
name them by their Python spelling -- "Well Api Number", "Has Buoyancy".
A list somebody reads in a picker is worth writing by hand.

Each field says three things beyond its title:

    source    which collection it belongs to -- risers, assessments,
              inspections, wells, or the lines and welds inside an
              assessment. Where it sits in a row is worked out from the
              report (domain.reporting.reach), so an assessment's assessor
              is one field whether assessments are the rows or are hung off
              them.
    kind      what a condition on it looks like. A CHOICE is a value from
              one of Merit's own lists and is only ever picked from that
              list: inspection type is MAJOR, ANNUAL or ADHOC, and a box to
              type "Major" into is a box to type "Majr" into and find
              nothing.
    costly    whether it is on the search row or only on the detail.

Two tiers, and the gap between them is the whole performance story:

    free      on the search row. One call per rig, whatever the fleet size.
    costly    on a detail. One call per record -- a hundred joints is a
              hundred reads, which is fine and slow, and has to be said
              before the run rather than discovered during it. A costly
              field can be a column but not a condition on the rows: rows
              are chosen from search rows, before any detail is read.

What a searchAssessments row carries, from the fixture: the assessor, the
date, the status, the riser state, and the riser with the type of the
inspection it was made from. Everything else about an assessment is the
detail's.
"""

from typing import Dict, Optional, Tuple

from domain.assessment import ANOMALY_PARTS, WELDS
from domain.reporting import (CHOICE, DATE, FLAG, NUMBER, TEXT, Field,
                              _get)

#: The lines of a riser, in the order a report lists them: main tube first,
#: which is how the reports this was written from are laid out, and not the
#: alphabetical order Merit keys them in.
LINE_ORDER = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost',
              'Hydraulic Line 1', 'Hydraulic Line 2')
assert set(LINE_ORDER) == {label for _, label in ANOMALY_PARTS}


def _field(source: str, path: str, title: str, kind: str = TEXT, *,
           catalog: str = '', choices: Tuple[str, ...] = (),
           costly: bool = False) -> Field:
    return Field(key=f'{source}.{path}', title=title, read=_get(path),
                 source=source, kind=kind, catalog=catalog, choices=choices,
                 costly=costly, path=path)


# -------------------------------------------------------------- the risers

#: A riser, from searchRisers. The inventory every report hangs off.
#:
#: No length: the search row does not carry it, and a column empty on every
#: joint reads as a fleet of risers nobody measured.
RISER = (
    _field('risers', 'joint_number', 'Joint Number'),
    _field('risers', 'serial_number', 'Serial Number'),
    _field('risers', 'site_name', 'Rig'),
    _field('risers', 'account', 'Account'),
    _field('risers', 'status', 'Condition', CHOICE, catalog='RiserStatuses'),
    _field('risers', 'state', 'Riser State', CHOICE, catalog='RiserStates'),
    _field('risers', 'has_buoyancy', 'Buoyancy', FLAG),
    _field('risers', 'nominal_diameter', 'Nominal Diameter', NUMBER),
    _field('risers', 'material', 'Material', CHOICE, catalog='RiserMaterial'),
    _field('risers', 'manufacturer', 'Manufacturer', CHOICE,
           catalog='Manufacturers'),
    _field('risers', 'model', 'Model', CHOICE, catalog='ManufacturerModels'),
    _field('risers', 'exterior_coating', 'Exterior Coating', CHOICE,
           catalog='ExteriorCoating'),
    _field('risers', 'interior_coating', 'Interior Coating', CHOICE,
           catalog='InteriorCoating'),
)

# ---------------------------------------------------------- the assessments

ASSESSMENT = (
    _field('assessments', 'assessed_date', 'Assessed Date', DATE),
    _field('assessments', 'assessor', 'Assessor'),
    _field('assessments', 'status_name', 'Assessment Status', CHOICE,
           catalog='AssessmentStatuses'),
    _field('assessments', 'inspection_type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes'),
    _field('assessments', 'riser_state_name', 'State When Assessed', CHOICE,
           catalog='RiserStates'),
    # The detail's, one read each.
    _field('assessments', 'present_riser_status_name', 'Final Condition',
           CHOICE, catalog='RiserStatuses', costly=True),
    _field('assessments', 'aux_lines_status_name', 'Aux Lines Condition',
           CHOICE, catalog='RiserStatuses', costly=True),
    _field('assessments', 'next_inspection_type_name', 'Next Inspection Type',
           CHOICE, catalog='InspectionTypes', costly=True),
    _field('assessments', 'next_inspection', 'Next Inspection', DATE,
           costly=True),
    _field('assessments', 'next_major_inspection', 'Next Major', DATE,
           costly=True),
    _field('assessments', 'last_major_inspection', 'Last Major', DATE,
           costly=True),
    _field('assessments', 'last_annual_inspection', 'Last Annual', DATE,
           costly=True),
    _field('assessments', 'current_expiry', 'Current Expiry', DATE,
           costly=True),
    _field('assessments', 'new_expiry', 'New Expiry', DATE, costly=True),
    _field('assessments', 'zone_assessed_against_name', 'Zone', CHOICE,
           catalog='Zones', costly=True),
    _field('assessments', 'thickness_life', 'Wall Life (yrs)', NUMBER,
           costly=True),
    _field('assessments', 'worst_anomaly.part', 'Worst Line', CHOICE,
           choices=LINE_ORDER, costly=True),
    _field('assessments', 'worst_anomaly.severity', 'Worst Severity', CHOICE,
           catalog='Anomalies', costly=True),
    _field('assessments', 'asset_summary.minimum_life_remaining_fatigue',
           'Min Fatigue Life (yrs)', NUMBER, costly=True),
    _field('assessments', 'notes', 'Assessment Notes', costly=True),
)

# ---------------------------------------------------------- the inspections

#: An inspection, from searchInspections. The row has no inspection date,
#: only the date the record was made, which is what Inspection.date holds.
INSPECTION = (
    _field('inspections', 'date', 'Inspection Date', DATE),
    _field('inspections', 'type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes'),
    _field('inspections', 'status', 'Inspection Status', CHOICE,
           catalog='InspectionStatuses'),
    _field('inspections', 'created_by', 'Inspected By'),
)

# ---------------------------------------------------------------- the wells

OPERATION = (
    _field('operations', 'well_name', 'Well'),
    _field('operations', 'well_api_number', 'Well API'),
    _field('operations', 'rig_name', 'Rig'),
    _field('operations', 'latched', 'Latched', DATE),
    _field('operations', 'unlatched', 'Unlatched', DATE),
    _field('operations', 'days', 'Days On Well', NUMBER),
    _field('operations', 'water_depth', 'Water Depth', NUMBER),
)

# ------------------------------------------------- inside an assessment

#: One line of a riser, read off an assessment's anomalies. Up to six a
#: joint, four on a typical riser, which is why a remaining-life report is
#: four rows a joint and not one. Only on the detail; the split that reaches
#: them is what costs the reads, not each column.
LINE = (
    _field('lines', 'part', 'Line', CHOICE, choices=LINE_ORDER),
    _field('lines', 'remaining_life', 'Remaining Life (yrs)', NUMBER),
    _field('lines', 'severity', 'Severity', CHOICE, catalog='Anomalies'),
    _field('lines', 'box_severity', 'Box End', CHOICE, catalog='Anomalies'),
    _field('lines', 'pin_severity', 'Pin End', CHOICE, catalog='Anomalies'),
)

WELD = (
    _field('welds', 'name', 'Weld', CHOICE, choices=WELDS),
    _field('welds', 'condition', 'Weld Condition', NUMBER),
    _field('welds', 'life', 'Weld Life (yrs)', NUMBER),
)

#: A day of a well. Declared so the builder can show the split and say why
#: it cannot be chosen yet: nothing reads daily reports for a whole rig.
DAY = (
    _field('days', 'day', 'Date', DATE),
    _field('days', 'max_wave_height', 'Max Wave Height', NUMBER),
    _field('days', 'wave_period', 'Wave Period', NUMBER),
    _field('days', 'max_surface_current', 'Max Surface Current', NUMBER),
    _field('days', 'max_seabed_current', 'Max Seabed Current', NUMBER),
    _field('days', 'max_riser_angle', 'Max Riser Angle', NUMBER),
    _field('days', 'max_overpull', 'Max Overpull', NUMBER),
    _field('days', 'min_overpull', 'Min Overpull', NUMBER),
    _field('days', 'mud_weight', 'Mud Weight', NUMBER),
    _field('days', 'vessel_offset', 'Vessel Offset', NUMBER),
    _field('days', 'abnormalities', 'Abnormalities'),
)

# -------------------------------------------------------------- the library

#: A document in the library, as searchLibrary gives it: one row per
#: document per rig. Which joint it is for is not on the row.
LIBRARY = (
    _field('library', 'title', 'Title'),
    _field('library', 'type_name', 'Document Type', CHOICE,
           catalog='DocumentTypes'),
    _field('library', 'number', 'Document Number'),
    _field('library', 'issued_by', 'Issued By'),
    _field('library', 'issued', 'Issue Date', DATE),
    _field('library', 'expires', 'Expiry Date', DATE),
    _field('library', 'in_date', 'In Date', FLAG),
    _field('library', 'created', 'Added', DATE),
    _field('library', 'revision', 'Revision'),
    _field('library', 'filename', 'File Name'),
    _field('library', 'rig', 'Rig'),
)

#: The one document Merit holds against a riser as current -- its
#: certificate -- read off the riser itself, one read a joint.
CERTIFICATE = (
    _field('certificates', 'number', 'Certificate Number'),
    _field('certificates', 'type_name', 'Certificate Type', CHOICE,
           catalog='DocumentTypes'),
    _field('certificates', 'issued_by', 'Certificate Issued By'),
    _field('certificates', 'issued', 'Certificate Issued', DATE),
    _field('certificates', 'expires', 'Certificate Expiry', DATE),
    _field('certificates', 'in_date', 'Certificate In Date', FLAG),
    _field('certificates', 'title', 'Certificate Title'),
    _field('certificates', 'filename', 'Certificate File'),
)

# ------------------------------------------------------- bolts and inserts

BOLT = (
    _field('bolts', 'serial_number', 'Bolt Serial Number'),
    _field('bolts', 'tag', 'Tag'),
    _field('bolts', 'kind', 'Bolt or Insert', CHOICE, catalog='AssetTypes'),
    _field('bolts', 'rig', 'Rig'),
    _field('bolts', 'state', 'State', CHOICE, catalog='RiserStates'),
    _field('bolts', 'condition', 'Condition', CHOICE,
           catalog='RiserStatuses'),
    _field('bolts', 'riser_model', 'Riser Model'),
    _field('bolts', 'next_inspection', 'Next Inspection', DATE),
    _field('bolts', 'next_inspection_type', 'Next Inspection Type', CHOICE,
           catalog='InspectionTypes'),
    _field('bolts', 'certificate_issued', 'Certificate Issued', DATE),
    _field('bolts', 'certificate_expires', 'Certificate Expiry', DATE),
    # The detail's, one read each.
    _field('bolts', 'material', 'Material', costly=True),
    _field('bolts', 'part_number', 'Part Number', costly=True),
    _field('bolts', 'nominal_diameter', 'Nominal Diameter', NUMBER,
           costly=True),
    _field('bolts', 'nominal_length', 'Nominal Length', NUMBER, costly=True),
    _field('bolts', 'riser_serial', 'Fitted To Riser', costly=True),
    _field('bolts', 'flange_position', 'Flange Position', costly=True),
    _field('bolts', 'manufacturer', 'Manufacturer', costly=True),
)

BOLT_INSPECTION = (
    _field('bolt_inspections', 'date', 'Inspection Date', DATE),
    _field('bolt_inspections', 'type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes'),
    _field('bolt_inspections', 'status', 'Inspection Status', CHOICE,
           catalog='InspectionStatuses'),
    _field('bolt_inspections', 'created_by', 'Inspected By'),
    _field('bolt_inspections', 'confirmed_by', 'Confirmed By'),
    # What an inspection row says about the part, for a report whose rows
    # are the inspections themselves.
    _field('bolt_inspections', 'serial_number', 'Serial Number'),
    _field('bolt_inspections', 'kind', 'Bolt or Insert', CHOICE,
           catalog='AssetTypes'),
    _field('bolt_inspections', 'rig', 'Inspected On Rig'),
)

# ------------------------------------------------------- about the matching

#: Not read off any record: answered by how many of a link matched. "Was
#: this joint inspected this year" is Any Inspection with a year condition
#: on the inspections, which is two of the reports this was built from.
#: One pair per kind of record that can be linked, so a riser carrying both
#: its assessments and its inspections can count each.
MATCHING = (
    Field('assessments.found', 'Any Assessment', source='assessments',
          kind=FLAG, counts='exists'),
    Field('assessments.count', 'Assessments', source='assessments',
          kind=NUMBER, counts='count'),
    Field('inspections.found', 'Any Inspection', source='inspections',
          kind=FLAG, counts='exists'),
    Field('inspections.count', 'Inspections', source='inspections',
          kind=NUMBER, counts='count'),
    Field('operations.found', 'Any Well', source='operations',
          kind=FLAG, counts='exists'),
    Field('operations.count', 'Wells', source='operations',
          kind=NUMBER, counts='count'),
    Field('certificates.found', 'Has A Certificate', source='certificates',
          kind=FLAG, counts='exists'),
    Field('bolt_inspections.found', 'Any Inspection',
          source='bolt_inspections', kind=FLAG, counts='exists'),
    Field('bolt_inspections.count', 'Inspections',
          source='bolt_inspections', kind=NUMBER, counts='count'),
)


def _catalogue(*groups) -> Dict[str, Field]:
    out: Dict[str, Field] = {}
    for group in groups:
        for one in group:
            assert one.key not in out, one.key
            out[one.key] = one
    return out


#: Every field, by key. A report names keys; this says what they mean.
FIELDS: Dict[str, Field] = _catalogue(
    RISER, ASSESSMENT, INSPECTION, OPERATION, LINE, WELD, DAY, LIBRARY,
    CERTIFICATE, BOLT, BOLT_INSPECTION, MATCHING,
)

#: What each source is called where a person reads it.
SOURCE_TITLES = {
    'risers': 'Riser',
    'assessments': 'Assessment',
    'inspections': 'Inspection',
    'operations': 'Well',
    'lines': 'Line',
    'welds': 'Weld',
    'days': 'Day',
    'library': 'Document',
    'certificates': 'Certificate',
    'bolts': 'Bolt / insert',
    'bolt_inspections': 'Bolt inspection',
}


def of_source(source: str, counted: bool = False):
    """A source's fields: the ones read off it, or the ones counting it."""
    return [one for one in FIELDS.values()
            if one.source == source and bool(one.counts) == counted]


#: Conditions about an assessment's lines, not columns: "a line has a
#: remaining life" holds for an assessment that recorded one on any line --
#: a major -- and not for one that recorded none -- an annual. Which is how
#: "the latest assessment with a remaining life" is asked, without knowing
#: which assessments were for a major, which Merit does not reliably say.
#: Only on the detail, like the lines themselves.
ANY_LINE = tuple(
    Field(key=f'assessments.anomalies.{one.path}',
          title=f"A line's {one.title.replace(' (yrs)', '').lower()}",
          source='assessments', kind=one.kind, catalog=one.catalog,
          choices=one.choices, costly=True, path=f'anomalies.{one.path}')
    for one in LINE if one.path != 'part')

#: Conditions about the line each row is, once the rows are split into
#: lines: "this line has a remaining life". The record is then chosen per
#: line -- the latest in which this line has one -- so a line re-measured
#: on its own since the major is read from the re-measurement.
THIS_LINE = tuple(
    Field(key=f'assessments.line.{one.path}',
          title=f"This line's {one.title.replace(' (yrs)', '').lower()}",
          source='assessments', kind=one.kind, catalog=one.catalog,
          choices=one.choices, costly=True, path=f'line.{one.path}')
    for one in LINE if one.path != 'part')

CONDITION_ONLY: Dict[str, Field] = {one.key: one
                                    for one in ANY_LINE + THIS_LINE}


def by_path(source: str, path: str) -> Optional[Field]:
    """The field a condition names, from where it is and what it reads."""
    key = f'{source}.{path}'
    return FIELDS.get(key) or CONDITION_ONLY.get(key)


def is_detail(source: str, path: str) -> bool:
    """
    Whether a condition on `path` needs the record read whole: a field only
    the detail carries, or anything inside the lists only it has.
    """
    found = by_path(source, path)
    if found is not None and found.costly:
        return True
    return path.split('.')[0] in ('anomalies', 'recorded_anomalies', 'welds',
                                  'line')


# ------------------------------------------------- reports saved before this

#: Keys the first version used that are not a plain rename.
_RENAMED = {
    'assessments.worst_anomaly': 'assessments.worst_anomaly.part',
    'lines.worst': 'lines.severity',
    'lines.box': 'lines.box_severity',
    'lines.pin': 'lines.pin_severity',
}


def migrate(key: str, spine: str, attached: str = '',
            split: str = '') -> Optional[str]:
    """
    A key from the first version -- `spine.x`, `attached.x`, `part.x` --
    in this one's terms, or None where it no longer means anything.

    The first version keyed a field on where it sat in a row, so the same
    assessor was `spine.assessor` in one report and `attached.assessor` in
    another. Saved reports still say so, and opening one should not empty
    its columns.
    """
    if key in FIELDS:
        return key
    if key in ('match.exists', 'match.count'):
        made = f'{attached}.{"found" if key.endswith("exists") else "count"}'
        return made if made in FIELDS else None
    where, _, path = key.partition('.')
    source = {
        'spine': spine,
        'attached': attached,
        'part': {'anomalies': 'lines', 'recorded_anomalies': 'lines',
                 'welds': 'welds', 'daily_reports': 'days'}.get(split, ''),
    }.get(where, '')
    if not source:
        return None
    made = f'{source}.{path}'
    made = _RENAMED.get(made, made)
    return made if made in FIELDS else None
