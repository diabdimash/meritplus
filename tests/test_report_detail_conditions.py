"""
Conditions a linked record's detail answers -- and the remaining-life
report they make possible without anything specific to it.

The report, as it is asked:

    One row per riser, with the latest assessment where the status is
    Confirmed and any line has a remaining life, split by line.

The latest assessment is often an annual one, which carries no remaining
life; Merit does not reliably say which assessments were for a major, so
the type is not what is asked. "A line has a remaining life" is a condition
like any other -- it just needs the assessment read whole, since the lines
are only on the detail. So a joint's candidates are read newest first and
the first that passes is its latest: usually the major behind an annual or
two.
"""
import io
from dataclasses import replace
from datetime import datetime

from openpyxl import load_workbook

from domain.report_fields import FIELDS, LINE_ORDER
from domain.reporting import Attach, Expand, Narrow, Report, cells
from features.reports import gather, page, rules, saved, sheet, wording

REPORT = Report(
    name='Latest remaining life by line', spine='risers',
    links=(Attach('assessments', on='riser_id', by='assessed_date',
                  where=(Narrow('status_name', among=('CONFIRMED',)),
                         Narrow('anomalies.remaining_life', present=True))),),
    expand=Expand(over='anomalies', order=LINE_ORDER, order_on='part'),
    columns=('risers.site_name', 'risers.joint_number', 'lines.part',
             'lines.remaining_life', 'assessments.assessed_date'))

MAJOR, ANNUAL, NEWER_ANNUAL = 1740000000, 1760000000, 1770000000


class FakeMerit:
    """J1: a major, then two annuals, then a newer draft.
    J2: only annuals, never a remaining life."""

    def __init__(self):
        self.asked = []
        self.held = {}
        self._add('J1', 'a-major', MAJOR,
                  {'mainTube': 6.4, 'chokeLine': 5.1, 'killLine': 7.8,
                   'mudBoost': 4.2})
        self._add('J1', 'a-annual', ANNUAL, {})
        self._add('J1', 'a-annual-2', NEWER_ANNUAL, {})
        self._add('J1', 'a-draft', NEWER_ANNUAL + 10, {'mainTube': 99},
                  status=1)
        for n in range(8):
            self._add('J2', f'b-{n}', ANNUAL + n, {})

    def _add(self, joint, mark, when, lives, status=3):
        named = {1: 'DRAFT', 3: 'CONFIRMED'}[status]
        self.held[mark] = {
            'row': {'id': mark, 'assessedDate': when, 'assessor': 'K',
                    'status': {'id': status, 'name': named},
                    'riser': {'id': f'r-{joint}', 'jointNumber': joint}},
            'detail': {'id': mark, 'riserId': f'r-{joint}',
                       'assessedDate': when, 'status': status,
                       **{f'{k}RemainingLife': v for k, v in lives.items()}}}

    def risers_on_site(self, site_id, *, every_state=False):
        return [{'id': f'r-{j}', 'jointNumber': j, 'site': {'name': 'R'}}
                for j in ('J1', 'J2', 'J3')]

    def search_assessments(self, site_ids, count=2000, **_):
        return [one['row'] for one in self.held.values()]

    def get_assessment(self, mark):
        self.asked.append(mark)
        return {'data': self.held[mark]['detail'], 'success': True}


def run(report=REPORT):
    merit = FakeMerit()
    rows = gather.run(merit, report, ['s'], FIELDS)
    return rows, cells(report, rows, FIELDS), merit


def joint(out, name):
    return [row for row in out if row['Joint Number'] == name]


# -- the answer -----------------------------------------------------------

def test_the_lines_come_from_the_latest_assessment_with_a_remaining_life():
    _, out, _ = run()
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives == {'Main Tube': 6.4, 'Choke Line': 5.1, 'Kill Line': 7.8,
                     'Mud Boost': 4.2, 'Hydraulic Line 1': None,
                     'Hydraulic Line 2': None}, \
        'the annuals on top are passed over; the major is the latest with one'
    assert {row['Assessed Date'] for row in joint(out, 'J1')} == \
        {datetime.fromtimestamp(MAJOR)}


def test_reading_goes_newest_first_and_stops_at_the_first_that_passes():
    _, _, merit = run()
    assert [m for m in merit.asked if m.startswith('a-')] == \
        ['a-annual-2', 'a-annual', 'a-major']


def test_a_condition_the_search_row_answers_is_applied_before_reading():
    """The draft is newest, and never read: it is not Confirmed."""
    _, _, merit = run()
    assert 'a-draft' not in merit.asked


def test_a_joint_that_never_had_one_reads_a_few_and_shows_its_lines_blank():
    _, out, merit = run()
    assert len([m for m in merit.asked if m.startswith('b-')]) == \
        gather.MOST_PER_JOINT
    theirs = joint(out, 'J2')
    assert [row['Line'] for row in theirs] == list(LINE_ORDER)
    assert {row['Remaining Life (yrs)'] for row in theirs} == {None}


def test_a_joint_with_no_assessment_shows_its_lines_too():
    _, out, _ = run()
    assert [row['Line'] for row in joint(out, 'J3')] == list(LINE_ORDER)


def test_without_the_condition_the_latest_is_the_blank_annual():
    """What it replaces: the newest confirmed assessment has nothing."""
    plain = REPORT.with_link(replace(REPORT.link('assessments'), where=(
        Narrow('status_name', among=('CONFIRMED',)),)))
    _, out, _ = run(plain)
    assert {row['Remaining Life (yrs)'] for row in joint(out, 'J1')} == {None}


def test_any_condition_on_the_detail_works_the_same_way():
    """The latest assessment where a line is at or under five years."""
    short = REPORT.with_link(replace(REPORT.link('assessments'), where=(
        Narrow('anomalies.remaining_life', at_most=5),)))
    _, out, merit = run(short)
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives['Mud Boost'] == 4.2


def test_every_and_how_many_look_at_all_of_them():
    many = REPORT.with_link(replace(REPORT.link('assessments'),
                                    reduce='count'))
    many = replace(many, expand=None,
                   columns=('risers.joint_number', 'assessments.count'))
    _, out, _ = run(many)
    counts = {row['Joint Number']: row['Assessments'] for row in out}
    assert counts == {'J1': 1, 'J2': 0, 'J3': 0}


def test_the_workbook_merges_each_joint_over_its_lines():
    rows, out, _ = run()
    merge = page.merged_titles(REPORT)
    numbers = page.blocks_of(rows)
    assert numbers[:6] == [0] * 6 and numbers[6] == 1
    blob = sheet.write(REPORT.name, list(out[0]),
                       [{**c, sheet.BLOCK: numbers[at]}
                        for at, c in enumerate(out)], repeated=merge)
    book = load_workbook(io.BytesIO(blob))
    ranges = {str(r) for r in book[book.sheetnames[1]].merged_cells.ranges}
    assert 'B4:B9' in ranges, 'Joint Number over its six lines'
    assert 'A4:A9' in ranges and 'A4:A21' not in ranges, \
        'the Rig merges per joint, not across the rig'


# -- how it is asked for --------------------------------------------------

def test_it_reads_as_it_is_asked():
    assert wording.sentence(REPORT) == (
        'One row per riser, with the latest assessment where the status is '
        'Confirmed and any line has a remaining life, split by line.')


def test_a_line_s_fields_are_offered_as_conditions_on_the_assessment():
    report = page.linked(page.starting('risers', 'x'), 'assessments')
    offered = {c.path: c.option for c in rules.condition_fields(
        report, rules.on_link('assessments'))}
    assert offered['anomalies.remaining_life'].enabled
    assert offered['anomalies.remaining_life'].label == \
        "A line's remaining life"
    assert offered['anomalies.severity'].enabled
    assert offered['present_riser_status_name'].enabled, \
        'a detail field can decide a linked record now'


def test_on_the_rows_themselves_a_detail_field_still_cannot_choose():
    report = page.starting('assessments', 'x')
    offered = {c.path: c.option for c in rules.condition_fields(
        report, rules.ON_ROWS)}
    assert not offered['present_riser_status_name'].enabled


def test_the_reads_are_said_before_the_run():
    said = gather.estimate(REPORT, FIELDS, rigs=1)
    assert f'up to {gather.MOST_PER_JOINT} a joint newest first' in said


def test_there_is_no_special_reduction_any_more():
    report = page.linked(page.starting('risers', 'x'), 'assessments')
    assert {o.value for o in rules.reduce_options(report, 'assessments')} \
        == {'latest', 'first', 'all', 'exists', 'count'}


def test_the_built_in_remaining_life_report_asks_it_per_line():
    built = next(r for r in saved.BUILT_IN
                 if r.name == 'Latest remaining life per line')
    link = built.link('assessments')
    assert link.reduce == 'latest'
    assert Narrow('line.remaining_life', present=True) in link.where
    assert not rules.run_blockers(built, 1)
    assert wording.sentence(built) == (
        'One row per riser, split by line, each line with the latest '
        'assessment where the status is Confirmed and that line has a '
        'remaining life.')


def test_reports_saved_with_each_line_s_latest_are_asked_the_new_way(
        tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    (tmp_path / 'reports.json').write_text("""{"reports": [
      {"name": "Reading", "spine": "risers", "columns": ["lines.part"],
       "links": [{"source": "assessments", "on": "riser_id",
                  "reduce": "latest_each", "by": "assessed_date",
                  "reading": "remaining_life", "where": []}],
       "expand": {"over": "anomalies", "order": [], "order_on": "part",
                  "where": []}},
      {"name": "Line rule", "spine": "risers", "columns": ["lines.part"],
       "links": [{"source": "assessments", "on": "riser_id",
                  "reduce": "latest_each", "by": "assessed_date",
                  "where": [{"field": "line.severity",
                             "among": ["Fail"]}]}],
       "expand": {"over": "anomalies", "order": [], "order_on": "part",
                  "where": []}}]}""", encoding='utf-8')
    mine = {r.name: r for r in saved.mine()}
    reading = mine['Reading'].link('assessments')
    assert reading.reduce == 'latest'
    assert reading.where == (Narrow('line.remaining_life', present=True),)
    rule = mine['Line rule'].link('assessments')
    assert rule.where == (Narrow('line.severity', among=('Fail',)),)
    assert not rules.run_blockers(mine['Reading'], 1)


# -- "this line": the record chosen per line ------------------------------

KILL_FIX = 1750000000

PER_LINE = replace(REPORT, links=(replace(REPORT.link('assessments'), where=(
    Narrow('status_name', among=('CONFIRMED',)),
    Narrow('line.remaining_life', present=True))),))


class Remeasured(FakeMerit):
    """J1 again, with the kill line re-measured on its own after the major."""

    def __init__(self):
        super().__init__()
        self._add('J1', 'a-kill', KILL_FIX, {'killLine': 3.0})


def run_remeasured(report):
    merit = Remeasured()
    rows = gather.run(merit, report, ['s'], FIELDS)
    return rows, cells(report, rows, FIELDS), merit


def test_a_line_re_measured_on_its_own_is_read_from_the_re_measurement():
    _, out, _ = run_remeasured(PER_LINE)
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives == {'Main Tube': 6.4, 'Choke Line': 5.1, 'Kill Line': 3.0,
                     'Mud Boost': 4.2, 'Hydraulic Line 1': None,
                     'Hydraulic Line 2': None}
    dates = {row['Line']: row['Assessed Date'] for row in joint(out, 'J1')}
    assert dates['Kill Line'] == datetime.fromtimestamp(KILL_FIX)
    assert dates['Main Tube'] == datetime.fromtimestamp(MAJOR)
    assert dates['Hydraulic Line 1'] is None


def test_a_line_on_the_whole_assessment_would_have_left_the_rest_blank():
    """The difference "this line" makes, side by side with "a line"."""
    _, out, _ = run_remeasured(REPORT)
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives['Kill Line'] == 3.0 and lives['Main Tube'] is None


def test_per_line_reading_goes_on_until_the_four_lines_are_found():
    _, _, merit = run_remeasured(PER_LINE)
    assert [m for m in merit.asked if m.startswith('a-')] == \
        ['a-annual-2', 'a-annual', 'a-kill', 'a-major']


def test_per_line_the_joint_merges_and_each_line_keeps_its_date():
    rows, out, _ = run_remeasured(PER_LINE)
    merge = page.merged_titles(PER_LINE)
    assert 'Assessed Date' not in merge and 'Joint Number' in merge
    numbers = page.blocks_of(rows, ['assessments'])
    assert numbers[:6] == [0] * 6 and numbers[6] == 1


def test_this_line_needs_the_rows_split_into_lines():
    report = page.linked(page.starting('risers', 'x'), 'assessments')
    offered = {c.path: c.option for c in rules.condition_fields(
        report, rules.on_link('assessments'))}
    assert not offered['line.remaining_life'].enabled
    assert 'split the rows into lines first' in \
        offered['line.remaining_life'].why
    split = page.split(report, 'anomalies')
    offered = {c.path: c.option for c in rules.condition_fields(
        split, rules.on_link('assessments'))}
    assert offered['line.remaining_life'].enabled
    assert offered['line.remaining_life'].label == "This line's remaining life"


def test_this_line_picks_one_record_so_every_is_flagged():
    every = PER_LINE.with_link(replace(PER_LINE.link('assessments'),
                                       reduce='all'))
    assert any('latest or the first' in b
               for b in rules.run_blockers(every, 1))


def test_removing_the_split_drops_this_line_and_keeps_the_link():
    report = replace(PER_LINE, expand=None)
    tidy = rules.tidied(report)
    assert tidy.link('assessments').where == (
        Narrow('status_name', among=('CONFIRMED',)),)
