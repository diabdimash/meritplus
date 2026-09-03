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
          number='LGS-045', state=ACTIVE, kind='Annual', condition=3,
          remaining_life=None):
    inspected = (None if inspected_days_ago is None
                 else NOW - timedelta(days=inspected_days_ago))
    return Joint(riser_id=number, joint_number=number, serial='s',
                 account='Transocean', rig='Deepwater Aquila',
                 remaining_life=remaining_life,
                 condition=condition, state=state,
                 expires=None if cert_days is None else NOW + timedelta(days=cert_days),
                 next_inspection=(None if inspect_days is None
                                  else NOW + timedelta(days=inspect_days)),
                 last_inspected=inspected,
                 # apply_inspections writes the typed dates alongside the
                 # untyped one, so a joint built by hand carries all three or
                 # it is not the shape the code actually sees.
                 last_major=inspected if kind.lower() == 'major' else None,
                 last_annual=inspected if kind.lower() == 'annual' else None,
                 inspection_type=kind)


def rig(joints):
    return RigStanding('s-1', 'Deepwater Aquila', 'Transocean', list(joints))


def record(kind=workflow.INSPECTIONS, state='DRAFT', riser='LGS-045',
           days_ago=40, kind_name='Annual'):
    return Record(kind, f'{kind}-{riser}', state,
                  NOW - timedelta(days=days_ago), riser_id=riser, joint=riser,
                  serial='s', rig='Deepwater Aquila', account='Transocean',
                  type_name=kind_name, raised_by='Devin Kline')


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


def test_a_joint_inspected_since_its_date_is_not_waiting_for_an_inspector():
    """
    Merit: an inspection confirmed within ninety days before the date it was
    due covers that date. The joint carries its last confirmed inspection
    whether or not the records were read again, and reading only one of the
    two sources called a joint due that had just been inspected.
    """
    assert stage_of([joint(inspect_days=-200, inspected_days_ago=8)]) \
        != stages.INSPECTION_DUE


def test_a_joint_left_unfit_owes_an_inspection_whatever_its_dates_say():
    """
    A major that ends in condition 5 has not finished the job: the joint
    cannot return to service without a valid condition, so it owes another
    inspection. Merit's four clauses are all about dates, so under them this
    joint reads as settled with a next date ten months out -- and it is not
    settled, it is out of service waiting for somebody.
    """
    unfit = joint(inspect_days=300, cert_days=300, condition=5)
    assert stage_of([unfit]) == stages.INSPECTION_DUE


def test_a_recent_inspection_does_not_settle_a_joint_left_unfit():
    """It happened. It did not settle anything."""
    unfit = joint(inspect_days=-30, inspected_days_ago=5, kind='Major',
                  condition=5)
    major = record(state='CONFIRMED', days_ago=5, kind_name='Major')
    assert stage_of([unfit], [major]) == stages.INSPECTION_DUE


def test_condition_four_still_settles():
    """
    Four is "significant damage, requires onboard repairs" -- repairable, and
    not the line that was drawn. Only five stops a joint returning.
    """
    assert stage_of([joint(condition=4)], [record(state='CONFIRMED')]) \
        != stages.INSPECTION_DUE


def test_condition_zero_still_settles():
    """Access not permitted was considered and is not the rule chosen."""
    assert stage_of([joint(condition=0)], [record(state='CONFIRMED')]) \
        != stages.INSPECTION_DUE


def test_nothing_left_in_the_worst_component_owes_an_inspection():
    assert stage_of([joint(remaining_life=0)]) == stages.INSPECTION_DUE


def test_life_nobody_measured_is_not_life_spent():
    """
    Remaining life lives on the assessment detail and nothing reads it yet, so
    it is None on every joint. Treating that as nothing left would put the
    whole fleet out of service on missing data.
    """
    assert stage_of([joint(remaining_life=None)],
                    [record(workflow.ASSESSMENTS, 'CONFIRMED', days_ago=30)]) \
        == stages.SETTLED


def test_life_still_left_settles():
    assert stage_of([joint(remaining_life=2.5)],
                    [record(workflow.ASSESSMENTS, 'CONFIRMED', days_ago=30)]) \
        == stages.SETTLED


def test_somebody_already_working_on_an_unfit_joint_beats_it_being_due():
    """Work under way still wins: it is not waiting for an inspector."""
    unfit = joint(condition=5)
    assert stage_of([unfit], [record(state='DRAFT')]) == stages.INSPECTING


def test_a_scrapped_joint_at_condition_five_is_still_nobody_work():
    assert stage_of([joint(condition=5, state=SCRAPPED)]) == stages.OUT


def test_an_annual_does_not_discharge_a_major():
    """
    They are different jobs on different clocks. Merit pairs them -- "no major
    / annual inspection ... 90 days before the next major / annual inspection
    date" -- and comparing against whichever inspection came last, of whatever
    kind, closed out majors nobody had done.
    """
    owes_major = joint(inspect_days=-30, kind='Major')
    annual = record(state='CONFIRMED', days_ago=10)          # type_name Annual
    assert stage_of([owes_major], [annual]) == stages.INSPECTION_DUE


def test_a_major_is_discharged_by_a_major():
    owes_major = joint(inspect_days=-30, kind='Major')
    major = record(state='CONFIRMED', days_ago=10, kind_name='Major')
    assert stage_of([owes_major], [major]) != stages.INSPECTION_DUE


def test_an_annual_is_discharged_by_an_annual():
    owes_annual = joint(inspect_days=-30, kind='Annual')
    annual = record(state='CONFIRMED', days_ago=10)
    assert stage_of([owes_annual], [annual]) != stages.INSPECTION_DUE


def test_a_major_does_not_silently_discharge_an_annual_either():
    """
    Like covers like, both ways. Whether a major is thorough enough to stand
    in for an annual is a question about risers rather than about software,
    and Merit's wording does not say it does -- so this does not decide it.
    """
    owes_annual = joint(inspect_days=-30, kind='Annual')
    major = record(state='CONFIRMED', days_ago=10, kind_name='Major')
    assert stage_of([owes_annual], [major]) == stages.INSPECTION_DUE


def test_an_ad_hoc_inspection_discharges_neither():
    """Merit's rule says so in as many words: "this will ignore ad hoc"."""
    owes = joint(inspect_days=-30, kind='Annual')
    adhoc = record(state='CONFIRMED', days_ago=10, kind_name='Ad Hoc')
    assert stage_of([owes], [adhoc]) == stages.INSPECTION_DUE


def test_a_riser_with_no_assessment_on_file_needs_one():
    """
    Merit: "If no assessment on file". Not "inspected and not yet assessed",
    which is what this asked before and is a different question -- and the
    reason the page showed two assessments due where Merit showed three.
    """
    assert stage_of([joint()], [record(state='CONFIRMED')]) \
        == stages.ASSESSMENT_DUE


def test_an_assessment_from_over_a_year_ago_is_due_again():
    """Merit: "OR IF the Most recent assessment date >365 days old"."""
    stale = record(workflow.ASSESSMENTS, 'CONFIRMED', days_ago=400)
    assert stage_of([joint()], [stale]) == stages.ASSESSMENT_DUE


def test_an_assessment_from_this_year_is_not_due_again():
    fresh = record(workflow.ASSESSMENTS, 'CONFIRMED', days_ago=30)
    assert stage_of([joint()], [fresh]) == stages.SETTLED


def test_nothing_read_is_not_taken_as_nothing_on_file():
    """
    "No assessment on file" is true of every riser in the fleet when nobody
    read the assessments. Reporting all of them as due because a request
    failed would be the loudest possible way to be wrong.
    """
    assert stage_of([joint()], []) == stages.SETTLED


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
    """
    It is finished, so nobody is part way through it. What the joint needs
    next is then Merit's question: the confirmed inspection covers the date
    it was due, and with no assessment on file it needs one of those.
    """
    placed = stage_of([joint(inspect_days=-30)], [record(state='CONFIRMED')])
    assert placed != stages.INSPECTING
    assert placed == stages.ASSESSMENT_DUE


def test_a_draft_started_this_week_still_counts_as_under_way():
    """
    Merit counts every draft and reddens the ones past fourteen days. Using
    that threshold to filter instead hid a draft somebody started on Monday,
    which is why the page showed two unfinished records against Merit's three.
    """
    assert stage_of([joint()], [record(days_ago=2)]) == stages.INSPECTING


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
