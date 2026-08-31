"""
What the dashboard counts, and what it refuses to.

Merit was asked directly what its riser row carries, and it carries almost
everything: the certificate dates, when the next inspection falls due and of
what type, where the joint is in its life and how damaged it is. One request
per rig, and the rest is arithmetic -- which is what these exercise, with no
network anywhere near them.

Two things it must not confuse. `condition` is damage; `state` is where the
joint is in its life. And Merit excludes Scrapped and Not in Program from every
count on its own dashboard, because a scrapped joint with a lapsed certificate
is not work anybody has.
"""

from datetime import datetime, timedelta

import pytest

from features.analytics import questions as q
from features.analytics.questions import CERTIFICATE, INSPECTION, Joint, RigStanding

NOW = datetime(2026, 8, 22)

ACTIVE, PRESERVED, IN_REPAIR, SCRAPPED, NOT_IN_PROGRAMME = 3, 1, 2, 4, 5
MODERATE, SEVERE = 3, 5


def joint(cert_days=None, inspect_days=None, state=ACTIVE, condition=MODERATE,
          number='A-1', kind='Annual', issued_days_ago=365):
    return Joint(
        riser_id=number, joint_number=number, serial='11053607-001',
        account='Transocean', rig='Deepwater Aquila',
        condition=condition, state=state,
        issued=NOW - timedelta(days=issued_days_ago),
        expires=None if cert_days is None else NOW + timedelta(days=cert_days),
        next_inspection=(None if inspect_days is None
                         else NOW + timedelta(days=inspect_days)),
        inspection_type=kind)


def rig(name='Deepwater Aquila', joints=()):
    return RigStanding(site_id='s-1', name=name, account='Transocean',
                       joints=list(joints))


# -- reading the row -------------------------------------------------------

ROW = {
    'id': 'f73afea2-960e-11ef-850b-0242ac180002',
    'jointNumber': '1',
    'serialNumber': '10681554-001-9',
    'account': {'id': 'a-1', 'name': 'Transocean'},
    'rig': {'id': 'r-1', 'name': 'Deepwater Corcovado - Offshore'},
    'status': {'id': 3},
    'certificateIssueDate': 1781758800,
    'certificateExpirationDate': 1813294800,
    'assessment': {'nextInspectionDate': 1813294800,
                   'nextInspectionType': {'id': 2, 'name': 'Annual'},
                   'riserState': 3},
}


class FakeApi:
    def __init__(self, rows, calls):
        self.rows, self.calls = rows, calls

    def search_risers(self, site_ids, count=500, **filters):
        self.calls.append((tuple(site_ids), filters))
        return list(self.rows)


@pytest.fixture
def merit(monkeypatch):
    calls = []
    monkeypatch.setattr(q, 'MeritAPIClient',
                        lambda auth: FakeApi([ROW], calls))
    return calls


def test_everything_on_the_row_is_read(merit):
    one = q.read_rigs(None, [{'id': 's-1', 'name': 'Corcovado'}])[0].joints[0]
    assert one.joint_number == '1'
    assert one.serial == '10681554-001-9'
    assert one.account == 'Transocean'
    assert one.rig == 'Deepwater Corcovado - Offshore'
    assert one.condition == 3
    assert one.state == 3
    assert one.expires == datetime.fromtimestamp(1813294800)
    assert one.next_inspection == datetime.fromtimestamp(1813294800)
    assert one.inspection_type == 'Annual'


def test_the_two_scales_are_named_apart(merit):
    one = q.read_rigs(None, [{'id': 's-1', 'name': 'Corcovado'}])[0].joints[0]
    assert one.condition_name == 'Moderate'
    assert one.state_name == 'Active'


@pytest.mark.parametrize('code, words', [
    (1, 'No damage'), (2, 'Slight'), (3, 'Moderate'),
    (4, 'Significant'), (5, 'Severe'), (0, 'Unknown'), (None, ''),
])
def test_damage_is_spelled_out(code, words):
    """
    Merit calls the best grade NONE. Title-cased that reads as a missing value
    on a page of dates, so the one grade that is good news looked like absent
    data.
    """
    assert q.condition_words(code) == words


def test_a_rig_is_one_request(merit):
    q.read_rigs(None, [{'id': 's-1', 'name': 'X'}])
    assert len(merit) == 1


def test_merits_own_filters_are_never_asked_for(merit):
    """Asked directly, expired returned 113 of 113 joints."""
    q.read_rigs(None, [{'id': 's-1', 'name': 'X'}])
    for _sites, filters in merit:
        assert not any(filters.get(name) for name in
                       ('expired', 'overdue', 'valid'))


def test_a_row_with_no_assessment_is_still_read(monkeypatch):
    bare = {'id': 'r-9', 'jointNumber': '9', 'serialNumber': 's'}
    monkeypatch.setattr(q, 'MeritAPIClient', lambda auth: FakeApi([bare], []))
    one = q.read_rigs(None, [{'id': 's-1', 'name': 'X'}])[0].joints[0]
    assert one.next_inspection is None
    assert one.state is None


def test_a_rig_that_cannot_be_read_is_kept_and_says_why(monkeypatch):
    class Broken:
        def search_risers(self, *a, **k):
            raise RuntimeError('Merit said no')

    monkeypatch.setattr(q, 'MeritAPIClient', lambda auth: Broken())
    rigs = q.read_rigs(None, [{'id': 's-1', 'name': 'X'}])
    assert 'Merit said no' in rigs[0].error


# -- who is counted --------------------------------------------------------

@pytest.mark.parametrize('state, counted', [
    (ACTIVE, True), (PRESERVED, True), (IN_REPAIR, True),
    (SCRAPPED, False), (NOT_IN_PROGRAMME, False), (None, True),
])
def test_scrapped_and_out_of_programme_joints_are_not_work(state, counted):
    """Merit leaves both out of every count, and a lapsed certificate on a
    scrapped joint is nobody's job."""
    assert joint(state=state).counted is counted


def test_an_excluded_joint_is_in_no_tally():
    one = rig(joints=[joint(-10, state=ACTIVE), joint(-10, state=SCRAPPED)])
    assert one.certificate_counts(NOW)['expired'] == 1


def test_what_was_left_out_is_said():
    """A joint dropped without explanation is one somebody goes looking for."""
    one = rig(joints=[joint(state=SCRAPPED), joint(state=NOT_IN_PROGRAMME),
                      joint(state=ACTIVE)])
    assert q.excluded([one]) == {'Scrapped': 1, 'Not in Program': 1}


# -- where a date stands ---------------------------------------------------

@pytest.mark.parametrize('days, expected', [
    (-15, 'expired'), (-1, 'expired'), (0, 'expiring'),
    (60, 'expiring'), (61, 'valid'), (300, 'valid'),
])
def test_a_certificate_is_read_from_its_expiry(days, expected):
    assert joint(cert_days=days).certificate_state(NOW) == expected


@pytest.mark.parametrize('days, expected', [
    (-15, 'expired'), (30, 'expiring'), (200, 'valid'),
])
def test_an_inspection_is_read_the_same_way(days, expected):
    assert joint(inspect_days=days).inspection_state(NOW) == expected


def test_a_certificate_with_no_date_is_its_own_answer():
    """Valid would hide it; expired would invent an emergency."""
    assert joint().certificate_state(NOW) == 'unknown'


def test_an_inspection_with_no_date_is_due_because_merit_says_so():
    """
    Merit's rule has four clauses; two say a joint is due when there is no
    assessment at all, or one that sets no next date. Both arrive as an empty
    nextInspectionDate. Shown as "no date" they read as a joint with nothing
    to do, which is how a joint nobody has ever inspected disappeared.
    """
    assert joint().inspection_state(NOW) == 'expired'
    assert joint().inspection_date_known is False


def test_a_scheduled_inspection_still_reads_as_scheduled():
    assert joint(inspect_days=300).inspection_state(NOW) == 'valid'
    assert joint(inspect_days=300).inspection_date_known is True


# -- what falls due --------------------------------------------------------

def test_certificates_and_inspections_are_one_chart_with_two_kinds():
    one = rig(joints=[joint(cert_days=40, inspect_days=100)])
    wall = q.due_wall([one], now=NOW)
    assert wall.rows[CERTIFICATE][2] == 1        # Oct
    assert wall.rows[INSPECTION][3] == 1         # Dec-ish, later month
    assert sum(wall.rows[CERTIFICATE]) == 1
    assert sum(wall.rows[INSPECTION]) == 1


def test_a_campaign_shows_as_a_spike():
    """112 of 113 due inside sixty days is what the real fleet does."""
    campaign = rig(joints=[joint(cert_days=75, number=f'J-{n}')
                           for n in range(40)])
    wall = q.due_wall([campaign], now=NOW, kinds=(CERTIFICATE,))
    assert max(wall.rows[CERTIFICATE]) == 40


def test_what_is_already_past_is_not_put_into_a_future_month():
    one = rig(joints=[joint(cert_days=-40, number=f'J-{n}') for n in range(30)])
    wall = q.due_wall([one], now=NOW, kinds=(CERTIFICATE,))
    assert wall.overdue[CERTIFICATE] == 30
    assert sum(wall.rows[CERTIFICATE]) == 0
    assert wall.overdue_total == 30


def test_the_busiest_month_is_named():
    one = rig(joints=[joint(cert_days=75, number=f'J-{n}') for n in range(9)])
    wall = q.due_wall([one], now=NOW, kinds=(CERTIFICATE,))
    assert wall.busiest == 'Nov 26'


def test_a_scrapped_joint_falls_due_for_nobody():
    one = rig(joints=[joint(cert_days=40, state=SCRAPPED)])
    wall = q.due_wall([one], now=NOW)
    assert sum(wall.rows[CERTIFICATE]) == 0


# -- what kind of inspection -----------------------------------------------

def test_the_kinds_of_inspection_coming_are_counted():
    """
    Merit charts Major and Annual separately and then warns the two can add up
    to more than the total. Counting joints rather than obligations makes that
    footnote unnecessary.
    """
    one = rig(joints=[joint(inspect_days=10, kind='Annual', number='a'),
                      joint(inspect_days=10, kind='Major', number='b'),
                      joint(inspect_days=10, kind='Major', number='c'),
                      joint(inspect_days=900, kind='Major', number='d')])
    assert q.inspection_types([one], NOW) == {'Annual': 1, 'Major': 2}


def test_an_inspection_with_no_type_is_still_counted():
    one = rig(joints=[joint(inspect_days=10, kind='')])
    assert q.inspection_types([one], NOW) == {'Unstated': 1}


# -- state against condition -----------------------------------------------

def test_the_matrix_places_a_joint_by_both_scales():
    """
    An Active joint in SEVERE condition is a different problem from a
    Preserved one, and one count of "severe" hides which.
    """
    one = rig(joints=[joint(state=ACTIVE, condition=SEVERE, number='a'),
                      joint(state=PRESERVED, condition=SEVERE, number='b'),
                      joint(state=ACTIVE, condition=SEVERE, number='c')])
    matrix = q.condition_matrix([one])
    assert matrix['cells'][(ACTIVE, SEVERE)] == 2
    assert matrix['cells'][(PRESERVED, SEVERE)] == 1
    assert matrix['states'] == [PRESERVED, ACTIVE]
    assert matrix['conditions'] == [SEVERE]


def test_a_joint_missing_either_scale_is_not_placed():
    one = rig(joints=[joint(state=None, condition=SEVERE),
                      joint(state=ACTIVE, condition=None)])
    assert q.condition_matrix([one])['cells'] == {}


# -- across the fleet ------------------------------------------------------

def test_the_fleet_tally_can_be_asked_for_either_kind():
    fleet = [rig('A', [joint(cert_days=-5, inspect_days=300)]),
             rig('B', [joint(cert_days=300, inspect_days=-5)])]
    assert q.fleet_counts(fleet, NOW, CERTIFICATE)['expired'] == 1
    assert q.fleet_counts(fleet, NOW, INSPECTION)['expired'] == 1


def test_the_attention_list_is_soonest_first_and_crosses_rigs():
    fleet = [rig('A', [joint(cert_days=50, number='A-soon')]),
             rig('B', [joint(cert_days=-30, number='B-gone')])]
    listed = q.attention_list(fleet, NOW, CERTIFICATE)
    assert [j.label for _r, j in listed] == ['B-gone', 'A-soon']
    assert listed[0][0].name == 'B'


def test_the_attention_list_can_be_asked_about_inspections():
    fleet = [rig('A', [joint(cert_days=300, inspect_days=-3, number='overdue')])]
    assert [j.label for _r, j in q.attention_list(fleet, NOW, INSPECTION)] \
        == ['overdue']


def test_the_attention_list_can_be_cut_short():
    fleet = [rig(joints=[joint(cert_days=-n, number=f'J-{n}')
                         for n in range(1, 30)])]
    assert len(q.attention_list(fleet, NOW, CERTIFICATE, limit=10)) == 10


# -- two things worth reporting rather than assuming -----------------------

def test_the_certificate_life_is_measured():
    """The COS generator writes a year; real joints carried 365 and 422."""
    one = rig(joints=[Joint('r', 'A-1', 's', issued=datetime(2026, 6, 18),
                            expires=datetime(2027, 6, 18))])
    assert q.certificate_life([one]) == 365


def test_how_often_a_certificate_expires_on_the_inspection_date():
    """
    On the first real joint read they were the same date. Where that holds,
    Merit's two charts are one chart, and saying so beats drawing both.
    """
    one = rig(joints=[joint(cert_days=100, inspect_days=100, number='a'),
                      joint(cert_days=100, inspect_days=200, number='b')])
    assert q.certificate_tracks_inspection([one]) == 0.5


def test_nothing_dated_gives_nothing_rather_than_zero():
    assert q.certificate_tracks_inspection([rig(joints=[joint()])]) is None
    assert q.certificate_life([rig(joints=[joint()])]) is None


# -- the filters, which narrow what was already read -----------------------

def _state(rigs, **filters):
    return {'rigs': list(rigs), 'filters': filters}


def test_nothing_chosen_narrows_nothing():
    from features.analytics import page
    one = rig(joints=[joint(), joint()])
    assert page._rigs_shown(_state([one])) == [one]


def test_a_customer_filter_keeps_only_that_customer():
    from features.analytics import page
    from dataclasses import replace
    theirs = replace(joint(number='a'), account='Noble')
    ours = joint(number='b')
    shown = page._rigs_shown(_state([rig(joints=[theirs, ours])],
                                    customers=['Noble']))
    assert [j.label for j in shown[0].joints] == ['a']


def test_a_condition_filter_keeps_only_those_grades():
    from features.analytics import page
    one = rig(joints=[joint(condition=SEVERE, number='bad'),
                      joint(condition=MODERATE, number='ok')])
    shown = page._rigs_shown(_state([one], conditions=[SEVERE]))
    assert [j.label for j in shown[0].joints] == ['bad']


def test_a_state_filter_keeps_only_those_states():
    from features.analytics import page
    one = rig(joints=[joint(state=ACTIVE, number='live'),
                      joint(state=PRESERVED, number='stored')])
    shown = page._rigs_shown(_state([one], states=[PRESERVED]))
    assert [j.label for j in shown[0].joints] == ['stored']


def test_filters_compose():
    """All at once, not one at a time."""
    from features.analytics import page
    one = rig(joints=[joint(state=ACTIVE, condition=SEVERE, number='both'),
                      joint(state=ACTIVE, condition=MODERATE, number='wrong grade'),
                      joint(state=PRESERVED, condition=SEVERE, number='wrong state')])
    shown = page._rigs_shown(_state([one], states=[ACTIVE], conditions=[SEVERE]))
    assert [j.label for j in shown[0].joints] == ['both']


def test_a_rig_left_with_nothing_is_still_a_rig():
    """Dropping it would make the fleet look smaller than it is."""
    from features.analytics import page
    one = rig(joints=[joint(condition=MODERATE)])
    shown = page._rigs_shown(_state([one], conditions=[SEVERE]))
    assert len(shown) == 1 and shown[0].joints == []


def test_filtering_does_not_touch_what_was_read():
    """Read once, narrowed locally: changing a filter is not another request."""
    from features.analytics import page
    one = rig(joints=[joint(condition=SEVERE), joint(condition=MODERATE)])
    held = _state([one], conditions=[SEVERE])
    page._rigs_shown(held)
    assert len(held['rigs'][0].joints) == 2


# -- a joint that has been inspected is not overdue ------------------------

def _inspection(riser_id='A-1', days_ago=10, state='CONFIRMED', kind='Annual'):
    from features.analytics.workflow import INSPECTIONS, Record
    return Record(kind=INSPECTIONS, record_id=f'i-{riser_id}', state=state,
                  started=NOW - timedelta(days=days_ago), riser_id=riser_id,
                  joint=riser_id, serial='s', rig='Deepwater Aquila',
                  account='Transocean', type_name=kind,
                  raised_by='Devin Kline', finished_by='David Alatorre')


def test_a_joint_inspected_since_it_was_due_is_not_overdue():
    """
    Reported from live use: joints shown as overdue that had just been
    inspected and confirmed. The riser row carries the date the last
    assessment set, and no new assessment has been written, so the old date
    stands. Merit's own rule covers this and mine did not.
    """
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    assert one.joints[0].inspection_state(NOW) == 'expired'

    applied = q.apply_inspections([one], [_inspection('A-1', days_ago=10)])
    assert applied[0].joints[0].inspection_state(NOW) == 'done'


def test_a_joint_at_condition_five_is_not_fit_to_return():
    """
    Merit's scale puts 5 at severe. A major that ends there has not finished
    the job -- the joint cannot go back to work without a valid condition.
    """
    from dataclasses import replace as _replace
    unfit = _replace(joint(inspect_days=300), condition=5)
    assert unfit.fit_to_return is False
    assert 'condition 5' in unfit.why_unfit
    # Owed now, not "valid until next March".
    assert unfit.inspection_state(NOW) == 'expired'


def test_a_joint_at_condition_four_is_fit():
    from dataclasses import replace as _replace
    assert _replace(joint(inspect_days=300), condition=4).fit_to_return is True


def test_nothing_left_means_not_fit():
    from dataclasses import replace as _replace
    spent = _replace(joint(inspect_days=300), remaining_life=0)
    assert spent.fit_to_return is False
    assert 'remaining life' in spent.why_unfit


def test_life_nobody_measured_is_not_life_spent():
    """
    Nothing populates remaining life yet -- it is on the assessment detail,
    one request per riser. Treating None as nothing left would put the whole
    fleet out of service on missing data.
    """
    from dataclasses import replace as _replace
    assert _replace(joint(inspect_days=300),
                    remaining_life=None).fit_to_return is True


def test_an_unfit_joint_is_never_counted_as_inspected():
    """It happened. It did not settle anything."""
    from dataclasses import replace as _replace
    unfit = _replace(joint(inspect_days=-30), condition=5,
                     last_annual=NOW - timedelta(days=5))
    assert unfit.inspected_since_due() is False


def test_the_two_kinds_are_kept_apart():
    """
    Major and annual are different jobs on different clocks. Collapsed into
    one date, a confirmed annual closed out a major nobody had done -- a joint
    reported as inspected when the inspection it owed had not happened.
    """
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections(
        [one], [_inspection('A-1', days_ago=10, kind='Annual'),
                _inspection('A-1', days_ago=300, kind='Major')])
    joint_ = applied[0].joints[0]
    assert joint_.last_annual == NOW - timedelta(days=10)
    assert joint_.last_major == NOW - timedelta(days=300)
    assert joint_.last_inspected == NOW - timedelta(days=10)


def test_a_joint_owing_a_major_is_not_covered_by_an_annual():
    owes_major = rig(joints=[joint(inspect_days=-30, number='A-1',
                                   kind='Major')])
    applied = q.apply_inspections(
        [owes_major], [_inspection('A-1', days_ago=10, kind='Annual')])
    assert applied[0].joints[0].inspected_since_due() is False
    assert applied[0].joints[0].inspection_state(NOW) == 'expired'


def test_a_joint_owing_a_major_is_covered_by_a_major():
    owes_major = rig(joints=[joint(inspect_days=-30, number='A-1',
                                   kind='Major')])
    applied = q.apply_inspections(
        [owes_major], [_inspection('A-1', days_ago=10, kind='Major')])
    assert applied[0].joints[0].inspection_state(NOW) == 'done'


def test_an_ad_hoc_inspection_sets_no_date_at_all():
    """Merit: "this will ignore ad hoc inspections"."""
    one = rig(joints=[joint(inspect_days=-30, number='A-1')])
    applied = q.apply_inspections(
        [one], [_inspection('A-1', days_ago=5, kind='Ad Hoc')])
    assert applied[0].joints[0].last_inspected is None
    assert applied[0].joints[0].last_annual is None


def test_which_kind_is_due_is_read_off_the_row():
    assert joint(kind='Major').due_kind == q.MAJOR
    assert joint(kind='Annual').due_words == 'Annual'
    assert joint(kind='Ad Hoc').due_kind == ''
    assert joint(kind='').due_words == 'Inspection'


def test_an_unstated_kind_falls_back_to_whichever_came_last():
    """
    Saying nothing would report every such joint as never inspected. The
    newest of either is the best that can be said when the row does not say
    which kind is due.
    """
    one = rig(joints=[joint(inspect_days=-30, number='A-1', kind='')])
    applied = q.apply_inspections(
        [one], [_inspection('A-1', days_ago=10, kind='Annual')])
    assert applied[0].joints[0].last_of_due_kind == NOW - timedelta(days=10)


def test_being_inspected_is_not_the_same_as_being_scheduled():
    """
    Nothing says when the next one is, because that is the assessment's job
    and it has not been done. Calling it scheduled would hide real work.
    """
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1')])
    counts = applied[0].inspection_counts(NOW)
    assert counts['done'] == 1
    assert counts['valid'] == 0
    assert counts['expired'] == 0


def test_those_joints_are_listed_as_needing_an_assessment():
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1')])
    waiting = q.awaiting_assessment(applied, NOW)
    assert [j.label for _r, j in waiting] == ['A-1']


def test_an_inspection_long_before_the_due_date_covers_nothing():
    """Merit's ninety days: an inspection half a year early was not this one."""
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1', days_ago=400)])
    assert applied[0].joints[0].inspection_state(NOW) == 'expired'


def test_an_inspection_just_inside_ninety_days_does_cover_it():
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    # due 200 days ago; inspected 289 days ago is 89 days before it was due
    applied = q.apply_inspections([one], [_inspection('A-1', days_ago=289)])
    assert applied[0].joints[0].inspection_state(NOW) == 'done'


@pytest.mark.parametrize('kind', ['Ad Hoc', 'ADHOC', ''])
def test_an_ad_hoc_inspection_does_not_satisfy_a_due_date(kind):
    """Merit's rule says so: "this will ignore ad hoc inspections"."""
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1', kind=kind)])
    assert applied[0].joints[0].inspection_state(NOW) == 'expired'


@pytest.mark.parametrize('state', ['DRAFT', 'PENDING', 'REJECTED'])
def test_an_unconfirmed_inspection_has_not_happened(state):
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1', state=state)])
    assert applied[0].joints[0].inspection_state(NOW) == 'expired'


def test_the_most_recent_inspection_is_the_one_that_counts():
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections(
        [one], [_inspection('A-1', days_ago=400), _inspection('A-1', days_ago=5)])
    assert applied[0].joints[0].last_inspected == NOW - timedelta(days=5)


def test_an_inspection_on_another_joint_covers_nothing():
    one = rig(joints=[joint(inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('B-2')])
    assert applied[0].joints[0].inspection_state(NOW) == 'expired'


def test_reading_no_inspections_leaves_everything_as_it_was():
    """
    None read is not the same as none exists, so nothing is assumed either
    way and the joints come back untouched.
    """
    one = rig(joints=[joint(inspect_days=-200)])
    assert q.apply_inspections([one], []) == [one]


def test_a_certificate_is_untouched_by_any_of_this():
    """Only the inspection side has this rule; a certificate expires or not."""
    one = rig(joints=[joint(cert_days=-30, inspect_days=-200, number='A-1')])
    applied = q.apply_inspections([one], [_inspection('A-1')])
    assert applied[0].joints[0].certificate_state(NOW) == 'expired'
