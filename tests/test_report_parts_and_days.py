"""
What the inspection viewer shows, in a report: an inspection's parts, each
with every reading recorded on it, and a well's daily readings.

The parts come from the captured inspection detail, so what is proved is
that a part reported here is the part the viewer shows -- "Box end › Choke
Line", its grade, its notes, and the dozens of readings under it -- and
that a reading this code has no name for yet still reaches a column.
"""
import json
import pathlib
from dataclasses import replace

from domain.report_fields import FIELDS
from domain.reporting import (Attach, Report, cells,
                              spread_labels, titles)
from features.reports import gather, page, rules, wording

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
STEP = ' › '


def fixture(name):
    return json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))


class FakeMerit:
    def __init__(self):
        self.asked = []

    def risers_on_site(self, site_id, *, every_state=False):
        return [{'id': 'r-1', 'jointNumber': 'J1', 'serialNumber': 'S1',
                 'site': {'name': 'Tidal Action'}}]

    def inspection_rows(self, site_ids, count=2000, **_):
        return [{'id': 'i-1', 'dateCreated': 1786053600,
                 'status': {'id': 3, 'name': 'CONFIRMED'},
                 'type': {'id': 1, 'name': 'Major'},
                 'riser': {'id': 'r-1', 'jointNumber': 'J1'}}]

    def get_inspection_detail(self, mark):
        self.asked.append(('inspection', mark))
        return fixture('get_inspection_full')

    def search_operations(self, site_ids, count=500, **_):
        return [{'id': 'w-1', 'wellName': 'Shenandoah 4',
                 'rig': {'id': 's-1', 'name': 'Tidal Action'},
                 'latchDate': 1767225600, 'unlatchDate': None}]

    def get_daily_reports(self, operation_id):
        self.asked.append(('days', operation_id))
        return [{'id': 'd-1', 'date': 1767312000, 'maxWaveHeight': 2.5,
                 'maxRiserAngle': 1.2, 'abnormalities': ''},
                {'id': 'd-2', 'date': 1767398400, 'maxWaveHeight': 4.1,
                 'maxRiserAngle': 2.8, 'heaveAmplitude': 1.7,
                 'abnormalities': 'Riser angle alarm at 03:00'}]


class BothKinds(FakeMerit):
    """An annual (the full capture) and an ad hoc on the same joint."""

    def inspection_rows(self, site_ids, count=2000, **_):
        rows = super().inspection_rows(site_ids, count)
        return rows + [dict(rows[0], id='i-2', dateCreated=1733724000,
                            type={'id': 3, 'name': 'Ad Hoc'})]

    def get_inspection_detail(self, mark):
        if 'i-2' not in str(mark):
            return super().get_inspection_detail(mark)
        self.asked.append(('inspection', mark))
        held = dict(fixture('get_assessment')['inspections'][1], id='i-2')
        return {'inspection': held}


def run(report, merit=None):
    merit = merit or FakeMerit()
    rows = gather.run(merit, report, ['s-1'], FIELDS)
    return rows, cells(report, rows, FIELDS), merit


def each_part(columns=()):
    report = page.split(page.starting('inspections', 'x'), 'parts')
    return replace(report, columns=report.columns + tuple(columns))


# -- each part of an inspection ---------------------------------------------

def test_an_inspection_splits_into_its_parts_in_the_viewers_order():
    _, out, _ = run(each_part())
    assert [(r['End'], r['Part']) for r in out] == [
        ('Box end', 'Riser Hardware'), ('Box end', 'NDT'),
        ('Box end', 'Choke Line'), ('Main tube', 'Buoyancy Module'),
        ('Pin end', 'Kill Line')]
    choke = out[2]
    assert choke['Grade'] == 4
    assert choke['Part Notes'].startswith('Connector previously polished')


def test_each_part_is_offered_on_an_inspection_and_greyed_on_an_assessment():
    on_inspection = {o.value: o for o in rules.split_options(
        page.starting('inspections', 'x'))}
    assert on_inspection['parts'].enabled
    assert not on_inspection['anomalies'].enabled
    on_assessment = {o.value: o for o in rules.split_options(
        page.starting('assessments', 'x'))}
    assert not on_assessment['parts'].enabled
    assert 'inspection' in on_assessment['parts'].why


def test_the_sentence_says_each_part():
    said = wording.sentence(each_part())
    assert 'part' in said and 'line' not in said


# -- what a part carries, and only what Merit is seen to send ----------------

def _recorded_on_riser_inspections():
    """Every key a part carries in the captured riser inspections."""
    seen = set()

    def walk(held):
        if isinstance(held, dict):
            if isinstance(held.get('components'), dict):
                for end in held['components'].values():
                    for part in (end.get('subComponents') or {}).values():
                        seen.update(part)
            for value in held.values():
                walk(value)
        elif isinstance(held, list):
            for value in held:
                walk(value)

    for name in ('get_inspection', 'get_inspection_full', 'get_assessment',
                 'get_assessment_live', 'get_assessment_wrapped',
                 'save_inspection_ndt'):
        walk(fixture(name))
    return seen


def test_report_part_fields_are_evidenced():
    """
    domain/GAPS.md: a field needs a fixture showing Merit sends it. Every
    key a part field names is on a part of a captured riser inspection --
    not a bolt inspection's, not a guess from a label list.
    """
    from domain.report_fields import NAMED_ON_PART
    unseen = sorted(NAMED_ON_PART - _recorded_on_riser_inspections())
    assert unseen == []


def test_every_part_field_says_what_it_is_and_has_a_heading():
    parts = [f for f in FIELDS.values() if f.source == 'parts']
    assert all(f.about for f in parts)
    assert all(f.group for f in parts)


def test_a_block_of_readings_becomes_a_column_per_zone():
    report = each_part(('parts.wall_conditions', 'parts.surface_finish',
                        'parts.dimensions', 'parts.seals'))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    choke = out[2]
    assert choke[f'Wall conditions{STEP}B1'] == 4
    assert choke[f'Surface finish{STEP}Pitting{STEP}A'] == 2
    assert choke[f'Surface finish{STEP}Scoring{STEP}B'] == 3
    assert choke[f'Dimensions{STEP}At 90 deg{STEP}C'] == 6.009, 'a number'
    assert choke[f'Seal dimensions{STEP}Inner seal{STEP}Depth'] == 6.5
    assert 'Surface Finish' not in heads, 'a block is its zones, not one'


def test_a_major_s_readings_are_named_for_what_a_major_measures():
    """
    An ad hoc (read as a major) records the seal groove IDs under the keys
    an annual keeps seal depth and width in, and the seal groove and the
    through bore under "pitting" and "scoring". Two inspections of the two
    kinds give two sets of columns, never one heading over both.
    """
    report = each_part(('parts.seals', 'parts.surface_finish',
                        'parts.dimensions'))
    rows, out, _ = run(report, merit=BothKinds())
    heads = titles(report, FIELDS, rows)
    assert f'Seal dimensions{STEP}Inner seal{STEP}Depth' in heads
    assert f'Seal groove ID{STEP}Primary{STEP}At 0 deg' in heads
    major_choke = next(r for r in out if r['Part'] == 'Choke Line'
                       and r['Inspection Type'] != 'Annual')
    assert major_choke[f'Seal groove ID{STEP}Primary{STEP}At 0 deg'] == 165.14
    assert major_choke.get(f'Seal dimensions{STEP}Inner seal{STEP}Depth') \
        is None
    assert major_choke[f'Surface finish{STEP}Through bore{STEP}B'] == 3
    assert major_choke[f'Wall ID Dimensions{STEP}At 0 deg{STEP}A'] == 152.64


def test_everything_else_holds_only_what_has_no_field_of_its_own():
    named = tuple(key for key, one in FIELDS.items()
                  if one.source == 'parts' and key != 'parts.everything')
    report = replace(each_part(), columns=named + ('parts.everything',))
    rows, out, _ = run(report, merit=BothKinds())
    heads = titles(report, FIELDS, rows)
    assert len(heads) == len(set(heads)), 'no value is in the sheet twice'
    rest = list(spread_labels(report, rows, FIELDS)['parts.everything'])
    assert not [h for h in rest if h.split(STEP)[0] in (
        'Wall conditions', 'Surface finish', 'Dimensions', 'Seal dimensions',
        'Seal groove ID', 'Third seal', 'Through bore', 'Manual NDT (LP)',
        'Repair performed', 'Condition', 'Notes')], rest


def test_one_row_an_inspection_says_which_end_each_grade_is_from():
    report = replace(page.starting('inspections', 'x'), columns=(
        'risers.joint_number', 'inspections.part_grades',
        'inspections.box_worst_grade', 'inspections.main_tube_worst_grade',
        'inspections.pin_worst_grade', 'inspections.worst_parts'))
    rows, out, _ = run(report)
    assert len(out) == 1
    row = out[0]
    assert row[f'Box end{STEP}Choke Line'] == 4
    assert row[f'Pin end{STEP}Kill Line'] == 3
    assert (row['Box End Worst Grade'], row['Main Tube Worst Grade'],
            row['Pin End Worst Grade']) == (4, 3, 3)
    assert row['Where The Worst Grade Is'] == f'Box end{STEP}Choke Line'


def test_one_row_an_inspection_can_carry_every_part_s_every_reading():
    report = replace(page.starting('inspections', 'x'),
                     columns=('risers.joint_number', 'inspections.every_part'))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    assert len(out) == 1
    assert out[0][f'Box end{STEP}Choke Line{STEP}Condition'] == 4
    assert f'Box end{STEP}Choke Line{STEP}Surface finish{STEP}Pitting{STEP}A' \
        in heads


def test_conditions_on_parts_are_asked_of_one_part():
    """
    "A part at the box end graded 4 or worse" is not met by a box-end part
    graded 1 and a pin-end part graded 4 -- which asking each condition of
    any part on its own would let through.
    """
    from domain.model import Inspection
    from domain.reporting import Narrow, all_hold
    held = Inspection.from_merit({'inspection': {
        'id': 'i', 'type': {'id': 2, 'name': 'Annual'}, 'components': {
            'box': {'name': 'Box-End', 'subComponents': {
                'chokeLine': {'name': 'Choke Line', 'condition': {'id': '1'}}}},
            'pin': {'name': 'Pin-End', 'subComponents': {
                'killLine': {'name': 'Kill Line', 'condition': {'id': '4'}}}},
        }}})
    bad = Narrow('parts.grade_number', at_least=4)
    assert all(rule.holds(held) for rule in
               (Narrow('parts.end', equals='Box end'), bad)), \
        'each on its own is met -- by different parts'
    assert not all_hold((Narrow('parts.end', equals='Box end'), bad), held)
    assert all_hold((Narrow('parts.end', equals='Pin end'), bad), held)


def test_the_sentence_says_one_part_has_all_of_it():
    report = page.linked(page.starting('risers', 'x'), 'inspections')
    from domain.reporting import Narrow
    link = replace(report.link('inspections'), where=(
        Narrow('parts.end', among=('Box end',)),
        Narrow('parts.grade_number', at_least=4)))
    said = wording.sentence(report.with_link(link))
    assert "one part's end is Box end and its grade is at least 4" in said, \
        said


def test_a_condition_can_be_on_any_part_of_an_inspection():
    report = page.starting('risers', 'x')
    report = page.linked(report, 'inspections')
    on = rules.condition_fields(report, rules.on_link('inspections'))
    paths = {c.path for c in on}
    assert {'parts.end', 'parts.grade_number'} <= paths


def test_a_saved_column_of_a_seal_reading_opens_as_the_seal_block():
    from domain.report_fields import migrate
    assert migrate('parts.readings.innerSealDepth', 'inspections') == \
        'parts.seals'
    assert migrate('parts.readings.lP', 'inspections') == 'parts.manual_ndt'
    assert migrate('parts.readings.measuredHardness', 'inspections') is None, \
        'a bolt inspection\'s, never a riser part\'s'


# -- a well's daily readings --------------------------------------------------

def test_a_well_carries_its_latest_daily_reading():
    report = page.linked(page.starting('operations', 'x'), 'daily_reports')
    _, out, merit = run(report)
    assert ('days', 'w-1') in merit.asked
    assert out[0]['Max Wave Height'] == 4.1, 'the latest day'


def test_every_daily_reading_can_be_a_row_with_everything_else_recorded():
    report = page.linked(page.starting('operations', 'x'), 'daily_reports')
    link = replace(report.link('daily_reports'), reduce='all')
    report = replace(report.with_link(link),
                     columns=report.columns + ('daily_reports.everything',))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    assert len(out) == 2
    assert 'Heave amplitude' in heads, 'a reading with no field of its own'
    assert out[1]['Heave amplitude'] == 1.7
    assert 'Max Wave Height' in heads and heads.count('Max Wave Height') == 1


def test_daily_readings_are_offered_on_a_well():
    report = page.starting('operations', 'x')
    offered = {o.value: o for o in rules.link_options(report)}
    assert offered['daily_reports'].enabled



def test_a_spread_that_finds_nothing_stays_one_column_in_its_place():
    """Otherwise every heading after it would sit over the wrong values."""
    report = replace(page.starting('inspections', 'x'), columns=(
        'risers.joint_number', 'inspections.every_part',
        'inspections.box_worst_grade'))

    class Bare(FakeMerit):
        def get_inspection_detail(self, mark):
            return {'inspection': {'id': 'i-1', 'components': {}}}

    rows, out, _ = run(report, merit=Bare())
    assert titles(report, FIELDS, rows) == [
        'Joint Number', 'Every part, every field', 'Box End Worst Grade']
    assert list(out[0]) == titles(report, FIELDS, rows)
