"""
ReportStatistics: what a generated report contains.

These figures are shown to the person deciding whether a riser may keep running,
so the ones that are easy to get subtly wrong are pinned here: a grade of 0 is
Access Not Permitted rather than a clean result, Merit sends grades as strings
on getInspection and as bare integers elsewhere, and a joint is condemned by its
worst finding rather than its average one.
"""

from datetime import datetime

import pytest

from core.job_manager import Job
from features.disposition.statistics import (
    ReportStatistics, collect, components_of,
)

#: 1 Jan 2026 and 1 Jun 2026, epoch seconds, as Merit sends them.
JANUARY = int(datetime(2026, 1, 15).timestamp())
JUNE = int(datetime(2026, 6, 20).timestamp())


def inspection(**overrides):
    base = {
        'id': 'insp-1',
        'type': {'id': 2, 'name': 'ANNUAL'},
        'status': {'id': 3, 'name': 'CONFIRMED'},
        'dateCreated': JANUARY,
        'riser': {
            'id': 'riser-1',
            'serialnumber': '11053607-001',
            'site': {'id': 'site-a', 'name': 'Deepwater Aquila'},
            'status': {'id': 2},
        },
    }
    base.update(overrides)
    return base


def components(*grades):
    """One component whose sub components carry the given grades."""
    return {'box': {'subComponents': {
        f'sub{index}': {'condition': {'id': grade}}
        for index, grade in enumerate(grades)
    }}}


# -- counting inspections --------------------------------------------------

def test_counts_inspections_risers_and_sites_without_double_counting():
    stats = collect([
        inspection(id='a'),
        inspection(id='b'),                                  # same riser, same site
        inspection(id='c', riser={'id': 'riser-2',
                                  'site': {'name': 'Noble Venturer'}}),
    ])
    assert stats.inspections == 3
    assert len(stats.risers) == 2
    assert len(stats.sites) == 2


def test_merit_type_names_are_written_the_way_the_app_writes_them():
    stats = collect([
        inspection(type={'id': 3, 'name': 'ADHOC'}),
        inspection(type={'id': 1, 'name': 'MAJOR'}),
        inspection(type={'id': 2, 'name': 'ANNUAL'}),
    ])
    assert set(stats.types) == {'Ad hoc', 'Major', 'Annual'}


def test_riser_status_is_read_from_the_search_result():
    stats = collect([
        inspection(riser={'id': 'r1', 'status': {'id': 5}}),
        inspection(riser={'id': 'r2', 'status': {'id': 5}}),
        inspection(riser={'id': 'r3', 'status': {'id': 1}}),
    ])
    assert stats.riser_statuses == {5: 2, 1: 1}


def test_an_inspection_missing_everything_is_still_counted_and_does_not_raise():
    stats = collect([{}, None, 'not an inspection'])
    assert stats.inspections == 1  # only the mapping; the rest are not inspections
    assert stats.risers == set()


# -- counting conditions ---------------------------------------------------

def test_a_joint_is_condemned_by_its_worst_finding():
    stats = ReportStatistics()
    stats.add_components(components('1', '3', '5'))
    assert stats.joint_conditions == {5: 1}


def test_every_sub_component_grade_is_counted_separately():
    stats = ReportStatistics()
    stats.add_components(components('1', '3', '5'))
    stats.add_components(components('1', '1'))
    assert stats.sub_conditions == {1: 3, 3: 1, 5: 1}


def test_grades_arrive_as_strings_on_get_inspection():
    stats = ReportStatistics()
    stats.add_components({'box': {'subComponents': {
        'a': {'condition': {'id': '4'}},
        'b': {'condition': {'id': 4}},
    }}})
    assert stats.sub_conditions == {4: 2}


def test_general_condition_is_read_when_condition_is_absent():
    stats = ReportStatistics()
    stats.add_components({'box': {'subComponents': {
        'a': {'generalCondition': {'id': '2'}},
    }}})
    assert stats.sub_conditions == {2: 1}


def test_access_not_permitted_is_kept_as_its_own_grade():
    """Zero is the absence of an inspection, not a clean result."""
    stats = ReportStatistics()
    stats.add_components(components('0', '0'))
    assert stats.sub_conditions == {0: 2}
    assert stats.joint_conditions == {0: 1}


def test_a_joint_with_nothing_graded_counts_as_neither_good_nor_bad():
    stats = ReportStatistics()
    stats.add_components({'box': {'subComponents': {
        'a': {'condition': {'id': None}},
        'b': {'condition': {'id': 'null'}},
    }}})
    assert stats.joint_conditions == {}
    assert stats.sub_conditions == {}


def test_grades_outside_merits_scale_are_ignored_rather_than_charted():
    stats = ReportStatistics()
    stats.add_components(components('9', 'moderate', '3'))
    assert stats.sub_conditions == {3: 1}


# -- presenting ------------------------------------------------------------

def test_period_spans_the_inspections_included():
    stats = collect([inspection(dateCreated=JANUARY),
                     inspection(dateCreated=JUNE)])
    assert stats.period == 'Jan to Jun 2026'


def test_period_is_empty_when_no_inspection_carried_a_date():
    assert collect([inspection(dateCreated=None)]).period == ''


def test_headline_omits_figures_it_has_nothing_to_say_about():
    stats = collect([inspection()])
    figures = stats.headline()
    assert figures['Inspections'] == 1
    assert 'Assessments' not in figures     # no detail sheets were fetched


def test_breakdowns_are_ordered_worst_grade_first_then_detail():
    stats = collect([inspection()])
    stats.add_components(components('1', '4'))
    assert list(stats.breakdowns()) == [
        'Worst grade per joint',
        'Every sub component graded',
        'Inspection type',
        'Riser status in Merit',
    ]


def test_a_band_is_labelled_with_the_severity_in_a_word():
    """A legend carries "3 Moderate"; the whole sentence goes on the segment."""
    stats = ReportStatistics()
    stats.add_components(components('3'))
    band = stats.breakdowns()['Worst grade per joint'][0]
    assert band.label == '3 Moderate'
    assert 'Moderate damage or deterioration' in band.detail
    assert band.count == 1
    assert band.colour.startswith('#')


@pytest.mark.parametrize('grade, label', [
    (0, '0 Access Not Permitted'),   # not a severity, so not shortened to one
    (1, '1 No damage'),              # "1 No" would say nothing
    (2, '2 Slight'),
    (3, '3 Moderate'),
    (4, '4 Significant'),
    (5, '5 Severe'),
])
def test_every_grade_has_a_legend_label(grade, label):
    stats = ReportStatistics()
    stats.add_components(components(str(grade)))
    assert stats.breakdowns()['Worst grade per joint'][0].label == label


def test_empty_statistics_produce_no_breakdowns_at_all():
    assert ReportStatistics().breakdowns() == {}


# -- publishing ------------------------------------------------------------

def test_publish_puts_the_figures_on_the_job():
    job = Job(id='j1', name='Test')
    stats = collect([inspection()])
    stats.add_components(components('5'))
    stats.publish(job)

    assert job.summary['Inspections'] == 1
    assert 'Worst grade per joint' in job.breakdowns


def test_publish_never_fails_a_report_that_otherwise_succeeded():
    class Hostile(Job):
        def record(self, key, value):
            raise RuntimeError('boom')

    stats = collect([inspection()])
    stats.publish(Hostile(id='j2', name='Test'))  # must not raise


# -- reading Merit's response ---------------------------------------------

@pytest.mark.parametrize('detail', [
    {'data': {'inspection': {'components': {'box': {}}}}},
    {'inspection': {'components': {'box': {}}}},
])
def test_components_are_found_in_either_response_shape(detail):
    """
    The report modules read ``data.inspection``; the captured fixture has no
    ``data`` wrapper. Counting must not be what decides which is right.
    """
    assert components_of(detail) == {'box': {}}


@pytest.mark.parametrize('detail', [None, {}, {'data': {}}, {'inspection': None},
                                    {'inspection': {'components': []}}])
def test_an_unrecognised_response_yields_nothing_rather_than_raising(detail):
    assert components_of(detail) == {}
