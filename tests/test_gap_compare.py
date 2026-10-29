"""
The comparison, which is the whole of what this tool claims.

Most of these are about one thing: the ways two grades can differ that are
not subtraction. Merit's condition scale has a hole in it at 0, inspections
do not all record the same parts, and either mistake turns a report that
should say "somebody could not reach this" into one that says "this was
repaired".
"""

import copy
import json
import pathlib

from domain import comparison as compare
from domain.comparison import BETTER, BLOCKED, DROPPED, FIRST, SAME, WORSE

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
ROWS = json.loads(
    (FIXTURES / 'search_inspections.json').read_text())['data']['inspections']
DETAIL = json.loads((FIXTURES / 'get_inspection_full.json').read_text())

A_RISER = {'id': 'r1', 'jointNumber': 'AMS-106', 'serialNumber': '2009-10632',
           'site': {'name': 'Deepwater Luanda'}}


def seen(when=None, kind='Major', status='CONFIRMED'):
    return compare.Seen(id='i1', when=when, kind=kind, status=status)


def detail(**grades):
    """
    A getInspection envelope with the grades named here.

    Keys are sub-component keys from the fixture; a value of None removes
    the part from the inspection altogether, which is how a part comes to
    be recorded by one inspection and not the other.
    """
    out = copy.deepcopy(DETAIL)
    body = out.get('data', out)
    body = body.get('inspection', body)
    holds = {'ariserHardware': ('box', 'ariserHardware'),
             'chokeLine': ('box', 'chokeLine'),
             'zndt': ('box', 'zndt'),
             'buoyancy': ('mainTube', 'buoyancy'),
             'killLine': ('pin', 'killLine')}
    for key, grade in grades.items():
        where, sub = holds[key]
        subs = body['components'][where]['subComponents']
        if grade is None:
            subs.pop(sub, None)
            continue
        subs[sub]['condition'] = {'id': str(grade)}
        subs[sub].pop('generalCondition', None)
    return out


def spelled(envelope, component, name):
    """Rename a component the way Merit renames it between inspections."""
    body = envelope.get('data', envelope)
    body = body.get('inspection', body)
    body['components'][component]['name'] = name
    return envelope


def noted(envelope, key, said):
    holds = {'ariserHardware': ('box', 'ariserHardware'),
             'buoyancy': ('mainTube', 'buoyancy')}
    where, sub = holds[key]
    body = envelope.get('data', envelope)
    body = body.get('inspection', body)
    body['components'][where]['subComponents'][sub]['notes'] = said
    return envelope


def gap_of(latest, previous, **kw):
    return compare.compare(A_RISER, seen(**kw), seen(**kw), latest, previous)


def verdict_for(part, gap):
    return next(s.verdict for s in gap.shifts if s.part == part)


def shift_for(part, gap):
    return next(s for s in gap.shifts if s.part == part)


# -- the hole in the scale ----------------------------------------------------

def test_a_part_that_could_not_be_reached_is_not_an_improvement():
    """
    The sentence this tool must never print. Merit grades 1 (no damage) to
    5 (severe) and 0 means Access Not Permitted, so 4 to 0 is not a repair
    of four grades -- nobody looked at it.
    """
    gap = gap_of(detail(ariserHardware=0), detail(ariserHardware=4))
    shift = shift_for('Riser Hardware', gap)
    assert shift.verdict == BLOCKED
    assert shift.verdict != BETTER
    assert shift.steps == 0, 'and nothing is subtracted across a 0'
    assert 'not reached' in shift.said


def test_a_part_reached_for_the_first_time_is_not_a_deterioration():
    """The other direction across the same hole: 0 to 3 is the first look."""
    gap = gap_of(detail(ariserHardware=3), detail(ariserHardware=0))
    shift = shift_for('Riser Hardware', gap)
    assert shift.verdict == FIRST
    assert shift.steps == 0


def test_unreachable_both_times_moved_nothing():
    gap = gap_of(detail(ariserHardware=0), detail(ariserHardware=0))
    assert verdict_for('Riser Hardware', gap) == SAME


def test_the_verdicts_for_plain_grades_are_plain():
    assert compare.verdict_of(2, 4) == WORSE
    assert compare.verdict_of(4, 2) == BETTER
    assert compare.verdict_of(3, 3) == SAME


def test_a_grade_of_nought_is_not_treated_as_graded():
    assert compare.is_graded(0) is False
    assert compare.is_graded(None) is False
    assert compare.is_graded(1) is True
    assert compare.is_graded(5) is True
    assert compare.grade_words(0) == 'not reached'
    assert compare.grade_words(None) == 'not recorded'


# -- a part can be missing rather than unchanged ------------------------------

def test_a_part_only_the_newer_inspection_recorded_is_newly_recorded():
    gap = gap_of(detail(), detail(killLine=None))
    assert verdict_for('Kill Line', gap) == compare.ADDED


def test_a_part_that_stopped_being_recorded_is_reported_as_such():
    """
    Not as a change to nothing. A part that quietly dropped out of the
    inspection is the other half of a gap analysis: somebody knows less
    about this joint than they did last year.
    """
    gap = gap_of(detail(killLine=None), detail())
    shift = shift_for('Kill Line', gap)
    assert shift.verdict == DROPPED
    assert shift.steps == 0
    assert 'not recorded this time' in shift.said


# -- what a joint's row says --------------------------------------------------

def test_the_headline_names_the_worst_part_and_counts_the_rest():
    gap = gap_of(detail(ariserHardware=4, chokeLine=5),
                 detail(ariserHardware=2, chokeLine=4))
    assert gap.headline.startswith('Riser Hardware 2 to 4')
    assert '1 other part' in gap.headline


def test_the_headline_says_what_it_is_when_nothing_worsened():
    blocked = gap_of(detail(ariserHardware=0), detail(ariserHardware=3))
    assert 'could not be reached' in blocked.headline
    better = gap_of(detail(ariserHardware=2), detail(ariserHardware=4))
    assert better.headline.startswith('1 part improved')
    quiet = gap_of(detail(), detail())
    assert quiet.headline == 'Nothing changed'
    assert quiet.moved is False


def test_the_worst_is_the_biggest_fall_not_the_highest_grade():
    """
    A part that went 1 to 4 has moved further than one that went 4 to 5,
    and moving is what this report is about.
    """
    gap = gap_of(detail(ariserHardware=4, chokeLine=5),
                 detail(ariserHardware=1, chokeLine=4))
    assert gap.worst.part == 'Riser Hardware'
    assert gap.worst.steps == 3


def test_the_worst_falls_back_to_a_part_nobody_could_reach():
    gap = gap_of(detail(ariserHardware=0), detail(ariserHardware=4))
    assert gap.worst.verdict == BLOCKED
    assert gap.worst.part == 'Riser Hardware'


def test_a_joint_that_worsened_outranks_one_that_did_not():
    worse = gap_of(detail(ariserHardware=5), detail(ariserHardware=1))
    blocked = gap_of(detail(ariserHardware=0), detail(ariserHardware=4))
    quiet = gap_of(detail(), detail())
    order = sorted([quiet, blocked, worse], key=lambda g: g.rank, reverse=True)
    assert order == [worse, blocked, quiet]


def test_the_shifts_read_worst_first():
    gap = gap_of(detail(ariserHardware=4, buoyancy=1),
                 detail(ariserHardware=2, buoyancy=3))
    assert gap.shifts[0].verdict == WORSE
    assert gap.shifts[-1].verdict == SAME


def test_two_kinds_of_inspection_are_not_like_for_like():
    """
    A major and an ad hoc do not examine the same amount of riser, so a
    part can read as improved when it was simply looked at harder the first
    time. The pair is still made -- often it is all there is -- and marked.
    """
    gap = compare.compare(A_RISER, seen(kind='Major'), seen(kind='Ad Hoc'),
                          detail(), detail())
    assert gap.like_for_like is False
    same = compare.compare(A_RISER, seen(kind='Major'), seen(kind='Major'),
                           detail(), detail())
    assert same.like_for_like is True


def test_the_worst_grade_now_ignores_parts_nobody_reached():
    gap = gap_of(detail(ariserHardware=0, chokeLine=3), detail())
    assert gap.worst_grade_now == 3


# -- pairing ------------------------------------------------------------------

def one_row(rid, when, status=compare.CONFIRMED, joint='AMS-1', kind='Major'):
    return {'id': f'{rid}-{when}', 'dateCreated': when,
            'status': {'id': status}, 'type': {'id': 1, 'name': kind},
            'riser': {'id': rid, 'jointNumber': joint,
                      'serialNumber': 'S1', 'site': {'name': 'A rig'}}}


def test_the_newest_two_inspections_of_each_riser_are_the_pair():
    rows = [one_row('r1', 100), one_row('r1', 300), one_row('r1', 200)]
    pairing = compare.pair_up(rows)
    assert len(pairing.pairs) == 1
    _riser, latest, previous = pairing.pairs[0]
    assert latest.id == 'r1-300' and previous.id == 'r1-200'


def test_a_rejected_inspection_is_never_used():
    """
    A rejected record is a finding somebody threw out. Comparing against one
    reports damage that was decided not to be there.
    """
    rows = [one_row('r1', 300, status=compare.REJECTED),
            one_row('r1', 200), one_row('r1', 100)]
    _riser, latest, previous = compare.pair_up(rows).pairs[0]
    assert latest.id == 'r1-200' and previous.id == 'r1-100'
    loose = compare.pair_up(rows, confirmed_only=False)
    assert [s.id for s in loose.pairs[0][1:]] == ['r1-200', 'r1-100'], \
        'not even when drafts and pending records are allowed in'


def test_pending_inspections_are_left_out_unless_asked_for():
    rows = [one_row('r1', 300, status=compare.PENDING), one_row('r1', 200),
            one_row('r1', 100)]
    strict = compare.pair_up(rows)
    assert strict.pairs[0][1].id == 'r1-200'
    loose = compare.pair_up(rows, confirmed_only=False)
    assert loose.pairs[0][1].id == 'r1-300'


def test_a_riser_inspected_once_is_reported_rather_than_dropped():
    """
    A joint inspected once is not a joint in good condition. Omitted, a
    workbook of forty joints reads as a survey of the site.
    """
    pairing = compare.pair_up([one_row('r1', 100, joint='AMS-9')])
    assert len(pairing.pairs) == 0
    assert len(pairing.lone) == 1
    assert pairing.lone[0].joint == 'AMS-9'
    assert pairing.lone[0].why == 'one inspection only'


def test_an_undated_inspection_does_not_pass_itself_off_as_the_newest():
    rows = [one_row('r1', 100), one_row('r1', 200)]
    rows[0]['dateCreated'] = None
    _riser, latest, previous = compare.pair_up(rows).pairs[0]
    assert latest.id == 'r1-200'
    assert previous.when is None


def test_joints_sort_the_way_people_read_them():
    rows = []
    for n in (9, 106, 12):
        rows += [one_row(f'r{n}', 100, joint=f'AMS-{n}'),
                 one_row(f'r{n}', 200, joint=f'AMS-{n}')]
    order = [riser['jointNumber']
             for riser, _a, _b in compare.pair_up(rows).pairs]
    assert order == ['AMS-9', 'AMS-12', 'AMS-106']


def test_a_row_without_a_riser_id_cannot_be_paired_and_is_skipped():
    rows = [one_row('r1', 100), one_row('r1', 200)]
    rows.append({'id': 'x', 'dateCreated': 300,
                 'status': {'id': compare.CONFIRMED}, 'riser': {}})
    pairing = compare.pair_up(rows)
    assert len(pairing.pairs) == 1 and pairing.lone == []


def test_the_real_fixture_pairs_nothing_because_each_riser_appears_once():
    pairing = compare.pair_up(ROWS)
    assert len(pairing.pairs) == 0
    assert len(pairing.lone) == 3


# -- the figures --------------------------------------------------------------

def test_the_summary_counts_joints_and_parts_separately():
    worse = gap_of(detail(ariserHardware=4, chokeLine=5),
                   detail(ariserHardware=2, chokeLine=4))
    quiet = gap_of(detail(), detail())
    figures = compare.summary([worse, quiet])
    assert figures['risers'] == 2
    assert figures['worsened'] == 1, 'joints with something worse'
    assert figures[WORSE] == 2, 'parts that worsened, across both'
    assert figures['unchanged'] == 1


# -- one part, however Merit spelled it this time -----------------------------

def test_a_component_spelled_two_ways_is_still_one_component():
    """
    Live, a riser came back with "Main Tube" on one inspection and
    "Main-Tube" on the other. Keyed on the name as sent, that was two
    components: the panel drew two Main Tube cards, one saying every part
    was newly recorded and the other saying every part was no longer
    recorded, when nothing had changed but a hyphen -- and the grades that
    should have been compared never were.
    """
    gap = gap_of(spelled(detail(buoyancy=3), 'mainTube', 'Main Tube'),
                 spelled(detail(buoyancy=5), 'mainTube', 'Main-Tube'))
    names = [name for name, _parts in gap.by_component]
    assert names.count('Main Tube') == 1
    assert 'Main-Tube' not in names, 'and not under both spellings either'
    shift = shift_for('Buoyancy Module', gap)
    assert (shift.before, shift.after) == (5, 3)
    assert shift.verdict == BETTER, 'compared, not reported twice as absent'


def test_the_name_shown_is_the_one_the_newest_inspection_used():
    """That is the spelling somebody checking against Merit is looking at."""
    gap = gap_of(spelled(detail(), 'mainTube', 'Main Tube'),
                 spelled(detail(), 'mainTube', 'MAIN-TUBE'))
    assert [n for n, _p in gap.by_component if 'ain' in n.lower()]         == ['Main Tube']


def test_a_part_spelled_two_ways_is_still_one_part():
    gap = gap_of(detail(), detail())
    before = len(gap.shifts)
    latest = detail()
    body = latest.get('data', latest)
    body = body.get('inspection', body)
    body['components']['box']['subComponents']['ariserHardware']['name'] =         'Riser  hardware'
    assert len(gap_of(latest, detail()).shifts) == before


def test_names_that_differ_by_more_than_spelling_stay_apart():
    """`plain` takes out case, spacing and punctuation, and nothing else."""
    assert compare.plain('Main-Tube') == compare.plain('Main Tube')
    assert compare.plain('MAIN TUBE') == compare.plain('maintube')
    assert compare.plain('Weld A Pin-End') != compare.plain('Weld B Pin-End')
    assert compare.plain(None) == ''


def test_a_strangely_spelled_component_still_sorts_into_its_place():
    gap = gap_of(spelled(detail(), 'mainTube', 'main tube'), detail())
    assert [n for n, _p in gap.by_component] == ['Box-End', 'main tube',
                                                 'Pin-End']


# -- both inspectors' words ---------------------------------------------------

def test_a_part_carries_what_both_inspectors_wrote():
    """
    One alone does not say what changed. A part reading 3 on each visit,
    noted "slight crack" then and "crack, 40mm" now, has not moved a grade
    and is not the same part it was.
    """
    gap = gap_of(noted(detail(ariserHardware=3), 'ariserHardware',
                       'Condition 3: crack, 40mm, monitored'),
                 noted(detail(ariserHardware=3), 'ariserHardware',
                       'Condition 3: slight crack at booster line pocket'))
    shift = shift_for('Riser Hardware', gap)
    assert shift.verdict == SAME, 'the grade did not move'
    assert '40mm' in shift.notes
    assert 'booster line pocket' in shift.notes_before


def test_a_part_only_one_inspection_recorded_carries_only_that_note():
    gap = gap_of(detail(killLine=None), detail())
    shift = shift_for('Kill Line', gap)
    assert shift.notes == ''
    assert shift.notes_before != ''


# -- the same parts the inspection form holds ---------------------------------

def test_a_part_nobody_recorded_anything_against_is_still_listed():
    """
    Dropped for one release, and wrong: this panel stands beside the
    inspection form and the two have to hold the same parts. A row present
    in one and missing from the other is a person checking whether they
    misread it.
    """
    gap = gap_of(detail(), detail())
    parts = [s.part for s in gap.shifts]
    assert 'Choke Line' in parts, 'ungraded on both visits, still a part'
    choke = shift_for('Choke Line', gap)
    assert choke.verdict in (SAME, BETTER, WORSE)


def test_welds_and_ndt_are_what_is_left_out():
    """
    Both are graded from scan results rather than from what an inspector
    can see, and a run of Weld A / Weld B / Weld C / NDT was most of the
    height of a joint. Counted, so the panel says how many.
    """
    latest, previous = detail(), detail()
    for envelope in (latest, previous):
        body = envelope.get('data', envelope)
        body = body.get('inspection', body)
        subs = body['components']['mainTube']['subComponents']
        subs['weldA'] = {'name': 'Weld A Pin-End', 'condition': {'id': '2'}}
        subs['weldB'] = {'name': 'Weld B Intermediate',
                         'condition': {'id': None}}
    gap = gap_of(latest, previous)
    assert [s.part for s in gap.shifts if 'Weld' in s.part] == []
    assert [s.part for s in gap.shifts if s.part == 'NDT'] == []
    assert gap.skipped == 3, 'two welds and the NDT row, graded or not'


def test_the_skip_list_is_one_tuple():
    """So putting them back is one line rather than an archaeology dig."""
    assert compare.SKIP_PARTS == ('weld', 'ndt')
    assert compare.is_skipped('Weld C Box-End') is True
    assert compare.is_skipped('weld a') is True
    assert compare.is_skipped('NDT') is True
    assert compare.is_skipped('Riser Hardware') is False
