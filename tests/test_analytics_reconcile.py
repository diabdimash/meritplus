"""
Why this page's number differs from Merit's.

Both numbers were right and they counted different things, which is the worst
kind of disagreement: nothing looks broken, so nothing gets fixed, and whoever
is reading has to take somebody's word for which to believe.

Merit's six figures overlap. This page's list puts each joint at one stage.
Rather than argue, the two are joined on the riser and the difference becomes a
list of joints.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import merit, reconcile, stages, workflow
from features.analytics.questions import Joint, RigStanding
from features.analytics.workflow import Record

NOW = datetime(2026, 8, 24)
ACTIVE = 3


def joint(number='LGS-045', cert_days=300, inspect_days=300,
          inspected_days_ago=None):
    return Joint(riser_id=number, joint_number=number, serial=f's-{number}',
                 account='Transocean', rig='Deepwater Aquila',
                 condition=3, state=ACTIVE,
                 expires=NOW + timedelta(days=cert_days),
                 next_inspection=(None if inspect_days is None
                                  else NOW + timedelta(days=inspect_days)),
                 last_inspected=(None if inspected_days_ago is None
                                 else NOW - timedelta(days=inspected_days_ago)),
                 inspection_type='Annual')


def rig(joints):
    return RigStanding('s-1', 'Deepwater Aquila', 'Transocean', list(joints))


def record(kind=workflow.INSPECTIONS, state='DRAFT', riser='LGS-045',
           days_ago=5):
    return Record(kind, f'{kind}-{riser}', state, NOW - timedelta(days=days_ago),
                  riser_id=riser, joint=riser, serial='s',
                  rig='Deepwater Aquila', account='Transocean',
                  type_name='Annual', raised_by='Devin Kline')


def tally(key, rows, total=None, known=True):
    return merit.Tally(key, merit.BY_KEY[key].words,
                       (total if total is not None else len(rows)) if known
                       else None,
                       list(rows),
                       partial=total is not None and total > len(rows))


def riser_row(number):
    """A searchRisers row, which carries its own id."""
    return {'id': number, 'jointNumber': number,
            'serialNumber': f's-{number}', 'site': {'name': 'Deepwater Aquila'}}


def assessment_row(number):
    """A searchAssessments row, which carries the riser underneath."""
    return {'id': f'a-{number}',
            'riser': {'id': number, 'jointNumber': number,
                      'serialNumber': f's-{number}'}}


# -- finding the riser in whichever shape Merit sent -----------------------

def test_a_riser_row_carries_its_own_id():
    assert reconcile.riser_id(riser_row('LGS-045')) == 'LGS-045'


def test_a_record_row_carries_the_riser_underneath():
    """
    An assessment row's own id is the assessment's. Reading that as the riser
    would match nothing and report every figure as a total disagreement.
    """
    assert reconcile.riser_id(assessment_row('LGS-045')) == 'LGS-045'


def test_a_row_that_is_neither_is_not_guessed_at():
    assert reconcile.riser_id({}) == ''
    assert reconcile.riser_id(None) == ''


def test_a_joint_is_named_by_its_joint_number():
    assert reconcile.label_of(assessment_row('LGS-045')) == 'LGS-045'


def test_a_joint_with_no_number_falls_back_to_its_serial():
    assert reconcile.label_of({'serialNumber': '11053607-001'}) \
        == '11053607-001'


# -- agreeing ---------------------------------------------------------------

def test_the_same_joints_both_ways_is_agreement():
    placed = stages.place([rig([joint('a', cert_days=300, inspect_days=300)])],
                          [record(workflow.ASSESSMENTS, 'CONFIRMED', 'a',
                                  days_ago=400)], NOW)
    found = reconcile.against(tally('assessments_due', [riser_row('a')]),
                              placed, 'assessments_due')
    assert found.here == 1
    assert found.agrees
    assert found.says == ''


# -- the overlap that explains the reported difference ---------------------

def test_a_joint_merit_counts_twice_is_counted_once_here():
    """
    The reported case. Merit puts a joint with no assessment on file *and* a
    draft somebody started into both Assessments due and New and draft. This
    page puts it at one stage -- being assessed -- because work under way
    beats work that is due and a list showing it twice would be worse.
    """
    placed = stages.place([rig([joint('a')])],
                          [record(workflow.ASSESSMENTS, 'DRAFT', 'a')], NOW)

    due = reconcile.against(tally('assessments_due', [riser_row('a')]),
                            placed, 'assessments_due')
    assert due.here == 0
    assert due.says == 'this page: 0'
    assert [one.label for one in due.only_merit] == ['a']
    assert due.only_merit[0].stage == stages.ASSESSING

    started = reconcile.against(
        tally('assessments_new_draft', [assessment_row('a')]),
        placed, 'assessments_new_draft')
    assert started.agrees


def test_the_reason_is_where_this_page_put_it():
    placed = stages.place([rig([joint('a')])],
                          [record(workflow.ASSESSMENTS, 'DRAFT', 'a')], NOW)
    found = reconcile.against(tally('assessments_due', [riser_row('a')]),
                              placed, 'assessments_due')
    reason = found.only_merit[0].because
    assert 'Assessment under way' in reason
    assert stages.MEANS[stages.ASSESSING] in reason


def test_the_reasons_are_tallied_most_first():
    joints = [joint('a'), joint('b'), joint('c', inspect_days=-30)]
    placed = stages.place([rig(joints)],
                          [record(workflow.ASSESSMENTS, 'DRAFT', 'a'),
                           record(workflow.ASSESSMENTS, 'DRAFT', 'b')], NOW)
    found = reconcile.against(
        tally('assessments_due', [riser_row('a'), riser_row('b'),
                                  riser_row('c')]),
        placed, 'assessments_due')
    first = next(iter(found.reasons))
    assert found.reasons[first] == 2
    assert 'Assessment under way' in first


# -- a joint Merit counts that was never read ------------------------------

def test_a_joint_this_page_never_read_says_so_rather_than_a_stage():
    """
    Merit counted a riser on a rig nobody read. Reporting a stage for it would
    be inventing one; reporting nothing would read as agreement.
    """
    placed = stages.place([rig([joint('a')])], [record(riser='a')], NOW)
    found = reconcile.against(tally('inspections_due', [riser_row('zzz')]),
                              placed, 'inspections_due')
    assert found.only_merit[0].stage == ''
    assert found.only_merit[0].because == 'not among the joints read'


# -- the other direction ---------------------------------------------------

def test_a_joint_this_page_counts_that_merit_did_not_return():
    placed = stages.place([rig([joint('a', inspect_days=-30)])], [], NOW)
    found = reconcile.against(tally('inspections_due', []), placed,
                              'inspections_due')
    assert found.here == 1
    assert [one.label for one in found.only_here] == ['a']


# -- what it will not claim ------------------------------------------------

def test_a_failed_ask_is_reconciled_against_nothing():
    """
    There is no difference to report against a figure Merit never gave, and
    reporting one would invent a disagreement.
    """
    found = reconcile.against(
        merit.Tally('assessments_due', 'x', None), [], 'assessments_due')
    assert found.known is False
    assert found.says == ''
    assert found.only_merit == [] and found.only_here == []


def test_a_page_of_merits_rows_is_said_to_be_a_page():
    """
    Only the rows Merit sent can be joined. Treating the missing ones as
    agreement would report a clean reconciliation of a third of the figure.
    """
    placed = stages.place([rig([joint('a')])], [], NOW)
    found = reconcile.against(
        tally('assessments_due', [riser_row('a')], total=137), placed,
        'assessments_due')
    assert found.partial is True


# -- Merit's tiles are six questions, not six parts of one number ----------

def test_the_overlap_between_merits_own_figures_is_countable():
    """
    Adding Merit's six tiles up double-counts, which is fine for Merit and
    wrong for a work list. Saying by how much is the point.
    """
    tallies = {
        'assessments_due': tally('assessments_due', [riser_row('a'),
                                                     riser_row('b')]),
        'assessments_new_draft': tally('assessments_new_draft',
                                       [assessment_row('a')]),
    }
    assert reconcile.overlap(tallies) == 1


def test_the_overlap_is_unknown_if_any_figure_failed():
    tallies = {'assessments_due': merit.Tally('assessments_due', 'x', None)}
    assert reconcile.overlap(tallies) is None


def test_every_merit_figure_has_a_stage_answering_it():
    """
    A figure with nothing to compare against would silently never reconcile.
    """
    for key in merit.BY_KEY:
        assert reconcile.ANSWERS.get(key), key
        for stage in reconcile.ANSWERS[key]:
            assert stage in stages.ORDER
