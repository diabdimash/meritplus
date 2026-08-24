"""
Everything owed, in one list.

Four different records in Merit -- an expiring certificate, an inspection
falling due, an assessment nobody has written, a draft somebody abandoned --
and one thing to whoever plans the week. They were spread across three views,
so seeing all the work meant visiting three of them and adding up by hand.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import todo, workflow
from features.analytics.questions import Joint, RigStanding
from features.analytics.todo import ASSESS, FINISH, INSPECT, RENEW
from features.analytics.workflow import Record

NOW = datetime(2026, 8, 24)
ACTIVE, SCRAPPED = 3, 4


def joint(cert_days=None, inspect_days=300, inspected_days_ago=None,
          number='LGS-045', state=ACTIVE, kind='Annual'):
    """
    Scheduled by default. A joint with no next-inspection date is now due --
    Merit's rule -- so leaving it unset would put an inspection into every
    test that meant to be about something else.
    """
    return Joint(
        riser_id=number, joint_number=number, serial='20091483-10450',
        account='Transocean', rig='Deepwater Aquila', condition=3, state=state,
        expires=None if cert_days is None else NOW + timedelta(days=cert_days),
        next_inspection=(None if inspect_days is None
                         else NOW + timedelta(days=inspect_days)),
        last_inspected=(None if inspected_days_ago is None
                        else NOW - timedelta(days=inspected_days_ago)),
        inspection_type=kind)


def rig(name='Deepwater Aquila', joints=()):
    return RigStanding('s-1', name, 'Transocean', list(joints))


def draft(days_ago=40, state='PENDING', who='Devin Kline', number='BVS-027'):
    return Record(workflow.INSPECTIONS, f'i-{number}', state,
                  NOW - timedelta(days=days_ago), riser_id=number,
                  joint=number, serial='s', rig='Constellation Brava Star',
                  account='HMH', type_name='Annual', raised_by=who)


# -- the four kinds --------------------------------------------------------

def test_an_expiring_certificate_is_work():
    items = todo.gather([rig(joints=[joint(cert_days=-31)])], now=NOW)
    assert [i.kind for i in items] == [RENEW]
    assert items[0].says == '31d overdue'


def test_an_inspection_falling_due_is_work():
    items = todo.gather([rig(joints=[joint(inspect_days=4)])], now=NOW)
    assert [i.kind for i in items] == [INSPECT]
    assert items[0].says == 'in 4d'


def test_a_joint_inspected_but_not_assessed_is_work():
    """
    The inspection is done and nothing says when the next one is, because that
    is the assessment's job. It was a hint on the old page and nothing you
    could click.
    """
    one = joint(inspect_days=-200, inspected_days_ago=8)
    items = todo.gather([rig(joints=[one])], now=NOW)
    assert [i.kind for i in items] == [ASSESS]
    assert 'next date unset' in items[0].detail


def test_a_draft_left_sitting_is_work():
    items = todo.gather([rig()], [draft(days_ago=40)], now=NOW)
    assert [i.kind for i in items] == [FINISH]
    assert items[0].says == '40d overdue'
    assert 'Devin Kline' in items[0].detail


def test_all_four_land_in_one_list():
    """The whole point: no adding up across three views."""
    rigs = [rig(joints=[
        joint(cert_days=-31, number='a'),
        joint(inspect_days=4, number='b'),
        joint(inspect_days=-200, inspected_days_ago=8, number='c'),
    ])]
    items = todo.gather(rigs, [draft()], now=NOW)
    assert {i.kind for i in items} == {RENEW, INSPECT, ASSESS, FINISH}


# -- the order somebody works in -------------------------------------------

def test_the_latest_comes_first():
    rigs = [rig(joints=[joint(cert_days=5, number='soon'),
                        joint(cert_days=-90, number='ancient'),
                        joint(cert_days=-2, number='just')])]
    assert [i.label for i in todo.gather(rigs, now=NOW)] == \
        ['ancient', 'just', 'soon']


def test_a_record_with_no_date_is_never_called_stuck():
    """
    Nothing can be known to be sitting if there is no date to measure from,
    so it is left out rather than counted as overdue by nought days.
    """
    dateless = Record(workflow.INSPECTIONS, 'x', 'DRAFT', None,
                      riser_id='n', joint='nodate', rig='r')
    assert todo.gather([rig()], [dateless], now=NOW) == []


def test_work_with_no_date_would_sort_last():
    """Defensive: nothing produces one today, and a None must not read as 0."""
    late = todo.Item(RENEW, 'r', 'late', 's', 'i', NOW, -5)
    nodate = todo.Item(RENEW, 'r', 'nodate', 's', 'i', None, None)
    assert sorted([nodate, late],
                  key=lambda i: (i.days is None,
                                 i.days if i.days is not None else 0)
                  )[0].label == 'late'


# -- what it does not include ----------------------------------------------

def test_a_healthy_joint_is_not_work():
    rigs = [rig(joints=[joint(cert_days=300, inspect_days=300)])]
    assert todo.gather(rigs, now=NOW) == []


def test_a_scrapped_joint_is_nobody_work():
    rigs = [rig(joints=[joint(cert_days=-100, state=SCRAPPED)])]
    assert todo.gather(rigs, now=NOW) == []


def test_a_confirmed_record_is_not_a_draft_to_finish():
    assert todo.gather([rig()], [draft(state='CONFIRMED')], now=NOW) == []


def test_a_draft_from_this_week_is_not_yet_stuck():
    assert todo.gather([rig()], [draft(days_ago=3)], now=NOW) == []


def test_a_joint_can_owe_two_things_at_once():
    """A certificate and an inspection are separate jobs on the same joint."""
    rigs = [rig(joints=[joint(cert_days=-10, inspect_days=-10)])]
    assert sorted(i.kind for i in todo.gather(rigs, now=NOW)) == \
        sorted([INSPECT, RENEW])


def test_only_the_kinds_asked_for_come_back():
    rigs = [rig(joints=[joint(cert_days=-10, inspect_days=-10)])]
    items = todo.gather(rigs, now=NOW, kinds=(RENEW,))
    assert [i.kind for i in items] == [RENEW]


# -- how it reads ----------------------------------------------------------

@pytest.mark.parametrize('days, urgency, says', [
    (-31, todo.LATE, '31d overdue'),
    (-1, todo.LATE, '1d overdue'),
    (0, todo.SOON, 'today'),
    (30, todo.SOON, 'in 30d'),
    (31, todo.AHEAD, 'in 31d'),
])
def test_a_date_is_never_left_bare(days, urgency, says):
    items = todo.gather([rig(joints=[joint(cert_days=days)])], now=NOW)
    assert items[0].urgency == urgency
    assert items[0].says == says


# -- the tallies -----------------------------------------------------------

def test_each_kind_is_counted():
    rigs = [rig(joints=[joint(cert_days=-1, number='a'),
                        joint(cert_days=-2, number='b'),
                        joint(inspect_days=1, number='c')])]
    assert todo.counts(todo.gather(rigs, now=NOW)) == {
        RENEW: 2, INSPECT: 1, ASSESS: 0, FINISH: 0}


def test_urgency_is_counted():
    """
    Ahead is a narrow band on purpose: nothing becomes work until it is inside
    sixty days, so "ahead" means between a month and two out.
    """
    rigs = [rig(joints=[joint(cert_days=-1, number='a'),
                        joint(cert_days=10, number='b'),
                        joint(cert_days=45, number='c')])]
    assert todo.by_urgency(todo.gather(rigs, now=NOW)) == {
        todo.LATE: 1, todo.SOON: 1, todo.AHEAD: 1}


def test_work_is_counted_per_rig():
    rigs = [rig('Aquila', [joint(cert_days=-1, number='a')]),
            rig('Voyager', [joint(cert_days=-1, number='b'),
                            joint(cert_days=-2, number='c')])]
    assert todo.by_rig(todo.gather(rigs, now=NOW)) == {'Voyager': 2, 'Aquila': 1}


def test_what_is_late_can_be_asked_for_on_its_own():
    rigs = [rig(joints=[joint(cert_days=-1, number='late'),
                        joint(cert_days=10, number='soon')])]
    assert [i.label for i in todo.overdue(todo.gather(rigs, now=NOW))] == ['late']


# -- one timeline for all of it --------------------------------------------

def test_every_kind_is_drawn_on_the_same_axis():
    """
    A month where certificates, inspections and assessments all land is the
    month to plan around, and that only shows when they share an axis.
    """
    rigs = [rig(joints=[joint(cert_days=40, number='a'),
                        joint(inspect_days=40, number='b')])]
    wall = todo.month_wall(todo.gather(rigs, now=NOW), now=NOW)
    assert set(wall['rows']) == {RENEW, INSPECT}
    assert wall['months'][0] == 'Aug 26'


def test_what_is_already_late_is_not_put_in_a_future_month():
    rigs = [rig(joints=[joint(cert_days=-40, number='a')])]
    wall = todo.month_wall(todo.gather(rigs, now=NOW), now=NOW)
    assert wall['late'][RENEW] == 1
    assert RENEW not in wall['rows']


def test_a_kind_with_nothing_coming_is_not_an_empty_series():
    """An empty line on a chart reads as a category that exists and is zero."""
    rigs = [rig(joints=[joint(cert_days=40)])]
    wall = todo.month_wall(todo.gather(rigs, now=NOW), now=NOW)
    assert INSPECT not in wall['rows']
