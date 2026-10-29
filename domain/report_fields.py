"""
What a report can put in a column, what each one holds, and what it costs.

Written out rather than derived from the dataclasses. Deriving them would
give every attribute a column, including the ones nobody wants in a
spreadsheet and the ones that are objects rather than values, and would
name them by their Python spelling -- "Well Api Number", "Has Buoyancy".
A list somebody reads in a picker is worth writing by hand, with a line
saying what each one is, which the builder shows on hover.

Each field says, beyond its title:

    source    which collection it belongs to -- risers, assessments,
              inspections, wells, documents, bolts, or the lines and welds
              inside an assessment. Where it sits in a row is worked out
              from the report (domain.reporting.reach).
    kind      what a condition on it looks like. A CHOICE is a value from
              one of Merit's own lists and is only ever picked from it.
    costly    whether it is on the search row or only on the record's
              detail -- one more read per record.
    about     what it is, for the hover.

What a searchAssessments row carries, from the fixture: the assessor, the
approver, the date, the status, the riser state, and the riser with the
type of the inspection it was made from. Everything else about an
assessment is the detail's. A riser's search row is its identity and
state; its dimensions and service days are on getRiser.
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

#: Said on every field only the detail has.
DETAIL = ' On the full record: one more read from Merit per record.'


def _field(source: str, path: str, title: str, kind: str = TEXT, *,
           catalog: str = '', choices: Tuple[str, ...] = (),
           costly: bool = False, about: str = '', group: str = '',
           spread: bool = False) -> Field:
    return Field(key=f'{source}.{path}', title=title, read=_get(path),
                 source=source, kind=kind, catalog=catalog, choices=choices,
                 costly=costly, path='' if spread else path,
                 about=about + (DETAIL if costly else ''), group=group,
                 spread=spread)


def _grouped(group: str, *fields: Field) -> Tuple[Field, ...]:
    """Fields under one heading in the column chooser."""
    from dataclasses import replace
    return tuple(replace(one, group=group) for one in fields)


# -------------------------------------------------------------- the risers

RISER = (
    _field('risers', 'joint_number', 'Joint Number',
           about='The joint\'s number on the rig, as marked on it.'),
    _field('risers', 'serial_number', 'Serial Number',
           about='The manufacturer\'s serial number.'),
    _field('risers', 'site_name', 'Rig',
           about='The rig the joint is on now.'),
    _field('risers', 'account', 'Account',
           about='The customer the joint belongs to.'),
    _field('risers', 'status', 'Condition', CHOICE, catalog='RiserStatuses',
           about='How damaged the joint is judged to be, None to Severe -- '
                 'its overall condition in Merit.'),
    _field('risers', 'state', 'Riser State', CHOICE, catalog='RiserStates',
           about='Where it is in its life: Active, Preserved, In Repair, '
                 'Scrapped or Not in Program.'),
    _field('risers', 'has_buoyancy', 'Buoyancy', FLAG,
           about='Whether the joint carries buoyancy modules.'),
    _field('risers', 'nominal_diameter', 'Nominal Diameter', NUMBER,
           about='The nominal bore, in inches.'),
    _field('risers', 'material', 'Material', CHOICE, catalog='RiserMaterial',
           about='The main tube\'s material.'),
    _field('risers', 'manufacturer', 'Manufacturer', CHOICE,
           catalog='Manufacturers', about='Who made the joint.'),
    _field('risers', 'model', 'Model', CHOICE, catalog='ManufacturerModels',
           about='The manufacturer\'s model of riser.'),
    _field('risers', 'exterior_coating', 'Exterior Coating', CHOICE,
           catalog='ExteriorCoating', about='Painted or not.'),
    _field('risers', 'interior_coating', 'Interior Coating', CHOICE,
           catalog='InteriorCoating', about='TSA or base metal.'),
    # The detail's.
    _field('risers', 'length', 'Length', NUMBER, costly=True,
           about='Overall length in feet. A joint well under ninety feet '
                 'is a pup.'),
    _field('risers', 'wall_thickness', 'Wall Thickness', NUMBER, costly=True,
           about='The main tube\'s nominal wall, in inches.'),
    _field('risers', 'flange_od', 'Flange OD', NUMBER, costly=True,
           about='The flange\'s outside diameter, in inches.'),
    _field('risers', 'dry_weight', 'Dry Weight', NUMBER, costly=True,
           about='Weight in air, in pounds.'),
    _field('risers', 'wet_days', 'Wet Days', NUMBER, costly=True,
           about='Days in the water over its life, as Merit totals them.'),
    _field('risers', 'preservation_days', 'Preservation Days', NUMBER,
           costly=True, about='Days spent preserved over its life.'),
    _field('risers', 'buoyancy_modules', 'Buoyancy Modules', NUMBER,
           costly=True, about='How many buoyancy modules it carries.'),
    _field('risers', 'buoyancy_manufacturer', 'Buoyancy Manufacturer',
           CHOICE, catalog='BuoyancyManufacturer', costly=True,
           about='Who made its buoyancy.'),
    _field('risers', 'monitoring_system', 'Monitoring System', CHOICE,
           catalog='MonitoringSystems', costly=True,
           about='Whether a monitoring system is fitted.'),
    _field('risers', 'in_transit', 'In Transit', FLAG, costly=True,
           about='Whether the joint is recorded as being moved.'),
    _field('risers', 'date_assigned', 'Date Assigned', DATE, costly=True,
           about='When the joint was assigned to its rig.'),
    _field('risers', 'tag1', 'Tag 1', costly=True,
           about='The first tag description on the joint.'),
    _field('risers', 'tag2', 'Tag 2', costly=True,
           about='The second tag description on the joint.'),
    _field('risers', 'rfid1', 'RFID 1', costly=True,
           about='The first RFID tag\'s number.'),
    _field('risers', 'rfid2', 'RFID 2', costly=True,
           about='The second RFID tag\'s number.'),
)

# ---------------------------------------------------------- the assessments

ASSESSMENT = (
    _field('assessments', 'assessed_date', 'Assessed Date', DATE,
           about='When the assessment was made.'),
    _field('assessments', 'assessor', 'Assessor',
           about='Who made the assessment.'),
    _field('assessments', 'approver', 'Approver',
           about='Who confirmed it.'),
    _field('assessments', 'status_name', 'Assessment Status', CHOICE,
           catalog='AssessmentStatuses',
           about='Draft, Pending, Confirmed or Rejected.'),
    _field('assessments', 'inspection_type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes',
           about='The type of the riser\'s inspection on the search row. '
                 'Merit does not reliably say it is the one this '
                 'assessment was made from.'),
    _field('assessments', 'riser_state_name', 'State When Assessed', CHOICE,
           catalog='RiserStates',
           about='The riser\'s state the assessment recorded.'),
    # The detail's, one read each.
    _field('assessments', 'present_riser_status_name', 'Final Condition',
           CHOICE, catalog='RiserStatuses', costly=True,
           about='The overall condition the assessment concluded.'),
    _field('assessments', 'wall_status_name', 'Wall Condition', CHOICE,
           catalog='RiserStatuses', costly=True,
           about='The condition the main tube wall was graded as a whole.'),
    _field('assessments', 'welds_status_name', 'Welds Condition', CHOICE,
           catalog='RiserStatuses', costly=True,
           about='The condition the welds were graded as a whole.'),
    _field('assessments', 'aux_lines_status_name', 'Aux Lines Condition',
           CHOICE, catalog='RiserStatuses', costly=True,
           about='The condition the auxiliary lines were graded as a whole.'),
    _field('assessments', 'thickness_condition_name', 'Thickness Condition',
           CHOICE, catalog='Conditions', costly=True,
           about='The condition the wall-thickness scan was graded.'),
    _field('assessments', 'thickness_life', 'Wall Life (yrs)', NUMBER,
           costly=True, about='Remaining life of the wall from its '
                              'thickness scan, in years.'),
    _field('assessments', 'next_inspection_type_name', 'Next Inspection Type',
           CHOICE, catalog='InspectionTypes', costly=True,
           about='What the assessment says the next inspection should be.'),
    _field('assessments', 'next_inspection', 'Next Inspection', DATE,
           costly=True, about='When the next inspection is due.'),
    _field('assessments', 'next_major_inspection', 'Next Major', DATE,
           costly=True, about='When the next major inspection is due.'),
    _field('assessments', 'next_standard_inspection', 'Next Standard', DATE,
           costly=True, about='When the next standard inspection is due.'),
    _field('assessments', 'next_ck_inspection', 'Next CK', DATE, costly=True,
           about='When the next choke and kill inspection is due.'),
    _field('assessments', 'non_deferred_major_inspection',
           'Major Without Deferral', DATE, costly=True,
           about='When the next major would be due had it not been '
                 'deferred.'),
    _field('assessments', 'last_major_inspection', 'Last Major', DATE,
           costly=True, about='When the last major inspection was.'),
    _field('assessments', 'last_annual_inspection', 'Last Annual', DATE,
           costly=True, about='When the last annual inspection was.'),
    _field('assessments', 'last_ck_inspection', 'Last CK', DATE, costly=True,
           about='When the last choke and kill inspection was.'),
    _field('assessments', 'current_expiry', 'Current Expiry', DATE,
           costly=True, about='When the certificate in force expires.'),
    _field('assessments', 'new_expiry', 'New Expiry', DATE, costly=True,
           about='The expiry this assessment sets for the next certificate.'),
    _field('assessments', 'zone_assessed_against_name', 'Zone', CHOICE,
           catalog='Zones', costly=True,
           about='The fatigue zone the joint was assessed against.'),
    _field('assessments', 'worst_anomaly.part', 'Worst Line', CHOICE,
           choices=LINE_ORDER, costly=True,
           about='The line in the worst condition.'),
    _field('assessments', 'worst_anomaly.severity', 'Worst Severity', CHOICE,
           catalog='Anomalies', costly=True,
           about='How bad the worst line is: None, Slight, Moderate, Fail.'),
    _field('assessments', 'asset_summary.days_wet', 'Days Wet', NUMBER,
           costly=True, about='Days in the water the assessment counted.'),
    _field('assessments', 'asset_summary.avg_mud_weight', 'Avg Mud Weight',
           NUMBER, costly=True, about='Average mud weight it saw.'),
    _field('assessments', 'asset_summary.max_mud_weight', 'Max Mud Weight',
           NUMBER, costly=True, about='Heaviest mud weight it saw.'),
    _field('assessments', 'asset_summary.max_max_wave_height',
           'Max Wave Height', NUMBER, costly=True,
           about='Highest wave height recorded while it was wet.'),
    _field('assessments', 'asset_summary.max_max_riser_angle',
           'Max Riser Angle', NUMBER, costly=True,
           about='Largest riser angle recorded while it was wet.'),
    _field('assessments', 'asset_summary.minimum_life_remaining_fatigue',
           'Min Fatigue Life (yrs)', NUMBER, costly=True,
           about='The shortest fatigue life left anywhere on the joint.'),
    _field('assessments', 'asset_summary.minimum_life_remaining_gml',
           'Min GML Life (yrs)', NUMBER, costly=True,
           about='The shortest general metal loss life left on the joint.'),
    _field('assessments', 'rejected_by', 'Rejected By', costly=True,
           about='Who rejected it, where it was rejected.'),
    _field('assessments', 'rejection_reason_name', 'Rejection Reason',
           costly=True, about='Why it was rejected.'),
    _field('assessments', 'rejection_notes', 'Rejection Notes', costly=True,
           about='What the rejection said.'),
    _field('assessments', 'notes', 'Assessment Notes', costly=True,
           about='The assessor\'s notes.'),
)

# ---------------------------------------------------------- the inspections

#: An inspection, from searchInspections. The row has no inspection date,
#: only the date the record was made, which is what Inspection.date holds.
INSPECTION = (
    _field('inspections', 'date', 'Inspection Date', DATE,
           about='When the inspection record was made -- the only date '
                 'Merit\'s search gives.'),
    _field('inspections', 'type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes', about='Major, Annual or Ad hoc.'),
    _field('inspections', 'status', 'Inspection Status', CHOICE,
           catalog='InspectionStatuses',
           about='Draft, Pending, Confirmed or Rejected.'),
    _field('inspections', 'created_by', 'Inspected By',
           about='Who made the inspection record.'),
    _field('inspections', 'confirmed_by', 'Confirmed By',
           about='Who confirmed it.'),
    # The detail's. A grade belongs to a part at an end -- the box end's
    # main tube is not the pin end's -- so what is said for the whole joint
    # says so, and each end has its own.
    _field('inspections', 'worst_grade', 'Worst Grade, Whole Joint', NUMBER,
           costly=True, group='Grades by end',
           about='The worst grade given to any part at any end, 1 to 5, '
                 'access not permitted aside. Which end and part it was is '
                 'in "Where The Worst Grade Is"; each end has its own.'),
    _field('inspections', 'worst_condition', 'Worst Condition, Whole Joint',
           CHOICE, catalog='Conditions', costly=True, group='Grades by end',
           about='The whole joint\'s worst grade, in words.'),
    _field('inspections', 'worst_parts', 'Where The Worst Grade Is',
           costly=True, group='Grades by end',
           about='The part that carries the worst grade, with its end: '
                 '"Box end › Choke Line". Where parts tie, each of them, '
                 'separated by semicolons.'),
    _field('inspections', 'box_worst_grade', 'Box End Worst Grade', NUMBER,
           costly=True, group='Grades by end',
           about='The worst grade given to any part at the box end -- its '
                 'riser hardware, its lines, its end of the main tube.'),
    _field('inspections', 'main_tube_worst_grade', 'Main Tube Worst Grade',
           NUMBER, costly=True, group='Grades by end',
           about='The worst grade given to any part recorded under the main '
                 'tube -- buoyancy, welds.'),
    _field('inspections', 'pin_worst_grade', 'Pin End Worst Grade', NUMBER,
           costly=True, group='Grades by end',
           about='The worst grade given to any part at the pin end.'),
    _field('inspections', 'part_grades', 'Grade Of Each Part', costly=True,
           spread=True, group='Grades by end',
           about='A column per part graded, named by where it is -- "Box '
                 'end › Choke Line", "Pin end › Kill Line" -- holding its '
                 'grade. The way to see every part\'s grade on one row.'),
    _field('inspections', 'parts_graded', 'Parts Graded, Whole Joint',
           NUMBER, costly=True, group='Counts over the whole joint',
           about='How many parts, at every end, were given a condition.'),
    _field('inspections', 'parts_moderate_or_worse',
           'Parts Graded 3 Or Worse, Whole Joint', NUMBER, costly=True,
           group='Counts over the whole joint',
           about='How many parts, at every end, were graded Moderate or '
                 'worse.'),
    _field('inspections', 'parts_not_reachable',
           'Parts Not Reachable, Whole Joint', NUMBER, costly=True,
           group='Counts over the whole joint',
           about='How many parts, at every end, were recorded as access not '
                 'permitted.'),
    _field('inspections', 'repairs', 'Parts Repaired, Whole Joint', NUMBER,
           costly=True, group='Counts over the whole joint',
           about='How many parts, at every end, were recorded as repaired.'),
    _field('inspections', 'rejection_reason', 'Rejection Reason', CHOICE,
           catalog='InspectionRejectionReasons', costly=True,
           group='The inspection',
           about='Why the inspection was rejected; blank where it was not.'),
    _field('inspections', 'rejection_notes', 'Rejection Notes', costly=True,
           group='The inspection',
           about='What the rejection said.'),
    _field('inspections', 'preserved', 'Inspected In Preservation', FLAG,
           costly=True, about='Whether the joint was preserved when '
                              'inspected.'),
    _field('inspections', 'every_part', 'Every part, every field',
           costly=True, spread=True, group='Everything recorded',
           about='A column for each part and each thing recorded on it, '
                 'named by end and part -- "Box end › Choke Line › '
                 'Condition", "Box end › Choke Line › Surface finish › '
                 'Pitting › A" -- as many as the run finds. One row per '
                 'inspection, very wide; to read parts as rows, split the '
                 'rows into each part instead.'),
)

# ------------------------------------------------- inside an inspection

def _reading(key: str, title: str, kind: str = NUMBER, about: str = '',
             catalog: str = '') -> Field:
    return _field('parts', f'readings.{key}', title, kind, catalog=catalog,
                  about=about or f'{title}, as the inspector recorded it on '
                                  f'this part.')


def _block(path: str, title: str, keys: Tuple[str, ...],
           about: str) -> Field:
    """
    A block of readings: one choice, a column per zone and row the run
    finds, named the way the inspection viewer names them.
    """
    return Field(f'parts.{path}', title,
                 read=lambda part: part.block(*keys) if part is not None
                 else None,
                 source='parts', spread=True, group='Readings, zone by zone',
                 about=about)


#: The keys Merit records the seals under. What they measure depends on the
#: inspection: see domain.recorded.ANNUAL_SEALS and MAJOR_SEALS.
SEAL_KEYS = ('innerSealDepth', 'innerSealWidth', 'outerSealDepth',
             'outerSealWidth', 'innerThirdSeal1', 'innerThirdSeal2',
             'outerThirdSeal1', 'outerThirdSeal2')

#: One part of an inspection -- a row each once the rows are split into
#: parts, End and Part saying where it is: a grade means nothing without
#: them, since the box end and the pin end both have a choke line and the
#: box end has its own part of the main tube.
#:
#: Only what Merit is seen to send has a field of its own here -- every
#: key below is in a captured inspection in tests/fixtures/ (see
#: test_report_part_fields_are_evidenced). What a part records differs by
#: part, by the kind of inspection and by the connector; whatever else it
#: sent is in "Everything else recorded", named from Merit's own keys.
PART = _grouped(
    'The part',
    _field('parts', 'end', 'End', CHOICE,
           choices=('Box end', 'Main tube', 'Pin end'),
           about='Which end of the joint the part is at: box end, main '
                 'tube or pin end. The same part can be at more than one.'),
    _field('parts', 'name', 'Part',
           about='The part inspected, as Merit names it: Riser Hardware, '
                 'Choke Line, Kill Line, Main Tube, Buoyancy Module, Weld A '
                 'Pin-End, NDT.'),
    _field('parts', 'label', 'End › Part',
           about='The part with its end, in one column: "Box end › Choke '
                 'Line", "Box end › Main Tube".'),
    _field('parts', 'grade_number', 'Grade', NUMBER,
           about='The grade this part was given at this end, 1 (no damage) '
                 'to 5; 0 is access not permitted; blank where none was '
                 'given.'),
    _field('parts', 'condition_name', 'Condition', CHOICE,
           catalog='Conditions',
           about='The grade this part was given at this end, in words.'),
    _field('parts', 'access_not_permitted', 'Access Not Permitted', FLAG,
           about='Whether the part was graded as unreachable.'),
    _field('parts', 'notes', 'Part Notes',
           about='What the inspector wrote about the part.'),
    _field('parts', 'photo_count', 'Photographs', NUMBER,
           about='How many photographs are attached to the part.'),
) + _grouped(
    'Repair',
    _field('parts', 'repaired', 'Repair Performed', FLAG,
           about='Whether the part was repaired during the inspection.'),
    _field('parts', 'post_repair_grade', 'Grade After Repair', NUMBER,
           about='The grade after the repair; blank where none was done.'),
    _field('parts', 'repair_notes', 'Repair Notes',
           about='What was done; blank where nothing was repaired.'),
) + _grouped(
    'Tests and seal',
    _field('parts', 'manual_ndt', 'Manual NDT (LP)', CHOICE,
           choices=('Passed', 'Failed'),
           about='The manual NDT (LP) test on the part: passed or failed; '
                 'blank where it was not done.'),
    _reading('preRepairThreadCondition', 'Thread Condition', NUMBER,
             about='The thread\'s condition as found, graded 1 to 5.'),
    _reading('sealChanged', 'Seal Changed', FLAG,
             about='Whether the seal was changed.'),
    _reading('sealChangedDate', 'Seal Changed On', TEXT,
             about='When the seal was changed, as recorded.'),
    _reading('sealPartNumber', 'Seal Part Number', TEXT,
             about='The part number of the seal fitted.'),
    _reading('wallThickness', 'Part Wall Thickness', NUMBER,
             about='The wall thickness recorded on the part; blank where '
                   'Merit sent its zero for none.'),
) + (
    _block('wall_conditions', 'Wall Conditions', ('preRepair',),
           'The wall\'s condition as found, zone by zone (A, B1, B2, C …), '
           'graded 1 to 5 -- a column per zone.'),
    _block('surface_finish', 'Surface Finish', ('preRepairSurfaceFinish',),
           'Surface finish as found, graded zone by zone -- a column per '
           'zone. On an annual the rows are pitting and scoring; on a major '
           'or ad hoc Merit records the seal groove and the through bore '
           'under the same keys, and they are named so.'),
    _block('dimensions', 'Dimensions', ('preRepairReading',),
           'Dimensions as found at 0 and 90 degrees, zone by zone. On a '
           'major or ad hoc this is the wall ID, named "Wall ID '
           'Dimensions".'),
    _block('seals', 'Seal Readings', SEAL_KEYS,
           'On an annual, each seal\'s depth and width and the third seal '
           'readings; on a major or ad hoc, each seal groove\'s ID at 0 and '
           '90 degrees -- Merit uses the same keys for both, so each is '
           'named for what it is, a column each.'),
    _block('through_bore', 'Through Bore', ('throughBoreId',),
           'The through bore\'s ID at 0 and 90 degrees, zone by zone.'),
    _block('lifting_tool_bore', 'Lifting Tool Bore', ('liftingToolId',),
           'The lifting tool bore at 0 and 90 degrees, zone by zone.'),
)

#: The recorded keys a part field above already names, which "everything
#: else" so leaves out: with every named field chosen as well, each value
#: is in the sheet once.
NAMED_ON_PART = frozenset(
    {one.path.partition('.')[2] for one in PART
     if one.path.startswith('readings.')}
    | {'repairPerformed', 'postRepairCondition', 'repairNotes', 'lP',
       'preRepair', 'preRepairSurfaceFinish', 'preRepairReading',
       'throughBoreId', 'liftingToolId'} | set(SEAL_KEYS))

PART += (
    Field('parts.everything', 'Everything else recorded on the part',
          read=lambda part: part.rest(NAMED_ON_PART)
          if part is not None else None,
          source='parts', spread=True, group='Everything recorded',
          about='A column for each other thing Merit recorded on any part '
                'in the run, named from Merit\'s own keys -- after-repair '
                'readings, a connector\'s cam ring and locking dogs, '
                'whatever a part carries that has no field above.'),
)

# ---------------------------------------------------------------- the wells

OPERATION = (
    _field('operations', 'well_name', 'Well', about='The well\'s name.'),
    _field('operations', 'well_api_number', 'Well API',
           about='The well\'s API number.'),
    _field('operations', 'rig_name', 'Rig', about='The rig that drilled it.'),
    _field('operations', 'latched', 'Latched', DATE,
           about='When the riser was latched on.'),
    _field('operations', 'unlatched', 'Unlatched', DATE,
           about='When it was unlatched; blank while still on the well.'),
    _field('operations', 'days', 'Days On Well', NUMBER,
           about='Days from latch to unlatch, or to today.'),
    _field('operations', 'water_depth', 'Water Depth', NUMBER,
           about='The water depth at the well.'),
)

# ------------------------------------------------- inside an assessment

#: One line of a riser, read off an assessment's anomalies. Up to six a
#: joint. Only on the detail; the split that reaches them is what costs the
#: reads, not each column.
LINE = (
    _field('lines', 'part', 'Line', CHOICE, choices=LINE_ORDER,
           about='Main Tube, Choke Line, Kill Line, Mud Boost or a '
                 'hydraulic line.'),
    _field('lines', 'remaining_life', 'Remaining Life (yrs)', NUMBER,
           about='The line\'s remaining life the assessment gave, in years. '
                 'Usually only on a major\'s assessment.'),
    _field('lines', 'severity', 'Severity', CHOICE, catalog='Anomalies',
           about='The worse of the box and pin ends: None, Slight, '
                 'Moderate, Fail.'),
    _field('lines', 'box_severity', 'Box End', CHOICE, catalog='Anomalies',
           about='The anomaly recorded at the box end.'),
    _field('lines', 'pin_severity', 'Pin End', CHOICE, catalog='Anomalies',
           about='The anomaly recorded at the pin end.'),
)

WELD = (
    _field('welds', 'name', 'Weld', CHOICE, choices=WELDS,
           about='Weld A, B or C.'),
    _field('welds', 'condition', 'Weld Condition', NUMBER,
           about='The weld\'s condition grade.'),
    _field('welds', 'life', 'Weld Life (yrs)', NUMBER,
           about='The weld\'s remaining life, in years.'),
)

#: A day of a well, from getDailyReports: one read a well. Linked to a well,
#: "every daily reading" is a row a day.
DAY = _grouped(
    'The day',
    _field('daily_reports', 'day', 'Date', DATE,
           about='The day the readings are for.'),
    _field('daily_reports', 'abnormalities', 'Abnormalities',
           about='Anything out of the ordinary, as written on the rig.'),
) + _grouped(
    'Sea',
    _field('daily_reports', 'max_wave_height', 'Max Wave Height', NUMBER,
           about='The highest wave height that day.'),
    _field('daily_reports', 'wave_period', 'Wave Period', NUMBER,
           about='The wave period.'),
    _field('daily_reports', 'max_surface_current', 'Max Surface Current',
           NUMBER, about='The strongest surface current that day.'),
    _field('daily_reports', 'max_seabed_current', 'Max Seabed Current',
           NUMBER, about='The strongest current at the seabed that day.'),
    _field('daily_reports', 'current_duration', 'Current Duration', NUMBER,
           about='How long the current ran high, as Merit records it.'),
) + _grouped(
    'Rig',
    _field('daily_reports', 'max_riser_angle', 'Max Riser Angle', NUMBER,
           about='The largest riser angle that day.'),
    _field('daily_reports', 'max_overpull', 'Max Overpull', NUMBER,
           about='The highest overpull that day.'),
    _field('daily_reports', 'min_overpull', 'Min Overpull', NUMBER,
           about='The lowest overpull that day.'),
    _field('daily_reports', 'mud_weight', 'Mud Weight', NUMBER,
           about='The mud weight that day.'),
    _field('daily_reports', 'vessel_offset', 'Vessel Offset', NUMBER,
           about='How far the vessel was off the well.'),
) + (
    _field('daily_reports', 'everything', 'Everything else recorded',
           spread=True, group='Everything recorded',
           about='A column for each other value Merit sends for a day, by '
                 'its own name -- whatever it holds, including readings no '
                 'list here names yet.'),
)

# -------------------------------------------------------------- the library

LIBRARY = (
    _field('library', 'title', 'Title', about='The document\'s title.'),
    _field('library', 'type_name', 'Document Type', CHOICE,
           catalog='DocumentTypes',
           about='Certificate, data book, disposition report and so on.'),
    _field('library', 'number', 'Document Number',
           about='The certificate or document number.'),
    _field('library', 'issued_by', 'Issued By', about='Who issued it.'),
    _field('library', 'issued', 'Issue Date', DATE, about='When it was '
                                                          'issued.'),
    _field('library', 'expires', 'Expiry Date', DATE,
           about='When it expires; blank where it does not.'),
    _field('library', 'in_date', 'In Date', FLAG,
           about='Whether it has not expired yet.'),
    _field('library', 'created', 'Added', DATE,
           about='When it was put in the library.'),
    _field('library', 'revision', 'Revision', about='Its revision.'),
    _field('library', 'filename', 'File Name',
           about='The file\'s name as uploaded.'),
    _field('library', 'size_kb', 'Size (KB)', NUMBER,
           about='The file\'s size.'),
    _field('library', 'rig', 'Rig',
           about='The rig whose library it is in.'),
)

#: The one document Merit holds against a riser as current -- its
#: certificate -- read off the riser itself, one read a joint.
CERTIFICATE = (
    _field('certificates', 'number', 'Certificate Number',
           about='The number of the certificate in force.'),
    _field('certificates', 'type_name', 'Certificate Type', CHOICE,
           catalog='DocumentTypes', about='What kind of certificate it is.'),
    _field('certificates', 'issued_by', 'Certificate Issued By',
           about='Who issued it.'),
    _field('certificates', 'issued', 'Certificate Issued', DATE,
           about='When it was issued.'),
    _field('certificates', 'expires', 'Certificate Expiry', DATE,
           about='When it expires.'),
    _field('certificates', 'in_date', 'Certificate In Date', FLAG,
           about='Whether it has not expired yet.'),
    _field('certificates', 'title', 'Certificate Title',
           about='Its title.'),
    _field('certificates', 'filename', 'Certificate File',
           about='The file\'s name as uploaded.'),
)

# ------------------------------------------------------- bolts and inserts

BOLT = (
    _field('bolts', 'serial_number', 'Bolt Serial Number',
           about='The bolt or insert\'s serial number.'),
    _field('bolts', 'tag', 'Tag', about='Its tag.'),
    _field('bolts', 'kind', 'Bolt or Insert', CHOICE, catalog='AssetTypes',
           about='Whether it is a bolt or an insert.'),
    _field('bolts', 'rig', 'Rig', about='The rig it is on.'),
    _field('bolts', 'state', 'State', CHOICE, catalog='RiserStates',
           about='Active, Preserved, In Repair, Scrapped or Not in '
                 'Program.'),
    _field('bolts', 'condition', 'Condition', CHOICE,
           catalog='RiserStatuses', about='Its condition, None to Severe.'),
    _field('bolts', 'riser_model', 'Riser Model',
           about='The model of riser it fits.'),
    _field('bolts', 'next_inspection', 'Next Inspection', DATE,
           about='When its next inspection is due.'),
    _field('bolts', 'next_inspection_type', 'Next Inspection Type', CHOICE,
           catalog='InspectionTypes', about='What its next inspection is.'),
    _field('bolts', 'certificate_issued', 'Certificate Issued', DATE,
           about='When its certificate was issued.'),
    _field('bolts', 'certificate_expires', 'Certificate Expiry', DATE,
           about='When its certificate expires.'),
    # The detail's, one read each.
    _field('bolts', 'material', 'Material', costly=True,
           about='Its material grade.'),
    _field('bolts', 'part_number', 'Part Number', costly=True,
           about='The manufacturer\'s part number.'),
    _field('bolts', 'nominal_diameter', 'Nominal Diameter', NUMBER,
           costly=True, about='Its nominal diameter.'),
    _field('bolts', 'nominal_length', 'Nominal Length', NUMBER, costly=True,
           about='Its nominal length.'),
    _field('bolts', 'riser_serial', 'Fitted To Riser', costly=True,
           about='The serial number of the riser it is fitted to.'),
    _field('bolts', 'flange_position', 'Flange Position', costly=True,
           about='Which position on the flange it is in.'),
    _field('bolts', 'manufacturer', 'Manufacturer', costly=True,
           about='The riser manufacturer it is made for.'),
    _field('bolts', 'heat_number', 'Heat Number', costly=True,
           about='The heat number of its material.'),
    _field('bolts', 'marking', 'Marking', costly=True,
           about='What is marked on it.'),
    _field('bolts', 'hardness_min', 'Min Hardness', NUMBER, costly=True,
           about='The lowest hardness required.'),
    _field('bolts', 'hardness_max', 'Max Hardness', NUMBER, costly=True,
           about='The highest hardness allowed.'),
    _field('bolts', 'hardness_units', 'Hardness Units', costly=True,
           about='The scale the hardness is given in.'),
    _field('bolts', 'manufactured', 'Manufactured', DATE, costly=True,
           about='When it was made.'),
    _field('bolts', 'rfid', 'RFID', costly=True, about='Its RFID tag.'),
)

BOLT_INSPECTION = (
    _field('bolt_inspections', 'date', 'Inspection Date', DATE,
           about='When the inspection record was made.'),
    _field('bolt_inspections', 'type', 'Inspection Type', CHOICE,
           catalog='InspectionTypes', about='Major, Annual or Ad hoc.'),
    _field('bolt_inspections', 'status', 'Inspection Status', CHOICE,
           catalog='InspectionStatuses',
           about='Draft, Pending, Confirmed or Rejected.'),
    _field('bolt_inspections', 'created_by', 'Inspected By',
           about='Who made the record.'),
    _field('bolt_inspections', 'confirmed_by', 'Confirmed By',
           about='Who confirmed it.'),
    _field('bolt_inspections', 'serial_number', 'Serial Number',
           about='The serial number of the bolt or insert inspected.'),
    _field('bolt_inspections', 'kind', 'Bolt or Insert', CHOICE,
           catalog='AssetTypes', about='Whether a bolt or an insert was '
                                       'inspected.'),
    _field('bolt_inspections', 'rig', 'Inspected On Rig',
           about='The rig it was on.'),
)

# ------------------------------------------------------- about the matching

#: Not read off any record: answered by how many of a link matched. One
#: pair per kind of record that can be linked.
MATCHING = (
    Field('assessments.found', 'Any Assessment', source='assessments',
          kind=FLAG, counts='exists',
          about='Whether the riser has an assessment that matches.'),
    Field('assessments.count', 'Assessments', source='assessments',
          kind=NUMBER, counts='count',
          about='How many of its assessments match.'),
    Field('inspections.found', 'Any Inspection', source='inspections',
          kind=FLAG, counts='exists',
          about='Whether the riser has an inspection that matches.'),
    Field('inspections.count', 'Inspections', source='inspections',
          kind=NUMBER, counts='count',
          about='How many of its inspections match.'),
    Field('operations.found', 'Any Well', source='operations',
          kind=FLAG, counts='exists',
          about='Whether its rig drilled a well that matches.'),
    Field('operations.count', 'Wells', source='operations',
          kind=NUMBER, counts='count',
          about='How many wells its rig drilled that match.'),
    Field('certificates.found', 'Has A Certificate', source='certificates',
          kind=FLAG, counts='exists',
          about='Whether Merit holds a certificate against the riser.'),
    Field('bolt_inspections.found', 'Any Inspection',
          source='bolt_inspections', kind=FLAG, counts='exists',
          about='Whether it has an inspection that matches.'),
    Field('bolt_inspections.count', 'Inspections',
          source='bolt_inspections', kind=NUMBER, counts='count',
          about='How many of its inspections match.'),
    Field('daily_reports.found', 'Any Daily Reading', source='daily_reports',
          kind=FLAG, counts='exists',
          about='Whether the well has a daily reading that matches.'),
    Field('daily_reports.count', 'Days Reported', source='daily_reports',
          kind=NUMBER, counts='count',
          about='How many of its days match.'),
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
    CERTIFICATE, BOLT, BOLT_INSPECTION, PART, MATCHING,
)

#: The headings the longer lists are read under in the column chooser, by
#: field key. Fields declared with a group of their own keep it.
GROUPS = {
    'Identity': ('risers.joint_number', 'risers.serial_number',
                 'risers.site_name', 'risers.account', 'risers.tag1',
                 'risers.tag2', 'risers.rfid1', 'risers.rfid2',
                 'risers.date_assigned', 'risers.in_transit'),
    'Condition and state': ('risers.status', 'risers.state'),
    'Build': ('risers.has_buoyancy', 'risers.nominal_diameter',
              'risers.material', 'risers.manufacturer', 'risers.model',
              'risers.exterior_coating', 'risers.interior_coating',
              'risers.length', 'risers.wall_thickness', 'risers.flange_od',
              'risers.dry_weight', 'risers.buoyancy_modules',
              'risers.buoyancy_manufacturer', 'risers.monitoring_system'),
    'Service': ('risers.wet_days', 'risers.preservation_days'),
    'The decision': ('assessments.assessed_date', 'assessments.assessor',
                     'assessments.approver', 'assessments.status_name',
                     'assessments.inspection_type',
                     'assessments.riser_state_name',
                     'assessments.present_riser_status_name',
                     'assessments.notes'),
    'Conditions found': ('assessments.wall_status_name',
                         'assessments.welds_status_name',
                         'assessments.aux_lines_status_name',
                         'assessments.thickness_condition_name',
                         'assessments.thickness_life',
                         'assessments.worst_anomaly.part',
                         'assessments.worst_anomaly.severity',
                         'assessments.zone_assessed_against_name'),
    'Due dates': ('assessments.next_inspection_type_name',
                  'assessments.next_inspection',
                  'assessments.next_major_inspection',
                  'assessments.next_standard_inspection',
                  'assessments.next_ck_inspection',
                  'assessments.non_deferred_major_inspection',
                  'assessments.current_expiry', 'assessments.new_expiry'),
    'Last inspections': ('assessments.last_major_inspection',
                         'assessments.last_annual_inspection',
                         'assessments.last_ck_inspection'),
    'Service history': ('assessments.asset_summary.days_wet',
                        'assessments.asset_summary.avg_mud_weight',
                        'assessments.asset_summary.max_mud_weight',
                        'assessments.asset_summary.max_max_wave_height',
                        'assessments.asset_summary.max_max_riser_angle',
                        'assessments.asset_summary.'
                        'minimum_life_remaining_fatigue',
                        'assessments.asset_summary.'
                        'minimum_life_remaining_gml'),
    'Rejection': ('assessments.rejected_by',
                  'assessments.rejection_reason_name',
                  'assessments.rejection_notes'),
    'The inspection': ('inspections.date', 'inspections.type',
                       'inspections.status', 'inspections.created_by',
                       'inspections.confirmed_by', 'inspections.preserved'),

}


def _headed(fields: Dict[str, Field]) -> Dict[str, Field]:
    from dataclasses import replace
    group_of = {key: group for group, keys in GROUPS.items() for key in keys}
    return {key: (one if one.group or key not in group_of
                  else replace(one, group=group_of[key]))
            for key, one in fields.items()}


FIELDS = _headed(FIELDS)

#: What each source is called where a person reads it.
SOURCE_TITLES = {
    'risers': 'Riser',
    'assessments': 'Assessment',
    'inspections': 'Inspection',
    'operations': 'Well',
    'lines': 'Line',
    'welds': 'Weld',
    'daily_reports': 'Daily reading',
    'parts': 'Inspection part',
    'library': 'Document',
    'certificates': 'Certificate',
    'bolts': 'Bolt / insert',
    'bolt_inspections': 'Bolt inspection',
}


def of_source(source: str, counted: bool = False):
    """A source's fields: the ones read off it, or the ones counting it."""
    return [one for one in FIELDS.values()
            if one.source == source and bool(one.counts) == counted]


#: Conditions about an assessment's lines and welds, not columns. Whether
#: one is about any of them or about the row's own is the link's to say --
#: Attach.per_part -- not the condition's.
def _parts(head: str, group, source: str = 'assessments'
           ) -> Tuple[Field, ...]:
    noun = {'anomalies': 'Line', 'welds': 'Weld', 'parts': 'Part'}[head]
    return tuple(
        Field(key=f'{source}.{head}.{one.path}',
              title=f"{noun}'s {one.title.replace(' (yrs)', '').lower()}",
              source=source, kind=one.kind, catalog=one.catalog,
              choices=one.choices, costly=True, path=f'{head}.{one.path}',
              about=one.about)
        for one in group
        if one.path and one.path not in ('part', 'name', 'label'))


ANY_LINE = _parts('anomalies', LINE)
ANY_WELD = _parts('welds', WELD)
#: "A part's grade is at least 4": an inspection that found anything that bad.
ANY_PART = _parts('parts', [one for one in PART if one.group in (
    'The part', 'Repair', 'Tests and seal') and one.path],
    source='inspections')

CONDITION_ONLY: Dict[str, Field] = {one.key: one
                                    for one in ANY_LINE + ANY_WELD + ANY_PART}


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
                                  'parts')


# ------------------------------------------------- reports saved before this

#: Keys the first version used that are not a plain rename.
_RENAMED = {
    'assessments.worst_anomaly': 'assessments.worst_anomaly.part',
    # An inspection part's readings, which were briefly one column a key,
    # are now a block each, named for what each measures.
    **{f'parts.readings.{key}': 'parts.seals' for key in SEAL_KEYS},
    'parts.readings.throughBoreId': 'parts.through_bore',
    'parts.readings.liftingToolId': 'parts.lifting_tool_bore',
    'parts.readings.lP': 'parts.manual_ndt',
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
    if _RENAMED.get(key) in FIELDS:
        return _RENAMED[key]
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
