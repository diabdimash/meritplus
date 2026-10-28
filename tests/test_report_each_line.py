"""
The latest remaining life per joint per line.

The report somebody asks for, stated so it cannot come out blank:

    For each joint and each line, the remaining life from the most recent
    confirmed assessment that recorded a remaining life for that line, and
    the date of that assessment.

The latest assessment is often an annual one, and an annual assessment
carries no remaining life; Merit does not reliably say which assessments
were for a major, so filtering on the type is not the answer. The report
looks for the reading itself, line by line, newest first. Remaining life is
only on the assessment detail, so it reads each joint's assessments newest
first and stops as soon as the four lines every joint carries are found.
"""
import io

from openpyxl import load_workbook

from domain.report_fields import FIELDS
from domain.reporting import EACH_LINE, Attach, Expand, Narrow, Report, cells
from features.reports import gather, page, rules, saved, sheet, wording

LINES = ('Main Tube', 'Choke Line', 'Kill Line', 'Mud Boost')

REPORT = Report(
    name='Latest remaining life by line', spine='risers',
    links=(Attach('assessments', on='riser_id', by='assessed_date',
                  reduce=EACH_LINE,
                  where=(Narrow('status_name', among=('CONFIRMED',)),
                         Narrow('line.remaining_life', present=True))),),
    expand=Expand(over='anomalies',
                  where=(Narrow('remaining_life', present=True),),
                  order=LINES, order_on='part'),
    columns=('risers.joint_number', 'lines.part', 'lines.remaining_life',
             'assessments.assessed_date'))

MAJOR, KILL_FIX, ANNUAL, NEWER_ANNUAL = (1740000000, 1750000000,
                                          1760000000, 1770000000)


class FakeMerit:
    """Two joints. J1: major, a kill-line update, then two annuals.
    J2: only annuals, never a remaining life."""

    def __init__(self):
        self.asked = []
        self.held = {}
        self._add('J1', 'a-major', MAJOR,
                  {'mainTube': 6.4, 'chokeLine': 5.1, 'killLine': 7.8,
                   'mudBoost': 4.2})
        self._add('J1', 'a-kill', KILL_FIX, {'killLine': 3.0})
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
        return [{'id': 'r-J1', 'jointNumber': 'J1', 'site': {'name': 'R'}},
                {'id': 'r-J2', 'jointNumber': 'J2', 'site': {'name': 'R'}}]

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


def test_each_line_comes_from_the_newest_assessment_that_has_it():
    _, out, _ = run()
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives == {'Main Tube': 6.4, 'Choke Line': 5.1, 'Kill Line': 3.0,
                     'Mud Boost': 4.2}, \
        'the annuals are blank and passed over; the kill line update wins'


def test_each_line_says_which_assessment_it_came_from():
    from datetime import datetime
    _, out, _ = run()
    dates = {row['Line']: row['Assessed Date'] for row in joint(out, 'J1')}
    assert dates['Kill Line'] == datetime.fromtimestamp(KILL_FIX)
    assert dates['Main Tube'] == datetime.fromtimestamp(MAJOR)


def test_the_lines_come_main_tube_first():
    _, out, _ = run()
    assert [row['Line'] for row in joint(out, 'J1')] == list(LINES)


def test_a_draft_is_not_read_at_all():
    _, _, merit = run()
    assert 'a-draft' not in merit.asked


def test_reading_stops_once_the_four_lines_are_found():
    _, _, merit = run()
    theirs = [mark for mark in merit.asked if mark.startswith('a-')]
    assert theirs == ['a-annual-2', 'a-annual', 'a-kill', 'a-major'], \
        'newest first, and nothing older than the major'


def test_a_joint_that_never_had_a_reading_reads_a_few_and_stays_one_row():
    _, out, merit = run()
    assert len([m for m in merit.asked if m.startswith('b-')]) == \
        gather.MOST_PER_JOINT
    theirs = joint(out, 'J2')
    assert len(theirs) == 1 and theirs[0]['Remaining Life (yrs)'] is None


def test_the_plain_latest_would_have_been_blank():
    """What this replaces: the newest assessment, an annual, has nothing."""
    from dataclasses import replace
    plain = replace(REPORT, links=(replace(REPORT.links[0],
                                           reduce='latest'),))
    _, out, _ = run(plain)
    assert [row['Remaining Life (yrs)'] for row in joint(out, 'J1')] == \
        [None]


def test_the_workbook_merges_the_joint_but_not_the_dates():
    from dataclasses import replace
    report = replace(REPORT, columns=('risers.site_name',) + REPORT.columns)
    rows, out, _ = run(report)
    merge = page.merged_titles(report)
    assert 'Assessed Date' not in merge and 'Joint Number' in merge
    numbers = page.blocks_of(rows, ['assessments'])
    assert numbers[:4] == [0, 0, 0, 0] and numbers[4] == 1
    heads = list(out[0])
    blob = sheet.write(report.name, heads,
                       [{**c, sheet.BLOCK: numbers[at]}
                        for at, c in enumerate(out)], repeated=merge)
    book = load_workbook(io.BytesIO(blob))
    ranges = {str(r) for r in book[book.sheetnames[1]].merged_cells.ranges}
    assert 'B4:B7' in ranges, 'Joint Number over its four lines'
    assert not any(r.startswith('A4:A8') or r == 'A4:A8' for r in ranges), \
        'the Rig column is not merged across two joints'
    assert not any(r.startswith('E') for r in ranges), \
        'each line keeps the date of its own reading'


# -- how it is asked for --------------------------------------------------

def test_it_is_offered_as_soon_as_an_assessment_is_linked():
    """Choosing it splits the rows into lines; nothing to do first."""
    linked = page.linked(page.starting('risers', 'x'), 'assessments')
    each = {o.value: o for o in rules.reduce_options(linked, 'assessments')}
    assert each[EACH_LINE].enabled
    made = page.reduced(linked, 'assessments', EACH_LINE)
    assert made.expand.over == 'anomalies' and made.expand.where == ()
    assert 'lines.remaining_life' in made.columns
    assert not rules.run_blockers(made, 1)


def test_it_is_not_offered_on_rows_split_into_welds():
    welds = page.split(page.linked(page.starting('risers', 'x'),
                                   'assessments'), 'welds')
    each = {o.value: o for o in rules.reduce_options(welds, 'assessments')}
    assert not each[EACH_LINE].enabled and 'welds' in each[EACH_LINE].why


def test_it_starts_as_the_latest_remaining_life():
    report = page.reduced(page.split(page.linked(
        page.starting('risers', 'x'), 'assessments'), 'anomalies'),
        'assessments', EACH_LINE)
    link = report.link('assessments')
    assert link.line_rules == (Narrow('remaining_life', present=True),)
    assert link.record_rules == ()
    assert not rules.run_blockers(report, 1)


def test_the_line_condition_is_a_condition_beside_the_others():
    """Offered in the assessment's own "where", as the line's fields."""
    report = page.reduced(page.linked(page.starting('risers', 'x'),
                                      'assessments'), 'assessments',
                          EACH_LINE)
    paths = {c.path: c.option for c in rules.condition_fields(
        report, rules.on_link('assessments'))}
    assert paths['line.remaining_life'].enabled
    assert paths['line.severity'].enabled
    assert 'line.part' not in paths
    assert paths['status_name'].enabled


def test_leaving_each_line_s_latest_drops_its_line_condition():
    report = page.reduced(page.linked(page.starting('risers', 'x'),
                                      'assessments'), 'assessments',
                          EACH_LINE)
    plain = page.reduced(report, 'assessments', 'latest')
    assert plain.link('assessments').where == ()


def test_another_line_condition_asks_another_question():
    """Each line's latest assessment that found the line failed."""
    from dataclasses import replace
    failed = REPORT.with_link(replace(REPORT.link('assessments'), where=(
        Narrow('line.remaining_life', at_most=4),)))
    _, out, _ = run(failed)
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives['Kill Line'] == 3.0
    assert lives['Main Tube'] is None, 'never at or under four'


def test_a_line_condition_chooses_lines_not_which_assessment_counts():
    """
    The configuration that came out blank: keeping lines by name, with no
    condition on remaining life. The newest annual has every line by name,
    and was taken for every line. Which lines appear and which record a
    line is read from are now two different things.
    """
    from dataclasses import replace
    by_name = replace(REPORT, expand=replace(REPORT.expand, where=(
        Narrow('part', among=('Choke Line', 'Kill Line', 'Main Tube',
                              'Mud Boost')),)))
    _, out, merit = run(by_name)
    lives = {row['Line']: row['Remaining Life (yrs)']
             for row in joint(out, 'J1')}
    assert lives == {'Main Tube': 6.4, 'Choke Line': 5.1, 'Kill Line': 3.0,
                     'Mud Boost': 4.2}
    assert [m for m in merit.asked if m.startswith('a-')] == \
        ['a-annual-2', 'a-annual', 'a-kill', 'a-major']


def test_a_line_never_recorded_still_shows_as_a_gap():
    """Kept by the line condition, never given a life: a blank row."""
    from dataclasses import replace
    by_name = replace(REPORT, expand=replace(REPORT.expand, where=(
        Narrow('part', among=('Main Tube',)),)))
    _, out, merit = run(by_name)
    assert [(r['Line'], r['Remaining Life (yrs)'])
            for r in joint(out, 'J2')] == [('Main Tube', None)]
    assert [(r['Line'], r['Remaining Life (yrs)'])
            for r in joint(out, 'J1')] == [('Main Tube', 6.4)]
    assert [m for m in merit.asked if m.startswith('a-')] == \
        ['a-annual-2', 'a-annual', 'a-kill', 'a-major'], \
        'stops at the major, which has the main tube'


def test_the_reading_is_a_line_s_own_and_must_be_chosen():
    from dataclasses import replace
    report = page.reduced(page.split(page.linked(
        page.starting('risers', 'x'), 'assessments'), 'anomalies'),
        'assessments', EACH_LINE)
    bare = report.with_link(replace(report.link('assessments'), where=()))
    assert any("the line's remaining life is not blank" in b
               for b in rules.run_blockers(bare, 1))
    assert 'remaining_life' in {f.path for f in rules.line_fields()}
    assert 'part' not in {f.path for f in rules.line_fields()}


def test_every_row_of_a_run_is_drawn():
    made = {'heads': ['Joint Number'], 'merge': [], 'rows': 5000}
    rows = [{'block': n, 'cells': {'Joint Number': f'J{n}'}}
            for n in range(5000)]
    html = page.rows_html(made, rows)
    assert html.count('<tr>') == 5000 and 'J4999' in html


def test_removing_the_split_keeps_the_assessment_as_the_plain_latest():
    report = page.split(page.reduced(page.split(page.linked(
        page.starting('risers', 'x'), 'assessments'), 'anomalies'),
        'assessments', EACH_LINE), '')
    tidy = rules.tidied(report)
    assert tidy.link('assessments').reduce == 'latest'


def test_it_reads_as_the_question_was_asked():
    assert wording.sentence(REPORT) == (
        "One row per riser, with each line's latest assessment where the "
        "status is Confirmed and the line has a remaining life, split by "
        "line with a remaining life.")


def test_the_reads_are_said_before_the_run():
    said = gather.estimate(REPORT, FIELDS, rigs=1)
    assert f'up to {gather.MOST_PER_JOINT} assessments a joint' in said


def test_the_built_in_remaining_life_report_asks_it_this_way():
    built = next(r for r in saved.BUILT_IN
                 if r.name == 'Remaining life by line')
    assert built.link('assessments').reduce == EACH_LINE
    assert not rules.run_blockers(built, 1)


# -- every line, every joint ----------------------------------------------

def every_line():
    """As the builder makes it now: split into lines with no filter."""
    from dataclasses import replace
    return replace(REPORT, expand=replace(REPORT.expand, where=(),
                                          order=('Main Tube', 'Choke Line',
                                                 'Kill Line', 'Mud Boost',
                                                 'Hydraulic Line 1',
                                                 'Hydraulic Line 2')))


def test_the_hydraulic_lines_are_rows_blank_where_never_recorded():
    _, out, _ = run(every_line())
    lives = [(row['Line'], row['Remaining Life (yrs)'])
             for row in joint(out, 'J1')]
    assert lives == [('Main Tube', 6.4), ('Choke Line', 5.1),
                     ('Kill Line', 3.0), ('Mud Boost', 4.2),
                     ('Hydraulic Line 1', None), ('Hydraulic Line 2', None)]


def test_a_joint_never_given_a_remaining_life_shows_every_line_blank():
    _, out, _ = run(every_line())
    theirs = joint(out, 'J2')
    assert [row['Line'] for row in theirs] == list(every_line().expand.order)
    assert {row['Remaining Life (yrs)'] for row in theirs} == {None}


def test_a_joint_with_no_assessment_at_all_still_shows_its_lines():
    from features.reports import gather
    merit = FakeMerit()
    merit.risers_on_site = lambda site_id, every_state=False: [
        {'id': 'r-J9', 'jointNumber': 'J9', 'site': {'name': 'R'}}]
    rows = gather.run(merit, every_line(), ['s'], FIELDS)
    out = cells(every_line(), rows, FIELDS)
    assert [row['Line'] for row in out] == list(every_line().expand.order)
    assert {row['Assessed Date'] for row in out} == {None}


def test_a_report_saved_with_the_old_default_filter_loses_it(tmp_path,
                                                            monkeypatch):
    """Splitting used to add "remaining life is not blank" by itself."""
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    (tmp_path / 'reports.json').write_text("""{"reports": [{
        "name": "Mine", "spine": "risers",
        "columns": ["risers.joint_number", "lines.part"],
        "links": [{"source": "assessments", "on": "riser_id",
                   "reduce": "latest_each", "by": "assessed_date",
                   "reading": "remaining_life", "where": []}],
        "expand": {"over": "anomalies", "order": ["Main Tube"],
                   "order_on": "part",
                   "where": [{"field": "remaining_life",
                              "present": true}]}}]}""", encoding='utf-8')
    mine = next(r for r in saved.mine() if r.name == 'Mine')
    assert mine.expand.where == ()


def test_a_report_saved_with_a_reading_gets_it_as_a_line_condition(
        tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    (tmp_path / 'reports.json').write_text("""{"reports": [{
        "name": "Mine", "spine": "risers", "columns": ["lines.part"],
        "links": [{"source": "assessments", "on": "riser_id",
                   "reduce": "latest_each", "by": "assessed_date",
                   "reading": "remaining_life", "where": []}],
        "expand": {"over": "anomalies", "order": [], "order_on": "part",
                   "where": []}}]}""", encoding='utf-8')
    mine = next(r for r in saved.mine() if r.name == 'Mine')
    assert mine.link('assessments').line_rules == \
        (Narrow('remaining_life', present=True),)
    saved.keep(mine)
    again = next(r for r in saved.mine() if r.name == 'Mine')
    assert again.link('assessments').where == mine.link('assessments').where
