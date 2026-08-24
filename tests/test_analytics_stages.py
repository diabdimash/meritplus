"""
Where every joint stands, one stage each.

A dashboard of exceptions says what is wrong. It does not say where the
inventory is, and those are different questions: "fourteen overdue" tells you
nothing about whether the other three hundred are settled, half inspected, or
sitting in somebody's drafts.

Exactly one stage per joint is what makes the stages add up to the fleet, and
what stops the same joint being counted as two different jobs.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import stages, workflow
from features.analytics.questions import Joint, RigStanding
from features.analytics.workflow import Record

NOW = datetime(2026, 8, 24)
ACTIVE, SCRAPPED, NOT_IN_PROGRAMME = 3, 4, 5


def joint(cert_days=300, inspect_days=300, inspected_days_ago=None,
          number='LGS-045', state=ACTIVE):
    return Joint(riser_id=number, joint_number=number, serial='s',
                 account='Transocean', rig='Deepwater Aquila',
                 condition=3, state=state,
                 expires=None if cert_days is None else NOW + timedelta(days=cert_days),
                 next_inspection=(None if inspect_days is None
                                  else NOW + timedelta(days=inspect_days)),
                 last_inspected=(None if inspected_days_ago is None
                                 else NOW - timedelta(days=inspected_days_ago)),
                 inspection_type='Annual')


def rig(joints):
    return RigStanding('s-1', 'Deepwater Aquila', 'Transocean', list(joints))


def record(kind=workflow.INSPECTIONS, state='DRAFT', riser='LGS-045',
           days_ago=40):
    return Record(kind, f'{kind}-{riser}', state,
                  NOW - timedelta(days=days_ago), riser_id=riser, joint=riser,
                  serial='s', rig='Deepwater Aquila', account='Transocean',
                  type_name='Annual', raised_by='Devin Kline')


def stage_of(joints, records=()):
    return stages.place([rig(joints)], records, NOW)[0].stage


# -- one stage each --------------------------------------------------------

def test_a_healthy_joint_is_settled():
    assert stage_of([joint()]) == stages.SETTLED


def test_a_scrapped_joint_is_out_of_programme():
    assert stage_of([joint(state=SCRAPPED)]) == stages.OUT
    assert stage_of([joint(state=NOT_IN_PROGRAMME)]) == stages.OUT


def test_an_overdue_inspection_with_nothing_started_needs_one():
    assert stage_of([joint(inspect_days=-30)]) == stages.INSPECTION_DUE


def test_an_inspected_joint_needs_an_assessment():
    assert stage_of([joint(inspect_days=-200, inspected_days_ago=8)]) \
        == stages.ASSESSMENT_DUE


def test_a_joint_with_only_a_certificate_problem_needs_a_certificate():
    assert stage_of([joint(cert_days=-10)]) == stages.CERTIFICATE_DUE


# -- work under way beats work that is due --------------------------------

def test_an_open_inspection_means_somebody_is_already_on_it():
    """
    The joint is not waiting for an inspector, it is waiting for whoever
    started the draft. Saying both would count one job twice.
    """
    assert stage_of([joint(inspect_days=-30)], [record()]) == stages.INSPECTING


def test_an_open_assessment_beats_an_assessment_being_due():
    """
    Which is the overlap that was reported: "write assessment" and "finish
    draft" were the same job on the same joint, listed twice.
    """
    placed = stage_of([joint(inspect_days=-200, inspected_days_ago=8)],
                      [record(workflow.ASSESSMENTS)])
    assert placed == stages.ASSESSING


@pytest.mark.parametrize('state', ['NEW', 'DRAFT', 'PENDING', 'REJECTED',
                                   'SOMETHING MERIT ADDS'])
def test_any_state_that_is_not_confirmed_counts_as_under_way(state):
    """
    NEW is in the workflow diagrams and not in Merit's catalogue. Listed
    explicitly it would have been missed; anything not confirmed is under way.
    """
    assert stage_of([joint(inspect_days=-30)], [record(state=state)]) \
        == stages.INSPECTING


def test_a_confirmed_record_is_not_under_way():
    assert stage_of([joint(inspect_days=-30)], [record(state='CONFIRMED')]) \
        == stages.INSPECTION_DUE


def test_an_inspection_under_way_beats_an_assessment_under_way():
    """An inspection comes first in the round, so it is the live job."""
    placed = stage_of([joint(inspect_days=-30)],
                      [record(workflow.ASSESSMENTS), record()])
    assert placed == stages.INSPECTING


def test_a_record_on_another_joint_holds_nothing_up():
    assert stage_of([joint(inspect_days=-30)], [record(riser='OTHER')]) \
        == stages.INSPECTION_DUE


def test_the_oldest_open_record_is_the_one_named():
    """Three abandoned drafts is one problem, not three."""
    placed = stages.place([rig([joint(inspect_days=-30)])],
                          [record(days_ago=10), record(days_ago=90)], NOW)[0]
    assert placed.record.age(NOW) == 90


def test_a_joint_out_of_programme_is_out_whatever_is_open_on_it():
    assert stage_of([joint(state=SCRAPPED, inspect_days=-30)], [record()]) \
        == stages.OUT


# -- the stages add up to the fleet ---------------------------------------

def test_every_joint_is_placed_exactly_once():
    joints = [joint(number='a'), joint(inspect_days=-30, number='b'),
              joint(cert_days=-10, number='c'), joint(state=SCRAPPED, number='d')]
    placed = stages.place([rig(joints)], [], NOW)
    assert len(placed) == len(joints)
    assert sum(stages.counts(placed).values()) == len(joints)


def test_the_counts_name_every_stage_even_the_empty_ones():
    counts = stages.counts(stages.place([rig([joint()])], [], NOW))
    assert set(counts) == set(stages.ORDER)
    assert counts[stages.SETTLED] == 1


def test_what_is_owed_leaves_out_settled_and_out_of_programme():
    joints = [joint(number='fine'), joint(state=SCRAPPED, number='gone'),
              joint(inspect_days=-30, number='due')]
    owed = stages.owed(stages.place([rig(joints)], [], NOW))
    assert [one.label for one in owed] == ['due']


def test_a_stage_can_be_asked_for_on_its_own():
    joints = [joint(number='a'), joint(inspect_days=-30, number='b')]
    placed = stages.place([rig(joints)], [], NOW)
    assert [one.label for one in stages.at(placed, stages.INSPECTION_DUE)] == ['b']


def test_each_rig_is_broken_down_so_a_bad_one_is_visible():
    """Averaged across a fleet a bad rig disappears."""
    good = RigStanding('s-1', 'Good rig', 'T', [joint(number='a')])
    bad = RigStanding('s-2', 'Bad rig', 'T',
                      [joint(inspect_days=-30, number='b'),
                       joint(inspect_days=-30, number='c')])
    rows = stages.by_rig(stages.place([good, bad], [], NOW))
    assert rows['Bad rig'][stages.INSPECTION_DUE] == 2
    assert rows['Good rig'][stages.INSPECTION_DUE] == 0
    assert rows['Good rig'][stages.SETTLED] == 1


# -- every stage says what it means ---------------------------------------

def test_every_stage_has_words_and_a_meaning_and_a_colour():
    for stage in stages.ORDER:
        assert stages.WORDS[stage]
        assert stages.MEANS[stage]
        assert stages.COLOURS[stage]
