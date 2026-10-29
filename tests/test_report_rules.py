"""
What each step of the builder allows, given the steps before it.

The page never hides an option for not fitting: it greys it and says why.
These pin the reasons down -- which choices rule out which, which values
come from Merit's own lists rather than a box to type into, what stops a
report running, and what tidying a stranded report takes out.
"""
from datetime import datetime, timedelta

import pytest

from domain import catalog
from domain.report_fields import FIELDS, migrate
from domain.reporting import (Attach, Expand, Narrow, Report, pretty, reach)
from features.reports import rules, saved, wording


def riser_report(**changes):
    base = dict(name='x', spine='risers',
                columns=('risers.joint_number',))
    base.update(changes)
    return Report(**base)


ASSESSED = Attach('assessments', on='riser_id', by='assessed_date')


def enabled(options):
    return {o.value for o in options if o.enabled}


# -- what hangs off a row -------------------------------------------------

def test_a_riser_can_carry_each_kind_of_record_about_it():
    assert enabled(rules.link_options(riser_report())) == \
        {'assessments', 'inspections', 'certificates', 'operations'}


@pytest.mark.parametrize('spine', ['assessments', 'inspections'])
def test_a_record_already_about_one_riser_carries_nothing(spine):
    options = rules.link_options(riser_report(spine=spine))
    assert options and not enabled(options)
    assert all('already about one riser' in o.why for o in options)


def test_a_well_can_carry_its_daily_readings():
    options = rules.link_options(riser_report(spine='operations'))
    daily = next(o for o in options if o.value == 'daily_reports')
    assert daily.enabled


# -- how a row splits -----------------------------------------------------

def test_lines_need_an_assessment_attached_first():
    options = rules.split_options(riser_report())
    assert not enabled(options)
    assert 'Link one first' in options[0].why


def test_an_inspection_alone_gives_no_lines_to_split():
    """Linked inspections leave the assessment still to be linked."""
    report = riser_report(links=(Attach('inspections', on='riser.id'),))
    options = rules.split_options(report)
    assert enabled(options) == {'parts'}, 'an inspection splits into parts'
    assert 'Link one first' in options[0].why


def test_an_inspection_report_is_told_lines_are_not_on_an_inspection():
    options = rules.split_options(riser_report(spine='inspections'))
    assert enabled(options) == {'parts'}
    assert 'not an inspection' in options[0].why


def test_a_riser_links_each_kind_of_record_once():
    report = riser_report(links=(ASSESSED,))
    options = {o.value: o for o in rules.link_options(report)}
    assert options['inspections'].enabled
    assert not options['assessments'].enabled
    assert 'Already linked' in options['assessments'].why


def test_rows_repeat_for_one_thing_at_most():
    """Every inspection and every line at once would pair each with each."""
    report = riser_report(links=(
        ASSESSED, Attach('inspections', on='riser.id', reduce='all')))
    assert enabled(rules.split_options(report)) == {'parts'}, \
        'every inspection, each split into its parts, is one thing repeating'
    assert 'repeat for every inspection' in rules.split_options(report)[0].why
    split = riser_report(links=(ASSESSED, Attach('inspections',
                                                 on='riser.id')),
                         expand=Expand(over='anomalies'))
    every = {o.value: o for o in rules.reduce_options(split, 'inspections')}
    assert not every['all'].enabled and 'split into lines' in every['all'].why
    mine = {o.value: o for o in rules.reduce_options(split, 'assessments')}
    assert mine['all'].enabled, 'every assessment, each split by line, is fine'


def test_counting_columns_belong_to_their_link():
    state = rules.field_state(riser_report(), 'inspections.count')
    assert not state.enabled and 'none are linked' in state.why
    report = riser_report(links=(Attach('inspections', on='riser.id',
                                        reduce='latest'),))
    assert rules.field_state(report, 'inspections.count').enabled


@pytest.mark.parametrize('how', ['exists', 'count'])
def test_counting_assessments_keeps_none_to_split(how):
    report = riser_report(links=(Attach('assessments', on='riser_id',
                                        reduce=how),))
    options = rules.split_options(report)
    assert not enabled(options)
    assert 'keeps no assessment' in options[0].why


@pytest.mark.parametrize('how', ['latest', 'first', 'all'])
def test_keeping_an_assessment_allows_every_split(how):
    report = riser_report(links=(Attach('assessments', on='riser_id',
                                        reduce=how),))
    assert enabled(rules.split_options(report)) == \
        {'anomalies', 'recorded_anomalies', 'welds'}


def test_an_assessment_report_can_always_split():
    assert rules.can_split(riser_report(spine='assessments'))


def test_a_split_stranded_by_a_later_change_is_named_not_dropped():
    report = riser_report(links=(Attach('assessments', on='riser_id',
                                        reduce='exists'),),
                          expand=Expand(over='anomalies'))
    assert 'keeps no assessment' in rules.split_problem(report)
    assert any(b.startswith('The split') for b in
               rules.run_blockers(report, 1))


def test_a_stranded_split_strands_its_columns_and_conditions_too():
    report = riser_report(
        links=(Attach('assessments', on='riser_id', reduce='exists'),),
        expand=Expand(over='anomalies',
                      where=(Narrow('remaining_life', present=True),)),
        columns=('risers.joint_number', 'lines.part'))
    assert 'keeps no assessment' in rules.column_problems(report)['lines.part']
    assert (rules.ON_PARTS, 0) in rules.condition_problems(report)
    tidy = rules.tidied(report)
    assert tidy.expand is None and tidy.columns == ('risers.joint_number',)


# -- columns --------------------------------------------------------------

def test_an_assessment_column_needs_an_assessment_attached():
    state = rules.field_state(riser_report(), 'assessments.assessor')
    assert not state.enabled and 'Link an assessment' in state.why
    state = rules.field_state(riser_report(links=(ASSESSED,)),
                              'assessments.assessor')
    assert state.enabled


def test_a_slower_column_says_so():
    state = rules.field_state(riser_report(links=(ASSESSED,)),
                              'assessments.present_riser_status_name')
    assert state.enabled and 'Slower' in state.hint


def test_a_riser_column_reaches_through_an_assessment_to_its_riser():
    """An assessment carries its riser, so the joint number needs no link."""
    report = riser_report(spine='assessments')
    assert reach(report, 'risers') == 'spine.riser'
    assert rules.field_state(report, 'risers.joint_number').enabled


def test_columns_a_change_strands_are_flagged_with_the_reason():
    report = riser_report(links=(Attach('inspections', on='riser.id'),),
                          columns=('risers.joint_number',
                                   'assessments.assessor',
                                   'inspections.date'))
    problems = rules.column_problems(report)
    assert set(problems) == {'assessments.assessor'}
    blockers = rules.run_blockers(report, 1)
    assert any('Assessor' in b for b in blockers)


def test_the_chooser_shows_unreachable_groups_greyed_with_one_reason():
    groups = {g.source: g for g in rules.column_groups(riser_report())}
    assert groups['risers'].enabled
    assert not groups['assessments'].enabled
    assert 'Link an assessment' in groups['assessments'].why
    assert not groups['lines'].enabled


def test_wells_are_offered_their_own_columns_and_not_a_risers():
    groups = {g.source for g in rules.column_groups(
        riser_report(spine='operations'))}
    assert groups == {'operations', 'daily_reports'}


# -- conditions -----------------------------------------------------------

def test_a_detail_only_field_can_decide_a_linked_record_but_not_the_rows():
    """
    A linked record's candidates are read whole until one passes; the rows
    themselves are not, since that would be the whole rig read a record at
    a time.
    """
    report = riser_report(links=(ASSESSED,))
    fields = {c.field.key: c.option for c in
              rules.condition_fields(report, rules.on_link('assessments'))}
    assert fields['assessments.status_name'].enabled
    assert fields['assessments.present_riser_status_name'].enabled
    rows = {c.field.key: c.option for c in rules.condition_fields(
        riser_report(spine='assessments'), rules.ON_ROWS)}
    assert not rows['assessments.present_riser_status_name'].enabled
    assert 'read after the rows are chosen' in \
        rows['assessments.present_riser_status_name'].why


def test_a_line_condition_may_use_anything_on_the_line():
    report = riser_report(links=(ASSESSED,), expand=Expand(over='anomalies'))
    fields = rules.condition_fields(report, rules.ON_PARTS)
    assert all(c.option.enabled for c in fields)
    assert {c.path for c in fields} >= {'part', 'remaining_life'}


def test_an_assessment_report_can_be_narrowed_on_its_risers_fields():
    report = riser_report(spine='assessments')
    paths = {c.path for c in rules.condition_fields(report, rules.ON_ROWS)}
    assert 'inspection_type' in paths and 'riser.state' in paths


def test_a_condition_left_behind_by_a_change_is_flagged():
    report = riser_report(links=(Attach(
        'inspections', on='riser.id',
        where=(Narrow('status_name', among=('CONFIRMED',)),)),))
    assert (rules.on_link('inspections'), 0) in \
        rules.condition_problems(report)


# -- values come from Merit, not a text box -------------------------------

def test_inspection_type_is_merits_own_list():
    values = rules.values_for(FIELDS['inspections.type'])
    assert [o.value for o in values] == ['MAJOR', 'ANNUAL', 'ADHOC']
    assert [o.label for o in values] == ['Major', 'Annual', 'Ad hoc']


def test_assessment_status_is_merits_own_list():
    values = rules.values_for(FIELDS['assessments.status_name'])
    names = set(catalog.catalogs()['AssessmentStatuses'].values())
    assert {o.value for o in values} == names


def test_every_choice_field_has_values_to_choose_from():
    for key, field in FIELDS.items():
        if field.kind == 'choice':
            assert rules.values_for(field), key


def test_the_lines_are_offered_main_tube_first():
    values = rules.values_for(FIELDS['lines.part'])
    assert values[0].value == 'Main Tube' and len(values) == 6


def test_scrapped_is_offered_only_when_scrapped_joints_are_read():
    field = FIELDS['risers.state']
    working = {o.value: o for o in rules.values_for(field, riser_report())}
    assert not working['Scrapped'].enabled
    assert 'scrapped and not-in-programme' in working['Scrapped'].why
    assert working['Active'].enabled
    whole = {o.value: o for o in rules.values_for(
        field, riser_report(whole_fleet=True))}
    assert whole['Scrapped'].enabled


def test_a_choice_matches_however_merit_spells_it_on_the_record():
    """InspectionType keeps `major`; the catalogue says MAJOR."""
    rule = rules.rule_for('type', 'is', values=['MAJOR'])
    from domain.model import Inspection
    assert rule.holds(Inspection('i', type='major'))
    assert not rule.holds(Inspection('i', type='annual'))


# -- what a condition says ------------------------------------------------

NOW = datetime(2026, 10, 28, 12, 0)


@pytest.mark.parametrize('operator, held, inside, outside', [
    ('is', dict(values=['MAJOR', 'ANNUAL']), 'Annual', 'Adhoc'),
    ('is_not', dict(values=['MAJOR']), 'Annual', 'major'),
    ('contains', dict(text='dig'), 'K Dighe', 'P Ma'),
    ('at_least', dict(low=5), 5, 4.9),
    ('at_most', dict(high=5), 5, 5.1),
    ('between', dict(low=2, high=4), 3, 4.5),
    ('empty', {}, '', 'x'),
    ('present', {}, 'x', None),
])
def test_each_operator_makes_the_condition_it_says(operator, held, inside,
                                                   outside):
    rule = rules.rule_for('v', operator, **held)

    class Held:
        def __init__(self, v):
            self.v = v
    assert rule.holds(Held(inside), NOW)
    assert not rule.holds(Held(outside), NOW)


def test_dates_by_year_span_and_range():
    class Held:
        def __init__(self, v):
            self.v = v
    this_year = rules.rule_for('v', 'this_year')
    assert this_year.holds(Held(datetime(2026, 1, 2)), NOW)
    assert not this_year.holds(Held(datetime(2025, 12, 31)), NOW)
    last = rules.rule_for('v', 'last', days=90)
    assert last.holds(Held(NOW - timedelta(days=89)), NOW)
    assert not last.holds(Held(NOW - timedelta(days=91)), NOW)
    in_year = rules.rule_for('v', 'year', year=2024)
    assert in_year.holds(Held(datetime(2024, 6, 1)), NOW)
    ranged = rules.rule_for('v', 'between', start=datetime(2026, 3, 1),
                            end=datetime(2026, 3, 3))
    assert ranged.holds(Held(datetime(2026, 3, 3, 18, 0)), NOW), \
        'up to the end of the last day'
    assert not ranged.holds(Held(datetime(2026, 3, 4)), NOW)


@pytest.mark.parametrize('operator, held, says', [
    ('is', {}, 'Choose at least one value'),
    ('between', dict(low=5, high=2), 'bigger'),
    ('between', dict(start=datetime(2026, 3, 3), end=datetime(2026, 3, 1)),
     'after the second'),
    ('contains', dict(text='  '), 'contain'),
    ('year', {}, 'Choose a year'),
])
def test_a_condition_that_would_match_nothing_is_refused(operator, held,
                                                         says):
    with pytest.raises(ValueError, match=says):
        rules.rule_for('v', operator, **held)


@pytest.mark.parametrize('operator, held', [
    ('is', dict(values=['MAJOR'])), ('is_not', dict(values=['MAJOR'])),
    ('contains', dict(text='a')), ('at_least', dict(low=1)),
    ('at_most', dict(high=1)), ('between', dict(low=1, high=2)),
    ('this_year', {}), ('year', dict(year=2025)), ('last', dict(days=30)),
    ('after', dict(start=datetime(2026, 1, 1))),
    ('before', dict(end=datetime(2026, 1, 1))),
    ('empty', {}), ('present', {}), ('yes', {}), ('no', {}),
])
def test_a_condition_reopens_on_the_operator_it_was_made_with(operator,
                                                              held):
    assert rules.operator_of(rules.rule_for('v', operator, **held)) == \
        operator


# -- the sentence ---------------------------------------------------------

def test_the_sentence_writes_merits_values_as_a_person_does():
    report = riser_report(links=(Attach(
        'assessments', on='riser_id', reduce='latest',
        where=(Narrow('status_name', among=('CONFIRMED',)),
               Narrow('inspection_type', among=('MAJOR', 'ADHOC')))),))
    said = wording.sentence(report)
    assert 'the status is Confirmed' in said
    assert 'the inspection type is Major or Ad hoc' in said


def test_the_sentence_says_a_span_and_a_bound():
    report = riser_report(
        links=(Attach('assessments', on='riser_id',
                      where=(Narrow('assessed_date', within_days=365),)),),
        expand=Expand(over='anomalies',
                      where=(Narrow('remaining_life', at_most=5),)))
    said = wording.sentence(report)
    assert 'the assessed date is in the last 12 months' in said
    assert 'split by line whose remaining life is at most 5' in said


def test_pretty_leaves_a_name_already_written_to_be_read():
    assert pretty('Not in Program') == 'Not in Program'
    assert pretty('SEVERE') == 'Severe'
    assert pretty('adhoc') == 'Ad hoc'


# -- what stops a run, and tidying up -------------------------------------

def test_nothing_runs_without_a_rig_or_a_column():
    blockers = rules.run_blockers(riser_report(columns=()), 0)
    assert 'Choose at least one rig.' in blockers
    assert 'Add at least one column.' in blockers
    assert rules.run_blockers(riser_report(), 1) == []


def test_tidying_takes_out_exactly_what_cannot_be_filled():
    stranded = Report(
        name='x', spine='assessments',
        links=(Attach('inspections', on='riser.id'),),
        where=(Narrow('status_name', among=('CONFIRMED',)),
               Narrow('nonsense', present=True)),
        columns=('risers.joint_number', 'assessments.assessor',
                 'inspections.date', 'operations.well_name'))
    tidy = rules.tidied(stranded)
    assert tidy.links == ()
    assert tidy.columns == ('risers.joint_number', 'assessments.assessor')
    assert tidy.where == (Narrow('status_name', among=('CONFIRMED',)),)
    assert rules.run_blockers(tidy, 1) == []


# -- the built-ins, and reports saved by the first version ----------------

def test_every_built_in_runs_as_it_ships():
    for report in saved.BUILT_IN:
        assert rules.run_blockers(report, 1) == [], report.name


def test_a_built_in_cannot_be_overwritten(tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    with pytest.raises(ValueError):
        saved.keep(saved.BUILT_IN[0])


def test_a_copy_is_somebodys_own_and_keeps_its_definition():
    copy = saved.copy_of(saved.BUILT_IN[0], {r.name for r in saved.BUILT_IN})
    assert copy.name == f'{saved.BUILT_IN[0].name} (copy)'
    assert not saved.is_built_in(copy.name)
    assert copy.columns == saved.BUILT_IN[0].columns
    again = saved.copy_of(copy, {copy.name})
    assert again.name == f'{saved.BUILT_IN[0].name} (copy) 2'


def test_a_report_saved_by_the_first_version_opens_with_its_columns(
        tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    (tmp_path / 'reports.json').write_text('''{"reports": [{
        "name": "Old one", "spine": "risers",
        "columns": ["spine.joint_number", "attached.assessor",
                    "part.part", "part.worst", "spine.length"],
        "attach": {"source": "assessments", "on": "riser_id",
                   "reduce": "latest", "by": "assessed_date",
                   "where": [{"field": "status_name", "equals": "Confirmed"}]},
        "expand": {"over": "anomalies", "where": [], "order": [],
                   "order_on": ""}}]}''', encoding='utf-8')
    old = next(r for r in saved.mine() if r.name == 'Old one')
    assert old.columns == ('risers.joint_number', 'assessments.assessor',
                           'lines.part', 'lines.severity', 'risers.length')
    assert rules.run_blockers(old, 1) == []


def test_a_saved_built_in_name_comes_back_as_a_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    name = saved.BUILT_IN[0].name
    (tmp_path / 'reports.json').write_text(
        '{"reports": [{"name": "%s", "spine": "risers", '
        '"columns": ["risers.joint_number"]}]}' % name, encoding='utf-8')
    names = [r.name for r in saved.mine()]
    assert names.count(name) == 1
    assert f'{name} (copy)' in names


def test_a_condition_with_dates_survives_saving(tmp_path, monkeypatch):
    monkeypatch.setattr(saved.settings, 'DATA_DIR', tmp_path)
    report = riser_report(name='Dated', links=(Attach(
        'assessments', on='riser_id',
        where=(Narrow('assessed_date', after=datetime(2026, 1, 1),
                      before=datetime(2026, 3, 1)),
               Narrow('status_name', among=('PENDING',), negate=True))),))
    saved.keep(report)
    back = next(r for r in saved.mine() if r.name == 'Dated')
    assert back == report


def test_an_unknown_old_key_is_left_out_rather_than_kept_broken():
    assert migrate('spine.water_depth', 'risers') is None
    assert migrate('spine.length', 'risers') == 'risers.length', \
        'Length is a column now, read from the riser\'s detail'
    assert migrate('attached.date', 'risers', 'inspections') == \
        'inspections.date'
