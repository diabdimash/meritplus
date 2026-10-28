"""
What a report can put in a column, and what each one costs to get.

Written out rather than derived from the dataclasses. Deriving them would
give every attribute a column, including the ones nobody wants in a
spreadsheet and the ones that are objects rather than values, and would
name them by their Python spelling -- "Well Api Number", "Has Buoyancy".
A list somebody reads in a picker is worth writing by hand.

Two tiers, and the gap between them is the whole performance story:

    free      on the search row. One call per rig, whatever the fleet size.
    costly    on a detail. One call per record -- a hundred joints is a
              hundred reads, which is fine and slow, and has to be said
              before the run rather than discovered during it.

The costly ones are marked here so `reporting.costs` can warn, and so the
picker can show them differently.
"""

from typing import Dict

from domain.reporting import Field, fields_of

# --------------------------------------------------------------- the spine

#: A riser, from searchRisers. The inventory every report hangs off.
RISER = fields_of(
    'spine',
    'joint_number as Joint Number',
    'serial_number as Serial Number',
    'site_name as Rig',
    'account as Account',
    'status as Condition',
    'has_buoyancy as Buoyancy',
    'length as Length',
    'nominal_diameter as Nominal Diameter',
    'material as Material',
    'manufacturer as Manufacturer',
    'model as Model',
    'exterior_coating as Exterior Coating',
    'interior_coating as Interior Coating',
)

#: An assessment used as the spine, for "every major assessment in 2026".
ASSESSMENT_SPINE = fields_of(
    'spine',
    'assessor as Assessor',
    'assessed_date as Assessed Date',
    'status_name as Status',
    'riser_state_name as Riser State',
    'present_riser_status_name as Final Condition',
    'notes as Notes',
)

# ------------------------------------------------------------- the attached

#: An assessment hung off a riser. The search row carries the decision; the
#: per-line remaining life is on the detail, which is a call each.
ASSESSMENT = fields_of(
    'attached',
    'assessed_date as Assessed Date',
    'assessor as Assessor',
    'status_name as Assessment Status',
    'riser_state_name as Riser State',
    'present_riser_status_name as Final Condition',
    'next_inspection_type_name as Next Inspection Type',
    source='assessments',
) + fields_of(
    'attached',
    'notes as Assessment Notes',
    'worst_anomaly as Worst Anomaly',
    costly=True, source='assessments',
)

#: An inspection hung off a riser.
INSPECTION = fields_of(
    'attached',
    'date as Inspection Date',
    'type as Inspection Type',
    'status as Inspection Status',
    'created_by as Inspected By',    source='inspections',
)

#: An operation hung off a rig.
OPERATION = fields_of(
    'attached',
    'well_name as Well',
    'well_api_number as Well API',
    'latched as Latched',
    'unlatched as Unlatched',
    'days as Days On Well',
    'water_depth as Water Depth',    source='operations',
)

# ----------------------------------------------------------------- the part

#: One line of a riser, read off an assessment's anomalies. Four of these
#: per joint on a typical riser, which is why a remaining-life report is
#: four rows a joint and not one.
LINE = fields_of(
    'part',
    'part as Line',
    'remaining_life as Remaining Life (yrs)',
    'box as Box End',
    'pin as Pin End',
    'worst as Worst End',
    'severity as Severity',
    source='anomalies',
)

#: A day of a well.
DAY = fields_of(
    'part',
    'day as Date',
    'max_wave_height as Max Wave Height',
    'wave_period as Wave Period',
    'max_surface_current as Max Surface Current',
    'max_seabed_current as Max Seabed Current',
    'max_riser_angle as Max Riser Angle',
    'max_overpull as Max Overpull',
    'min_overpull as Min Overpull',
    'mud_weight as Mud Weight',
    'vessel_offset as Vessel Offset',
    'abnormalities as Abnormalities',
    source='daily_reports',
)

# ------------------------------------------------------- about the matching

#: Not read off any record: answered by how many attached. "Was this joint
#: inspected this year" is this with an `exists` reduce and a year narrow,
#: which is two of the reports this was built from.
MATCHING = (
    Field('match.exists', 'Found', 'spine', lambda _: None),
    Field('match.count', 'How Many', 'spine', lambda _: None),
)


def _catalogue(*groups) -> Dict[str, Field]:
    out: Dict[str, Field] = {}
    for group in groups:
        for one in group:
            out[one.key] = one
    return out


#: Every field, by key. A report names keys; this says what they mean.
#:
#: Keyed on `of.attribute`, so the same attribute means different things
#: depending on which object it is read from -- `spine.assessed_date` on an
#: assessment-spined report and `attached.assessed_date` where the
#: assessment hangs off a riser are both "Assessed Date" and come from
#: different objects.
FIELDS: Dict[str, Field] = _catalogue(
    RISER, ASSESSMENT_SPINE, ASSESSMENT, INSPECTION, OPERATION,
    LINE, DAY, MATCHING,
)


#: What can be the spine of a report, and what it may attach.
SPINES = {
    'risers': ('assessments', 'inspections'),
    'assessments': (),
    'inspections': (),
    'operations': ('daily_reports',),
}
