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
from domain.reporting import Attach, Report, cells, titles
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


def run(report):
    merit = FakeMerit()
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


def test_everything_recorded_becomes_a_column_per_reading():
    report = each_part(('parts.everything',))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    assert 'Everything recorded' not in heads, 'it is spread, not one column'
    spread = [h for h in heads if h not in
              ('Joint Number', 'End', 'Part', 'Grade', 'Notes')]
    assert len(spread) > 20, spread
    choke = out[2]
    assert sum(1 for h in spread if choke.get(h) not in (None, '')) >= 20


def test_one_row_an_inspection_can_carry_every_part_s_every_reading():
    report = replace(page.starting('inspections', 'x'),
                     columns=('risers.joint_number', 'inspections.every_part'))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    assert len(out) == 1
    assert any(h.startswith(f'Box end{STEP}Choke Line{STEP}') for h in heads)
    assert out[0][f'Box end{STEP}Choke Line{STEP}Condition'] == 4


def test_every_named_part_field_says_what_it_is_and_has_a_heading():
    parts = [f for f in FIELDS.values() if f.source == 'parts']
    assert len(parts) > 30
    assert all(f.about for f in parts)
    assert all(f.group for f in parts)


def test_a_condition_can_be_on_any_part_of_an_inspection():
    report = page.starting('risers', 'x')
    report = page.linked(report, 'inspections')
    on = rules.condition_fields(report, rules.on_link('inspections'))
    assert any(c.path.startswith('parts.') for c in on)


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


def test_with_every_named_field_and_everything_else_no_value_is_in_twice():
    named = tuple(key for key, one in FIELDS.items()
                  if one.source == 'parts' and not one.spread)
    report = replace(each_part(), columns=named + ('parts.everything',))
    rows, out, _ = run(report)
    heads = titles(report, FIELDS, rows)
    assert len(heads) == len(set(heads))
    spread = heads[heads.index('Actual Length') + 1:]
    assert spread, 'there is more recorded than the named fields'
    assert not any(h in ('Notes', 'Repair performed', 'Wall thickness')
                   for h in spread), spread
