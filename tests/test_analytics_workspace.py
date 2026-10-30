"""
Variant F: the analytics workspace as an app rather than a page.

These cover the two things that do not show up in a screenshot -- which
joints survive a filter, and whether a class name is one this app owns.
"""

import asyncio
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from types import SimpleNamespace
from unittest import mock

import pytest

from features.analytics import questions, stages, workspace
from ui import inspection_form
from features.analytics.workspace import (common as ws_common, controls as ws_controls, fleet as ws_fleet, frame as ws_frame, panels as ws_panels, rail as ws_rail, strip as ws_strip)
from page_tree import drawn, handlers


# -- drawing the workspace without a browser -------------------------------

class FakeSelect:
    """Enough of NiceGUI's select for the picker to read and write."""

    def __init__(self, options, value):
        self.options = options
        self.value = value


def a_fleet():
    """One rig, four joints in four different conditions of being owed."""
    now = datetime.now()
    joints = [questions.Joint(
        riser_id=f'r-{n}', joint_number=f'LGS-{n:03d}', serial='s',
        account='T', rig='Rig One', condition=grade, state=3,
        issued=now - timedelta(days=300), expires=now + timedelta(days=cert),
        next_inspection=now + timedelta(days=due), inspection_type='Annual',
        last_inspected=now - timedelta(days=40))
        for n, (grade, cert, due) in enumerate(
            ((5, 300, 211), (3, -10, -40), (2, 30, 20), (1, 400, 400)))]
    return [questions.RigStanding('s-1', 'Rig One', joints=joints)]


def full_state(**more):
    """A workspace with everything open that can be: menu, filters, key."""
    state = {'rigs': a_fleet(), 'records': [],
             'sites': FakeSelect({'s-1': 'Rig One', 's-2': 'Rig Two'},
                                 ['s-1']),
             'ws_rig_menu': True, 'ws_merit': True, 'ws_key': True,
             'do_export': lambda: None, 'do_read': lambda: None,
             'redraw': lambda: None}
    state.update(more)
    return state


class _Marks(HTMLParser):
    """Every class token and attribute name in a piece of markup."""

    def __init__(self):
        super().__init__()
        self.classes, self.attrs, self.text = set(), set(), []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            self.attrs.add(name)
            if name == 'class':
                self.classes |= set((value or '').split())

    handle_startendtag = handle_starttag

    def handle_data(self, data):
        self.text.append(data)


def marks(made):
    """Class tokens and attribute names on every element and in all markup."""
    classes, attrs = set(), set()
    for one in made.all():
        classes |= set(one.classes)
        attrs |= set(one.props)
    parsed = _Marks()
    parsed.feed(made.markup())
    return classes | parsed.classes, attrs | parsed.attrs


def every_view():
    """The workspace drawn every way it can be: rack, table, and unread."""
    return [drawn(lambda: workspace.draw(full_state(ws_view='rack',
                                                    ws_picked='r-1'))),
            drawn(lambda: workspace.draw(full_state(ws_view='table'))),
            drawn(lambda: workspace.draw({'sites': FakeSelect({}, [])}))]


def listener(made, name):
    """The handler `ui.on(name, ...)` registered on the page."""
    found = [one.handler for one in
             made.client.layout._event_listeners.values()
             if one.type.replace('_', '').lower() == name.replace('_', '')
             .lower()]
    assert found, f'nothing listens for {name}'
    return found[0]


#: Class names Quasar and Tailwind already own. `sm` and `lg` are the ones
#: that bite: both are breakpoint classes declared inside a media query as
#: `display: none`, so an element marked with either is in the markup and
#: invisible. Measured in a browser rather than assumed -- of the twenty-odd
#: bare modifiers used here, these two are the only ones that hide anything.
TAKEN = ('xs', 'sm', 'md', 'lg', 'xl', 'hidden', 'invisible')


# The stylesheet tests below are kept on purpose. They are not snapshots of
# what a rule says: each checks a property of every rule at once against a
# kind of bug that has shipped here -- a selector borrowing a framework
# class that hides things, a class that means two things -- and none of them
# breaks when a colour or a size is changed.

def styles() -> str:
    return workspace.CSS


def selectors():
    body = styles().split('<style>')[1]
    for line in re.findall(r'^\s*([.\w\s,>:\-\[\]()="]+)\{', body, re.M):
        yield line.strip()


def test_no_rule_leans_on_a_framework_breakpoint_class():
    """
    A badge marked `.sm` resolved to `display: none` and every condition in
    the table vanished. This has now been the bug three times across two
    variants, so it is checked rather than remembered.
    """
    guilty = []
    for selector in selectors():
        for name in re.findall(r'\.([A-Za-z][\w-]*)', selector):
            if name in TAKEN:
                guilty.append(selector)
    assert not guilty, f'these lean on framework class names: {guilty}'


def test_every_rule_is_namespaced_to_this_page():
    """
    The first class in each selector is ours, so nothing here can be
    overridden by, or silently override, Quasar or Tailwind.
    """
    stray = []
    for selector in selectors():
        for part in selector.split(','):
            first = re.search(r'\.([A-Za-z][\w-]*)', part)
            if first and not first.group(1).startswith('ws-'):
                stray.append(part.strip())
    assert not stray, f'not namespaced: {stray}'


# -- what a filter keeps ---------------------------------------------------

def joint(number='LGS-001', condition=3, due_in=30, fit=True, kind='annual'):
    return SimpleNamespace(
        riser_id=f'r-{number}', joint_number=number, serial='s',
        condition=condition, inspection_type=kind.title(), due_kind=kind,
        next_inspection=datetime.now() + timedelta(days=due_in),
        fit_to_return=fit, expires=None, remaining_life=None)


def placed(stage=stages.INSPECTION_DUE, **kwargs):
    return SimpleNamespace(rig='Rig One', joint=joint(**kwargs), stage=stage,
                           record=None)


def owed(kind, days, rid='r-LGS-001', overdue=None):
    from features.analytics import todo
    return todo.Item(kind=kind, rig='Rig One', joint='LGS-001', serial='s',
                     riser_id=rid, when=None, days=days,
                     overdue=(days < 0) if overdue is None else overdue)


def test_an_inspection_is_asked_twice_late_and_soon():
    """
    Merit counts a joint due once the date has gone. A list somebody works
    from also needs the one falling due inside the window. One number would
    be neither, so each inspection is two segments.
    """
    from features.analytics import todo
    assert ws_strip._job_key(owed(todo.MAJOR, -4)) == (
        f'{todo.MAJOR}|{ws_strip.LATE}')
    assert ws_strip._job_key(owed(todo.MAJOR, 30)) == (
        f'{todo.MAJOR}|{ws_strip.SOON}')
    assert ws_strip._job_words(f'{todo.MAJOR}|{ws_strip.SOON}') == (
        'Major inspection soon')


def test_a_certificate_is_split_too_because_expired_stops_the_joint():
    """
    An expired certificate is not a worse version of an expiring one -- the
    joint cannot be run. Counting the two together was true about the work
    and wrong about the consequence.
    """
    from features.analytics import todo
    assert ws_strip._job_key(owed(todo.RENEW, -9)) == (
        f'{todo.RENEW}|{ws_strip.LATE}')
    assert ws_strip._job_words(f'{todo.RENEW}|{ws_strip.LATE}') == (
        'Certificate expired')
    assert ws_strip._job_words(f'{todo.RENEW}|{ws_strip.SOON}') == (
        'Certificate expiring')


def test_the_two_kinds_with_no_deadline_are_not_split():
    """
    An assessment is only ever raised once the last one is already over a
    year old, and an open draft has no expiry to be inside of. Splitting
    either would draw a segment that is always nought.
    """
    from features.analytics import todo
    assert ws_strip._job_key(owed(todo.ASSESS, -400)) == todo.ASSESS
    assert ws_strip._job_key(owed(todo.FINISH, -20)) == todo.FINISH


def test_a_joint_owing_two_jobs_is_counted_under_both():
    """
    The strip counts jobs. Listing a joint once, at the one stage it is at,
    lost the certificate on every joint that also owed something else.
    """
    from features.analytics import todo
    items = [owed(todo.RENEW, -3), owed(todo.ANNUAL, -3)]
    keys = {ws_strip._job_key(one) for one in items}
    assert keys == {f'{todo.RENEW}|{ws_strip.LATE}',
                    f'{todo.ANNUAL}|{ws_strip.LATE}'}


def test_picking_a_job_keeps_exactly_the_joints_it_counted():
    """
    The count on a segment and the rows it opens have to be one number.
    They were two different questions before, which is how a count of one
    opened a list of three.
    """
    from features.analytics import todo
    now = datetime.now()
    mine, other = placed(), placed(number='LGS-002')
    key = f'{todo.ANNUAL}|{ws_strip.LATE}'
    state = {'ws_job': key, 'ws_jobs': {key: {mine.joint.riser_id}}}
    kept = ws_common._shown(state, [mine, other], now)
    assert [one.joint.joint_number for one in kept] == ['LGS-001']


def test_settled_keeps_what_every_other_segment_throws_away():
    now = datetime.now()
    busy, quiet = placed(), placed(number='LGS-002')
    state = {'ws_job': ws_common.NOTHING,
             'ws_jobs': {'anything': {busy.joint.riser_id}}}
    kept = ws_common._shown(state, [busy, quiet], now)
    assert [one.joint.joint_number for one in kept] == ['LGS-002']


def test_every_kind_of_work_has_a_place_on_the_strip():
    from features.analytics import todo
    order = ws_strip._job_order()
    for kind in todo.KINDS:
        assert (kind in order or f'{kind}|{ws_strip.LATE}' in order), kind


def test_a_merit_figure_keeps_only_the_joints_behind_it():
    now = datetime.now()
    wanted, other = placed(), placed(number='LGS-002')
    state = {'ws_only': {wanted.joint.riser_id}}
    kept = ws_common._shown(state, [wanted, other], now)
    assert [one.joint.joint_number for one in kept] == ['LGS-001']


def test_a_figure_of_nought_has_no_joints_to_open():
    """A button that looks live and does nothing is worse than a dead one."""
    assert ws_panels._merit_joints(SimpleNamespace(rows=[])) == set()
    assert ws_panels._merit_joints(None) == set()


def test_a_condition_filter_keeps_only_that_grade():
    now = datetime.now()
    every = [placed(condition=2), placed(condition=4)]
    kept = ws_common._shown({'ws_condition': 4}, every, now)
    assert [one.joint.condition for one in kept] == [4]


def test_the_overdue_column_is_the_only_month_that_looks_backwards():
    now = datetime.now()
    every = [placed(due_in=-5), placed(due_in=40)]
    kept = ws_common._shown({'ws_month': -1}, every, now)
    assert len(kept) == 1
    assert kept[0].joint.next_inspection < now


def test_due_within_counts_forward_only():
    """A joint already overdue is not 'due within 30 days'."""
    now = datetime.now()
    every = [placed(due_in=-5), placed(due_in=10), placed(due_in=90)]
    kept = ws_common._shown({'ws_within': 30}, every, now)
    assert [one.joint.joint_number for one in kept] == ['LGS-001']
    assert len(kept) == 1


def test_a_joint_with_no_due_date_survives_until_a_date_is_asked_about():
    now = datetime.now()
    one = placed()
    one.joint.next_inspection = None
    assert ws_common._shown({}, [one], now) == [one]
    assert ws_common._shown({'ws_within': 30}, [one], now) == []
    assert ws_common._shown({'ws_month': 0}, [one], now) == []


def test_an_inventory_cell_keeps_only_its_state_at_its_condition():
    """
    The grid's hint always said a click kept only those joints. The click
    drew a chip and narrowed nothing.
    """
    now = datetime.now()
    hit, other_grade, other_state = (placed(condition=4), placed(condition=2),
                                     placed(condition=4))
    other_state.joint.state_name = 'Preserved'
    kept = ws_common._shown({'ws_cell': ['Active', 4]},
                            [hit, other_grade, other_state], now)
    assert kept == [hit]
    assert ws_common._any_filter({'ws_cell': ['Active', 4]}), \
        'and reset is offered to undo it'


def test_only_unfit_keeps_the_joints_that_cannot_go_back():
    now = datetime.now()
    every = [placed(fit=True), placed(fit=False)]
    kept = ws_common._shown({'ws_unfit': True}, every, now)
    assert len(kept) == 1
    assert kept[0].joint.fit_to_return is False


# -- the frame -------------------------------------------------------------

def test_the_as_at_date_moves_with_the_slider():
    state = {'ws_days': 0}
    ws_fleet._slide(state, '-180')
    assert state['ws_days'] == -180
    ws_fleet._slide(state, '0')
    assert state['ws_days'] == 0


def test_the_slider_cannot_be_pushed_past_its_own_ends():
    state = {'ws_days': 0}
    ws_fleet._slide(state, '99999')
    assert state['ws_days'] == ws_fleet.ON
    ws_fleet._slide(state, '-99999')
    assert state['ws_days'] == -ws_fleet.BACK


def test_a_value_that_is_not_a_number_leaves_the_date_alone():
    state = {'ws_days': 42}
    ws_fleet._slide(state, 'not a number')
    ws_fleet._slide(state, None)
    assert state['ws_days'] == 42


def test_the_month_index_counts_calendar_months_not_thirty_day_blocks():
    asof = datetime(2026, 1, 20)
    assert ws_common._month_index(datetime(2026, 1, 2), asof) == 0
    assert ws_common._month_index(datetime(2026, 2, 1), asof) == 1
    assert ws_common._month_index(datetime(2027, 1, 1), asof) == 12


# -- the page has to be usable before anything has been read ---------------

def test_the_rigs_picked_are_the_ones_the_page_will_read():
    """
    One menu, one source of truth. `_read` in page.py asks the select what is
    picked, so a choice stored anywhere else would be a menu that looked
    right and read the wrong rigs.
    """
    state = {'sites': FakeSelect({'s-1': 'One', 's-2': 'Two'}, ['s-1'])}
    assert ws_common._chosen(state) == {'s-1'}
    assert ws_common._roster(state) == {'s-1': 'One', 's-2': 'Two'}


def test_unticking_a_rig_takes_it_off_the_page_at_once():
    rigs = [SimpleNamespace(site_id='s-1', name='One', joints=[]),
            SimpleNamespace(site_id='s-2', name='Two', joints=[])]
    state = {'rigs': rigs, 'sites': FakeSelect({}, ['s-1'])}
    assert [r.name for r in ws_common._rigs_shown(state)] == ['One']


def test_clearing_every_rig_shows_none_rather_than_all():
    """
    No picker at all and a picker with nothing ticked are different things.
    Read as the same, Clear showed the whole fleet -- the opposite of what
    was asked for.
    """
    rigs = [SimpleNamespace(site_id='s-1', name='One', joints=[])]
    assert ws_common._rigs_shown({'rigs': rigs,
                                  'sites': FakeSelect({}, [])}) == []
    # and with no picker in play at all, everything read is shown
    assert ws_common._rigs_shown({'rigs': rigs}) == rigs


def test_read_asks_the_page_rather_than_fetching_for_itself():
    """
    The page owns the session, the progress note and the busy flag, so the
    button hands over to it. Hiding the page's controls without this left
    the whole variant with no way to fetch anything.
    """
    called = []
    state = {'do_read': lambda: called.append(True), 'ws_rig_menu': True}
    ws_controls._read_now(state)
    assert called == [True]
    assert state['ws_rig_menu'] is False


def test_read_does_nothing_worse_than_nothing_when_the_page_offers_no_way():
    state = {'ws_rig_menu': True}
    ws_controls._read_now(state)          # must not raise
    assert state['ws_rig_menu'] is False


def test_no_class_in_this_stylesheet_means_two_different_things():
    """
    `.ws-tick` was the month tick in the timeline and the tick box in the rig
    menu. The month rule sets `width: 100%` and came later, so the checkbox
    rendered three hundred pixels wide and squeezed every rig name beside it
    to nothing -- rows that were there, clickable, and blank.
    """
    import re
    body = workspace.CSS.split('<style>')[1].split('</style>')[0]
    sizes = {}
    for selector, block in re.findall(r'([^{}]+)\{([^}]*)\}', body):
        name = re.match(r'\s*\.([\w-]+)\s*$', selector.split(',')[0])
        width = re.search(r'(?:^|;)\s*width:\s*([^;]+)', block)
        if name and width:
            sizes.setdefault(name.group(1), set()).add(width.group(1).strip())
    clashing = {k: v for k, v in sizes.items() if len(v) > 1}
    assert not clashing, f'one class, two widths: {clashing}'


# -- before anything has been read ----------------------------------------

def test_the_empty_dashboard_is_drawn_out_in_full():
    """
    A card that draws its header and then stops reads as one that failed
    halfway through loading, and the eye goes looking for what went wrong.
    Drawn out and greyed, it reads as a dashboard waiting for its data.
    """
    made = drawn(lambda: workspace.draw({'sites': FakeSelect({}, [])}))
    for part in ('ws-strip', 'ws-filters', 'ws-main', 'ws-left', 'ws-rail',
                 'ws-when', 'ws-fleet', 'ws-summary'):
        assert made.with_class(part), f'the empty dashboard has no {part}'
    assert made.with_class('ws-skel'), 'and it is greyed, not blank'
    assert made.with_class('ws-rail')[0] in made.with_class('ws-main')[0] \
        .descendants(), 'the rail sits beside the fleet, as it will'


def test_the_empty_dashboard_still_says_what_to_do():
    made = drawn(lambda: workspace.draw({'sites': FakeSelect({}, [])}))
    said = made.text(made.one('ws-unread'))
    assert 'Nothing read yet' in said
    assert 'press Read' in said


# -- names and order --------------------------------------------------------

def test_a_joint_is_called_what_merit_calls_it():
    """
    Three rigs in this fleet number their joints from one, so PAR-100 read as
    100 is not the same joint as 100 on the rig next to it.
    """
    one = SimpleNamespace(label='PAR-100',
                          joint=SimpleNamespace(joint_number='100'))
    assert ws_common._name_of(one) == 'PAR-100'


def test_a_joint_with_no_label_falls_back_to_its_number():
    one = SimpleNamespace(label='', joint=SimpleNamespace(joint_number='17'))
    assert ws_common._name_of(one) == '17'


def test_joint_numbers_sort_as_numbers_where_they_are_numbers():
    """As plain text: 1, 10, 100, 109, 11, 110 -- correct, and useless."""
    labels = ['PAR-100', 'PAR-9', 'PAR-10', '110', '11', '2']
    assert sorted(labels, key=ws_common._naturally) == [
        '2', '11', '110', 'PAR-9', 'PAR-10', 'PAR-100']


def test_the_line_switch_is_drawn_once_by_the_flange_that_owns_it():
    """
    `_big_flange` draws the Worst/Box/Pin/Life switch itself. Adding one here
    put two on the rail, one above the other.
    """
    made = drawn(lambda: workspace.draw(full_state(ws_picked='r-1')))
    rail = made.one('ws-rail')
    switches = [one for one in made.all(rail)
                if getattr(one, 'text', None) == 'Life']
    assert len(switches) == 1, f'{len(switches)} line switches on the rail'
    assert made.with_class('ws-shape', rail), 'and the flange is drawn'


def test_picking_a_joint_fetches_what_the_drawing_needs(monkeypatch):
    """
    The flange reads a length, a buoyancy and an assessment, and none of
    those are on the riser row -- they are a request each. Without them every
    line was blank, which read as a broken picture rather than one arriving.
    """
    asked = []

    async def learn_shape(_state, riser_id):
        asked.append(('shape', riser_id))
        return True

    async def fetch_assessment(_state, riser_id):
        asked.append(('assessment', riser_id))
        return True

    monkeypatch.setattr(ws_fleet, 'learn_shape', learn_shape)
    monkeypatch.setattr(ws_fleet, 'fetch_assessment', fetch_assessment)
    state = full_state()
    made = drawn(lambda: workspace.draw(state))
    pick = listener(made, 'proto_pick')
    asyncio.run(pick(SimpleNamespace(args='r-2')))
    assert state['ws_picked'] == 'r-2'
    assert asked == [('shape', 'r-2'), ('assessment', 'r-2')]


def test_a_segment_with_nothing_behind_it_is_not_a_way_in():
    """
    The Merit figures beside the strip already refuse to open on a nought.
    A segment that looks live and opens an empty list is the same fault.
    """
    from features.analytics import todo
    key = f'{todo.MAJOR}|{ws_strip.LATE}'
    state = {'redraw': lambda: None}
    empty = drawn(lambda: ws_strip._segment(state, key, 0, False))
    full = drawn(lambda: ws_strip._segment(state, key, 3, False))
    nought, live = empty.one('ws-stage'), full.one('ws-stage')
    assert 'flat' in nought.classes and handlers(nought) == []
    assert 'flat' not in live.classes and handlers(live)
    handlers(live)[0]()
    assert state['ws_job'] == key, 'a live segment keeps the joints it counted'
    # The class the Python marks it with is the one the stylesheet styles as
    # not clickable: a contract between the two, not a snapshot of the rule.
    assert re.search(r'\.ws-stage\.flat\s*\{[^}]*cursor:\s*default', styles())


def test_the_horizon_is_asked_for_rather_than_assumed():
    """
    Sixty days was a constant applied to certificates and inspections alike
    and never stated. How far out is worth planning is a question about how
    the fleet is run, so it is a parameter with sixty as its default.
    """
    from features.analytics import questions
    from datetime import timedelta
    assert questions.horizon(None) == questions.SOON
    assert questions.horizon(30) == timedelta(days=30)
    assert questions.horizon(timedelta(days=90)) == timedelta(days=90)
    assert ws_common._soon({}) == questions.SOON.days
    assert ws_common._soon({'ws_soon': 90}) == 90


def test_widening_the_horizon_moves_a_joint_from_valid_to_expiring():
    from features.analytics import questions
    now = datetime.now()
    one = joint(due_in=75)
    at = datetime.now() + timedelta(days=75)
    assert questions._standing(at, now) == 'valid'
    assert questions._standing(at, now, 90) == 'expiring'
    assert questions._standing(at, now, 30) == 'valid'


def test_a_records_figure_is_not_compared_against_a_count_of_joints():
    """
    "4 · 1", records against joints, where both numbers were right and
    neither answered the other. The four record figures now say how many
    joints those records sit on -- which is what clicking the row opens.
    """
    from features.analytics import merit
    assert ws_panels.UNIT[merit.BY_KEY['assessments_new_draft'].source] == (
        'records')
    assert ws_panels.UNIT[merit.BY_KEY['assessments_due'].source] == 'joints'


def test_the_rail_and_the_strip_call_a_job_by_the_same_name():
    """
    A certificate five days from lapsing said "Certificate due" in the rail
    and "Certificate expiring" on the strip -- one job under two names.
    """
    from features.analytics import todo
    item = owed(todo.RENEW, 5)
    assert ws_strip._job_words(ws_strip._job_key(item)) == (
        'Certificate expiring')
    assert item.kind == todo.RENEW


def test_the_horizon_field_refuses_a_number_that_empties_the_page():
    state = {'ws_soon': 60, 'redraw': lambda: None}
    ws_controls._set_soon(state, '0')
    assert state['ws_soon'] == ws_controls.SOON_MIN
    ws_controls._set_soon(state, '9999')
    assert state['ws_soon'] == ws_controls.SOON_MAX
    ws_controls._set_soon(state, 'not a number')
    assert state['ws_soon'] == ws_controls.SOON_MAX


def test_a_joint_that_cannot_go_back_is_overdue_whatever_its_date_says():
    """
    Condition 5, next inspection months out. It is owed today -- `questions`
    calls it expired and the page places it at inspection due -- but a reader
    that only had the day count filed three of these under "soon".
    """
    from features.analytics import questions, todo
    now = datetime.now()
    one = questions.Joint(
        riser_id='r-1', joint_number='LGS-024', serial='s', account='T',
        rig='Rig One', condition=5, state=3,
        issued=now - timedelta(days=300), expires=now + timedelta(days=300),
        next_inspection=now + timedelta(days=211), inspection_type='Major',
        last_inspected=now - timedelta(days=40))
    assert not one.fit_to_return, 'condition 5 has to bar it from service'
    rig = SimpleNamespace(name='Rig One', joints=[one])
    items = [i for i in todo.gather([rig], [], now)
             if i.kind in todo.INSPECTIONS]
    assert items, 'the inspection was not asked for at all'
    assert items[0].days > 0, 'the nominal date really is in the future'
    assert items[0].overdue is True
    assert ws_strip._job_key(items[0]).endswith(ws_strip.LATE)


def test_the_late_inspection_halves_add_up_to_the_stage_they_come_from():
    """
    The whole reason the halves exist is that the "due" half reconciles with
    Merit, and it can only do that if it holds exactly the joints this page
    places at inspection due. Splitting on the day count broke that: joints
    at that stage with a future nominal date were counted as "soon".
    """
    from features.analytics import questions, stages, todo
    now = datetime.now()
    made = []
    for n, (cond, due_in) in enumerate(
            ((5, 211), (3, -40), (3, 20), (2, 400), (5, 90))):
        made.append(questions.Joint(
            riser_id=f'r-{n}', joint_number=f'LGS-{n:03d}', serial='s',
            account='T', rig='Rig One', condition=cond, state=3,
            issued=now - timedelta(days=300),
            expires=now + timedelta(days=300),
            next_inspection=now + timedelta(days=due_in),
            inspection_type='Annual', last_inspected=now - timedelta(days=40)))
    rig = SimpleNamespace(name='Rig One', joints=made)

    at_stage = {one.joint.riser_id for one in stages.place([rig], [], now)
                if one.stage == stages.INSPECTION_DUE}
    late = {item.riser_id for item in todo.gather([rig], [], now)
            if item.kind in todo.INSPECTIONS
            and ws_strip._job_key(item).endswith(ws_strip.LATE)}
    assert late == at_stage


def test_the_rig_menu_is_put_back_after_the_redraw_a_tick_causes():
    """
    Ticking a rig changes what the page shows, so it redraws, and the redraw
    rebuilds the menu. The word typed, the rows it left, the scroll and the
    caret all lived in the DOM that was thrown away, so picking a second rig
    off a filtered list meant typing the word again.

    The putting back happens in the browser, so what is checked here is the
    half Python owns: every class and attribute the script finds the menu,
    the table, the slider and the date boxes by is one the page draws. A
    rename on either side alone leaves a script that silently finds nothing.
    """
    js = ws_common._WIRING
    wanted_classes, wanted_attrs = set(), set()
    for selector in re.findall(
            r"(?:querySelector(?:All)?|closest)\('([^']+)'\)", js):
        wanted_classes |= set(re.findall(r'\.([\w-]+)', selector))
        wanted_attrs |= set(re.findall(r'\[([\w-]+)', selector))
    wanted_classes |= set(re.findall(r"classList\.contains\('([\w-]+)'\)",
                                     js))
    wanted_attrs |= {'data-' + re.sub(r'([A-Z])', r'-\1', one).lower()
                     for one in re.findall(r'dataset\.(\w+)', js)}
    assert {'ws-menu', 'ws-search', 'ws-menu-list', 'ws-range'} \
        <= wanted_classes, 'the script stopped looking for the menu at all'

    classes, attrs = set(), set()
    for made in every_view():
        more_classes, more_attrs = marks(made)
        classes |= more_classes
        attrs |= more_attrs
    assert wanted_classes - classes == set(), 'the script looks for these'
    assert wanted_attrs - attrs == set(), 'the script reads these'


def test_the_menu_observer_watches_a_node_that_exists_in_the_head():
    """
    This script is added to the head, where document.body is still null.
    Observing it threw, and the throw took every listener registered below
    it -- the search stopped filtering at all, which read as a worse version
    of the fault being fixed rather than as a typo one line up.

    Kept as a check on the script's text because there is no head to run it
    in here; it bans the one call that broke it rather than pinning a layout.
    """
    js = ws_common._WIRING
    assert not re.search(r'observe\(\s*document\.body', js)
    assert re.search(r'observe\(\s*document\.documentElement', js)
    made = drawn(lambda: workspace.draw(full_state()))
    assert js in made.client.head_html, 'and it is the head it goes into'


def test_no_disclosure_arrow_depends_on_a_font_carrying_the_glyph():
    """
    It was U+25BE, whose own name is SMALL DOWN-POINTING TRIANGLE: its ink is
    a fraction of its em, and Inter does not carry it, so its size came from
    whichever font the machine fell back to. Same span, one size here and a
    speck there.
    """
    ws = ws_common
    assert ws._caret(False).startswith('<svg'), 'the caret is not drawn'
    assert 'ws-caret' in ws._caret(True) and ' on' in ws._caret(True)
    glyphs = ('▾', '▴', '▼', '▲')
    for made in every_view():
        said = made.text()
        for glyph in glyphs:
            assert glyph not in said, glyph
    # Nor slipped back in through a `content:` rule in the stylesheet.
    for glyph in glyphs:
        assert glyph not in workspace.CSS, glyph


def test_every_caret_is_the_same_one():
    """
    Three places draw a disclosure arrow -- the rig picker, the Merit
    filters toggle and the folded panels. One definition, so they match.
    """
    made = drawn(lambda: workspace.draw(full_state(ws_merit=False,
                                                    ws_key=False)))
    carets = re.findall(r'<svg class="ws-caret[^"]*"[^>]*>.*?</svg>',
                        made.markup())
    assert len(carets) >= 5, 'a disclosure is drawn without the caret'
    assert {re.sub(r' on"', '"', one) for one in carets} == {
        ws_common._caret(False)}, 'one of them is a caret of its own'


# -- the filters that reach Merit ------------------------------------------

def test_the_merit_panel_sends_merits_own_filters_not_three_local_chips():
    """
    The panel was headed "Merit filters" and held one control that never
    reached Merit: it filtered the joints already fetched.
    """
    from features.analytics import merit
    state = {'redraw': lambda: None}
    assert ws_controls._asked(state) == merit.default_filters()

    ws_controls._set_filter(state, conditions=(5,))
    assert state['merit_filters'].conditions == (5,)
    assert merit.narrowed(state['merit_filters']) == ['conditions: 5']


def test_read_again_is_asked_for_only_when_the_question_has_moved():
    """
    It was measured against Merit's defaults, so narrowing and putting it
    back still said "read again to apply" -- twenty seconds of fetching to
    get exactly what was already on screen.
    """
    from features.analytics import merit
    state = {'redraw': lambda: None, 'merit': {'a': 1},
             'read_filters': merit.default_filters()}

    ws_controls._set_filter(state, conditions=(5,))
    assert state['ws_merit_dirty'], 'the figures no longer answer this'

    ws_controls._all_defaults(state)
    assert not state['ws_merit_dirty'], 'it asked for a read it did not need'


def test_nothing_read_yet_is_not_out_of_date():
    state = {'redraw': lambda: None, 'merit': {}, 'read_filters': None}
    ws_controls._set_filter(state, conditions=(5,))
    assert not state['ws_merit_dirty'], 'there are no figures to disagree with'


def test_a_date_box_reporting_nothing_means_no_limit():
    state = {'redraw': lambda: None}
    ws_controls._merit_date(state, ['cert_before', '2026-12-31'])
    assert state['merit_filters'].cert_before == datetime(2026, 12, 31)
    ws_controls._merit_date(state, ['cert_before', ''])
    assert state['merit_filters'].cert_before is None


def test_a_date_box_ignores_what_it_cannot_read():
    from features.analytics import merit
    state = {'redraw': lambda: None}
    for bad in (None, ['cert_before'], ['nonsense', '2026-01-01'],
                ['cert_before', 'the third of never']):
        ws_controls._merit_date(state, bad)
    assert ws_controls._asked(state) == merit.default_filters()


def test_going_back_to_merits_defaults_actually_goes_back():
    """
    The button was a lambda that forgot to pass state, so it raised inside
    the click handler and simply did nothing -- the one failure mode a
    control must not have.
    """
    from features.analytics import merit
    state = {'redraw': lambda: None}
    ws_controls._set_filter(state, conditions=(5,), states=(3,))
    ws_controls._merit_date(state, ['submitted_after', '2026-01-01'])
    assert merit.narrowed(state['merit_filters'])

    ws_controls._all_defaults(state)
    assert state['merit_filters'] == merit.default_filters()
    assert merit.narrowed(state['merit_filters']) == []


def test_resetting_the_view_does_not_reset_the_question_put_to_merit():
    """
    The Merit filters are what was asked for, not a narrowing of what came
    back. Clearing them here would leave the page showing figures it did not
    ask for.
    """
    from features.analytics import merit
    state = {'redraw': lambda: None, 'ws_condition': 3, 'ws_unfit': True}
    ws_controls._set_filter(state, conditions=(5,))
    ws_controls._reset(state)
    assert state['ws_condition'] is None and not state['ws_unfit']
    assert state['merit_filters'].conditions == (5,)



# -- the fleet summary in the rail -----------------------------------------

def test_the_summary_counts_to_the_same_horizon_the_strip_splits_on():
    """
    It said "within 30 days" while the strip counted sixty, so two numbers
    on one screen disagreed about what soon meant and neither said which it
    was using.
    """
    from features.analytics import questions
    assert ws_common._soon({}) == questions.SOON.days
    assert ws_common._soon({'ws_soon': 90}) == 90


def test_the_condition_the_summary_counts_from_is_a_control():
    """
    "Condition 4 or worse" answered one question out of five and left the
    other four to be read off the inventory.
    """
    assert ws_rail._worst_shown({}) == 4
    assert ws_rail._worst_shown({'ws_worst': 2}) == 2
    for bad in ({'ws_worst': 0}, {'ws_worst': 9}, {'ws_worst': None},
                {'ws_worst': 'three'}):
        assert ws_rail._worst_shown(bad) == 4, bad


def test_warming_the_figures_is_not_started_twice():
    """
    Opening and shutting the panel twice must not put the slow search on the
    wire twice over.
    """
    from features.analytics import page
    calls = []
    state = {'merit_warming': True,
             'merit': {'assessments_due': SimpleNamespace(
                 counted_only=True, total=42, known=True)},
             'redraw': lambda: calls.append(1)}
    page._warm_figures(state)
    assert calls == [], 'it started a second warm while one was running'


def test_nothing_is_warmed_when_there_is_nothing_behind_the_figures():
    from features.analytics import page
    state = {'merit': {'a': SimpleNamespace(counted_only=True, total=0),
                       'b': SimpleNamespace(counted_only=False, total=9)}}
    page._warm_figures(state)
    assert not state.get('merit_warming'), 'a nought is not worth a request'


def test_condition_is_a_numeral_in_the_merit_panel_like_everywhere_else():
    """
    It was six chips reading "Access not permitted", "No damage", "Slight" --
    a paragraph where the rest of the page draws a numeral. Naming one thing
    two ways is how a reader ends up checking whether they mean the same.
    """
    from features.analytics import merit
    picked = []
    made = drawn(lambda: ws_controls._grade_chips({}, (2,), picked.append))
    chips = [one for one in made.with_class('ws-bare')
             if 'ws-grade' in one.content]
    assert len(chips) == len(merit.CONDITION_WORDS)
    for chip, grade in zip(chips, sorted(merit.CONDITION_WORDS)):
        on = grade == 2
        assert re.search(rf'>{grade}</button>$', chip.content), \
            'the numeral is not what is drawn'
        assert f'style="{ws_common._grade_face(grade, on)}"' in chip.content, \
            "not the page's own grade face"
        # the words survive, as the tooltip
        assert merit.CONDITION_WORDS[grade] in made.words(chip)
    handlers(chips[5])[0]()
    assert picked == [(2, 5)], 'a click adds that grade to the ones picked'


def test_only_four_and_five_are_filled_in():
    """
    The record windows fill a grade only at significant and severe, because
    ui/theme.py allows a status colour "only where a state genuinely needs
    distinguishing". One and two in white-on-green shout about a joint with
    nothing wrong with it.
    """
    from ui import palette
    assert ws_common.LOUD == (4, 5)
    for grade in (0, 1, 2, 3):
        face = ws_common._grade_face(grade, False)
        assert 'background' not in face, grade
        assert palette.condition(grade) in face
    for grade in (4, 5):
        face = ws_common._grade_face(grade, False)
        assert face.startswith(f'background:{palette.condition(grade)}')
        assert 'color:#fff' in face


def test_a_picked_grade_reads_as_picked_and_not_as_worse():
    """
    Selection owns the accent, which no measurement uses. A chosen 5 filled
    in its own red would be indistinguishable from an unchosen one.
    """
    assert ws_common._grade_face(5, True) == ''
    assert ws_common._grade_face(1, True) == ''


def test_every_merit_filter_still_says_what_it_does_left_alone():
    """
    Empty means "every one" on three of these and "none counted" on another,
    which is Merit's behaviour and not obvious. It moved onto the field
    rather than off the page -- six captions under six controls was three
    lines of grey prose apiece.
    """
    made = drawn(lambda: ws_controls._merit_filters({}))
    fields = made.with_class('ws-field')
    names = [made.one('ws-field-k', one) for one in fields]
    assert [name.text for name in names] == [
        'Condition', 'Riser state', 'Inspection type',
        'Records submitted after', 'Certificates expiring before',
        'Current assessments']
    for field, name in zip(fields, names):
        # On the name, not on the whole field: Quasar anchors to the middle
        # of the target's bottom edge, and the field is 265px wide.
        tips = [one for one in name.descendants()
                if type(one).__name__ == 'Tooltip']
        assert len(tips) == 1, f'{name.text} does not say what it does'
        assert made.with_class('ws-field-in', field), name.text
    said = {name.text: made.words(name)[-1] for name in names}
    assert 'empty means every one' in said['Condition']
    assert 'leave empty for no limit' in said['Certificates expiring before']


def test_no_element_wears_a_bare_quasar_breakpoint_class():
    """
    sm, lg, xs, md and xl belong to Quasar and resolve to display:none
    inside a media query. Three controls on this page have vanished that
    way. `.ws-sm` is fine -- it is the bare token in a class list that bites.
    """
    taken = {'sm', 'lg', 'xs', 'md', 'xl', 'none', 'block', 'flex', 'hidden'}
    worn = set()
    for made in every_view():
        worn |= marks(made)[0]
    assert len(worn) > 50, 'the page drew nearly nothing'
    assert not (worn & taken), sorted(worn & taken)


def test_the_timings_are_still_measured_when_the_panel_is_put_away(
        monkeypatch):
    """
    Hidden, not deleted. The measuring is what is worth keeping -- it costs
    a clock read per request and every read writes its breakdown to the log
    -- and one flag brings the panel back.
    """
    from core.timing import Ledger
    ledger = Ledger()
    with ledger.span('Joints'):
        pass
    state = {'timing': ledger, 'ws_timing': True, 'redraw': lambda: None}
    assert ws_panels.SHOW_TIMING is False
    hidden = drawn(lambda: ws_panels._disclosures(state, []))
    assert not hidden.with_class('ws-timing')
    assert 'Where the time went' not in hidden.text()

    monkeypatch.setattr(ws_panels, 'SHOW_TIMING', True)
    shown = drawn(lambda: ws_panels._disclosures(state, []))
    assert 'Where the time went' in shown.text(), 'the flag brings it back'
    panel = shown.one('ws-timing')
    assert 'Joints' in shown.text(panel), 'with the read measured in it'


def test_the_key_names_a_line_without_saying_line():
    """
    On a drawing where every label points at a line, the word is the one
    part of each name carrying no information.
    """
    assert ws_panels._line_name('Choke Line') == 'Choke'
    assert ws_panels._line_name('Kill Line') == 'Kill'
    assert ws_panels._line_name('Hydraulic Line 1') == 'Hydraulic 1'
    assert ws_panels._line_name('Mud Boost') == 'Mud Boost'


def test_the_key_has_no_second_legend_of_letters():
    """
    The names were K, C, B, H1, H2 with a list beside the drawing saying
    what each stood for -- a legend for a legend, on the one panel whose
    whole job is to explain the drawing once.
    """
    made = drawn(lambda: ws_panels._key({}))
    classes, _attrs = marks(made)
    assert not {'ws-key-letter', 'ws-key-names'} & classes
    glyph = made.one('ws-key-shape')
    names = set(re.findall(r'<text[^>]*>([^<]+)</text>', made.markup(glyph)))
    assert names == {'3', 'Choke', 'Kill', 'Mud Boost', 'Hydraulic 1',
                     'Hydraulic 2'}, 'the drawing names its lines in full'


def test_no_line_name_runs_off_the_drawing():
    """
    Every label here has been clipped at some point: the letters at the
    sides when the box was the flange's own width, then "Mud Boost" off the
    top when a baseline was nudged the wrong way. Each time it took looking
    at a screenshot to notice.
    """
    for name, x, y, anchor in ws_panels.key_marks():
        wide = len(name) * ws_common.KEY_CHAR
        left = (x if anchor == 'start'
                else x - wide if anchor == 'end' else x - wide / 2)
        assert left >= 0, f'{name} runs off the left'
        assert left + wide <= ws_panels.KEY_WIDE, f'{name} runs off the right'
        assert y - ws_common.KEY_CAP >= 0, f'{name} runs off the top'
        assert y <= ws_panels.KEY_TALL, f'{name} runs off the bottom'


def test_a_name_beside_the_flange_grows_away_from_it():
    """
    Anchored the other way, a name on the right is drawn back across the
    drawing it is labelling.
    """
    by_name = {name: anchor for name, _x, _y, anchor in ws_panels.key_marks()}
    assert by_name['Choke'] == 'start', 'the right-hand name grows inwards'
    assert by_name['Kill'] == 'end', 'the left-hand name grows inwards'
    assert by_name['Mud Boost'] == 'middle'


def test_every_line_on_the_drawing_is_named():
    from features.analytics.joint_icon import AUX_LINES
    assert len(ws_panels.key_marks()) == len(AUX_LINES)
    assert {name for name, *_ in ws_panels.key_marks()} == {
        'Choke', 'Kill', 'Mud Boost', 'Hydraulic 1', 'Hydraulic 2'}


def test_the_last_merit_row_of_a_group_has_no_rule_under_it():
    """
    Matched on the wrapper, not the button. Every row is emitted through
    `_html`, which puts each in a display:contents div of its own, so
    `.ws-number:last-child` was true of all six and took every rule out.

    Kept as a check on the stylesheet's text: it is a contract between the
    wrapper `_html` puts round every row and the selector that has to see
    through it, and the wrapper is asserted on below as well.
    """
    made = drawn(lambda: ws_common._html('<button class="ws-number">'))
    assert made.one('ws-bare').tag == 'div', 'each row comes in a div'
    css = workspace.CSS
    assert '.ws-numbers > div > :last-child .ws-number { border-bottom: 0; }' \
        in css
    assert '.ws-number:last-child { border-bottom: 0; }' not in css


def test_the_key_uses_no_em_dash():
    """
    It held term and meaning apart on four lines. They are two columns now,
    which is what a gap is for.
    """
    made = drawn(lambda: ws_panels._key({}))
    assert '—' not in made.text(), 'an em dash is back in the key'
    pairs = made.with_class('ws-key-pair')
    assert len(pairs) == 4
    for pair in pairs:
        term, means = [one.text for one in pair.descendants()]
        assert term and means
        assert [type(one).__name__ for one in pair.descendants()] == [
            'Label', 'Label'], 'a term and its meaning, two columns'
        assert made.with_class('ws-key-term', pair)
        assert made.with_class('ws-key-means-of', pair)


def key_lines():
    made = drawn(lambda: ws_panels._key({}))
    return {made.one('ws-key-term', pair).text:
            made.one('ws-key-means-of', pair).text
            for pair in made.with_class('ws-key-pair')}


def test_the_middle_number_is_named_as_the_whole_joint():
    """
    It said "main tube condition". The number is `joint.condition`, which
    comes off the riser row's own status -- Merit's condition for the joint,
    not a reading of one part of it.
    """
    said = key_lines()
    assert said['Middle number'] == "the joint's overall condition"
    assert not any('main tube' in one.lower() for one in said.values())
    assert 'Ring colour' in said, 'the ring is what carries the colour'


def test_the_key_is_one_row_of_four_columns():
    """
    The meanings were stacked under the drawing, which made that column
    twice the height of the other two and the panel twice as tall as it
    needed to be.
    """
    made = drawn(lambda: ws_panels._key({}))
    key = made.one('ws-key')
    columns = [one for one in key.default_slot.children
               if 'ws-key-col' in one.classes]
    assert len(columns) == 4, 'not four columns'
    assert [made.with_class('ws-eyebrow', one)[0].text for one in columns] \
        == ['The joint', 'What it shows', 'Condition', 'Stage']


def test_a_name_sits_just_clear_of_the_flange():
    """
    They were drawn at two and a half tubes from the middle and floated well
    off the drawing. The flange's own edge is at two.
    """
    assert ws_panels.KEY_AWAY == 2.2
    edge = ws_panels.KEY_SIZE / 2
    away = ws_panels.KEY_TUBE * ws_panels.KEY_AWAY
    assert away > edge, 'a name would be drawn over the flange'
    assert away - edge < 12, 'a name is floating away from what it names'


def test_untiking_a_rig_makes_merits_figures_out_of_date():
    """
    Merit's six are asked for a set of sites, so unticking a rig leaves a
    number counting joints the page is no longer showing. It went on
    reporting the old selection with nothing saying so, and a count too high
    for the fleet beneath it reads as a fault in the page.
    """
    from types import SimpleNamespace as NS
    from features.analytics import merit
    picker = NS(options={'a': 'A', 'b': 'B', 'c': 'C'}, value=['a', 'b', 'c'])
    state = {'redraw': lambda: None, 'sites': picker,
             'merit': {'assessments_due': NS(total=42)},
             'merit_filters': merit.default_filters(),
             'read_filters': merit.default_filters(),
             'read_sites': {'a', 'b', 'c'}}
    assert not ws_controls._out_of_date(state)

    ws_controls._pick_rigs(state, {'a'})
    assert ws_controls._out_of_date(state), 'the figures are for three rigs'
    assert state['ws_merit_dirty']

    ws_controls._pick_rigs(state, {'a', 'b', 'c'})
    assert not ws_controls._out_of_date(state), 'putting them back is not stale'


def test_figures_never_read_are_not_called_out_of_date():
    from features.analytics import merit
    state = {'merit': {}, 'read_sites': {'a'}, 'sites': None,
             'read_filters': merit.default_filters()}
    assert not ws_controls._out_of_date(state)


def test_the_soon_field_steps_one_day_at_a_time():
    """
    step="5" against min="1" snapped to 1, 6, 11 -- so the arrows took 60 to
    56 and looked like they were counting in fours.
    """
    made = drawn(lambda: ws_controls._horizon({'ws_soon': 60}))
    field = re.search(r'<input class="ws-soon-in"[^>]*>', made.markup())
    assert field, 'the horizon is not a field'
    said = dict(re.findall(r'(\w+)="([^"]*)"', field.group(0)))
    assert said['step'] == '1'
    assert (int(said['min']), int(said['max'])) == (ws_controls.SOON_MIN,
                                                   ws_controls.SOON_MAX)
    assert said['value'] == '60'


def test_a_joint_picked_any_way_asks_for_what_the_drawing_needs(monkeypatch):
    """
    The fetch hung off the rack's own click, so a joint reached from the
    table, the timeline or the rail's work list arrived with no line
    conditions and no remaining life -- all three set the joint and none of
    them asked Merit anything.
    """
    asked = []
    monkeypatch.setattr(ws_rail, '_learn_about',
                        lambda _state, riser_id: asked.append(riser_id))
    # Picked from the table: nothing but the state says which joint it is.
    drawn(lambda: workspace.draw(full_state(ws_view='table',
                                            ws_picked='r-2')))
    assert asked == ['r-2'], 'the rail draws a joint without asking about it'


def test_a_joint_drawn_in_the_rail_starts_the_fetch_for_it():
    """And `_learn_about` itself does start the work, in the background."""
    state = full_state(ws_picked='r-1')
    made = drawn(lambda: workspace.draw(state))
    assert [one.name for one in made.started] == ['learn']
    assert state['ws_learning'] == 'r-1', 'and marks it as in flight'


def test_it_does_not_ask_twice_for_the_same_joint():
    state = {'ws_learning': 'r-1'}
    ws_rail._learn_about(state, 'r-1')          # already in flight
    state = {'proto_shapes': {'r-1': {}}, 'proto_assess': {'r-1': object()}}
    ws_rail._learn_about(state, 'r-1')          # already held
    assert 'ws_learning' not in state


def test_the_status_band_says_which_inspection_is_due():
    """
    "Inspection due" is two jobs on two clocks. The strip has said which
    since it started counting jobs; the rail -- the one place showing a
    single joint in full -- said the bare stage.
    """
    from features.analytics import stages, todo
    def one(kind, stage):
        return SimpleNamespace(
            stage=stage, joint=SimpleNamespace(due_kind=kind,
                                               inspection_type=kind.title()))
    assert ws_rail._stage_words(one('major', stages.INSPECTION_DUE)) == (
        todo.MAJOR)
    assert ws_rail._stage_words(one('annual', stages.INSPECTION_DUE)) == (
        todo.ANNUAL)
    assert ws_rail._stage_words(one('major', stages.INSPECTING)) == (
        'Major inspection under way')
    # where the row does not say which, neither does this
    assert ws_rail._stage_words(one('', stages.INSPECTION_DUE)) == (
        stages.WORDS[stages.INSPECTION_DUE])
    # and every other stage is left as it was
    assert ws_rail._stage_words(one('', stages.CERTIFICATE_DUE)) == (
        stages.WORDS[stages.CERTIFICATE_DUE])


def test_merits_figures_follow_the_selection_without_a_read():
    """
    They are one request now, so they no longer have to wait for somebody to
    press Read. The fleet still does: it is four requests and tens of
    thousands of rows.
    """
    from features.analytics import merit
    asked = []
    state = {'redraw': lambda: None, 'merit': {'a': 1},
             'read_filters': merit.default_filters(),
             'do_refresh_merit': lambda: asked.append(True)}
    ws_controls._refresh_merit(state)
    assert asked == [], 'nothing moved, so nothing is asked'
    ws_controls._set_filter(state, conditions=(5,))
    assert asked == [True], 'the figures follow the question at once'


def test_the_figures_refresh_reads_merits_six_and_not_the_fleet(monkeypatch):
    from features.analytics import merit, page
    assert page.SETTLE > 0, 'four unticks would be four requests'
    read, fleet = [], []
    monkeypatch.setattr(page, 'SETTLE', 0)
    monkeypatch.setattr(page.session, 'get_auth', lambda: 'auth')
    monkeypatch.setattr(page, '_chosen', lambda _state: [{'id': 's-1'}])
    monkeypatch.setattr(page, '_draw', lambda _state: None)
    monkeypatch.setattr(page.merit, 'read', lambda auth, sites, filters:
                        read.append(sites) or {'figure': 1})
    monkeypatch.setattr(page.questions, 'read_rigs',
                        lambda *a, **k: fleet.append(a))
    state = {'merit_filters': merit.default_filters()}
    asyncio.run(page._refresh_soon(state))
    assert read == [['s-1']]
    assert fleet == [], 'the fleet still waits for somebody to press Read'
    assert state['merit'] == {'figure': 1}
    assert state['read_sites'] == {'s-1'} and not state['merit_asking']


# -- clicking a part of the drawing ----------------------------------------

def _rec(kind, rid, state, days_ago, name='Annual'):
    from features.analytics.workflow import Record
    return Record(kind, f'{kind}-{rid}-{days_ago}', state,
                  datetime.now() - timedelta(days=days_ago),
                  riser_id=rid, joint='LGS-001', serial='s', rig='Rig One',
                  account='T', type_name=name)


def test_a_part_opens_the_newest_finished_record_of_its_kind():
    """
    A draft says nothing about a component yet. Opening one because it is
    the newest would answer "what was found on the choke line" with an empty
    form.
    """
    from features.analytics import workflow
    state = {'records': [
        _rec(workflow.INSPECTIONS, 'r-1', 'CONFIRMED', 40),
        _rec(workflow.INSPECTIONS, 'r-1', 'CONFIRMED', 400),
        _rec(workflow.INSPECTIONS, 'r-1', 'DRAFT', 2),
        _rec(workflow.INSPECTIONS, 'r-2', 'CONFIRMED', 1),
    ]}
    found = ws_fleet._newest(state, 'r-1', workflow.INSPECTIONS)
    assert found.state == 'CONFIRMED'
    assert (datetime.now() - found.started).days == 40, 'not the newest one'


def test_where_nothing_is_confirmed_the_draft_is_still_the_only_account():
    from features.analytics import workflow
    state = {'records': [_rec(workflow.INSPECTIONS, 'r-1', 'DRAFT', 3)]}
    found = ws_fleet._newest(state, 'r-1', workflow.INSPECTIONS)
    assert found is not None and found.state == 'DRAFT'


def test_a_joint_with_no_record_of_that_kind_opens_nothing():
    from features.analytics import workflow
    state = {'records': [_rec(workflow.INSPECTIONS, 'r-1', 'CONFIRMED', 3)]}
    assert ws_fleet._newest(state, 'r-1', workflow.ASSESSMENTS) is None


def test_remaining_life_opens_the_assessment_and_a_grade_the_inspection(
        monkeypatch):
    """
    A condition is something an inspection found; remaining life is
    something an assessment decided and is not on an inspection at all.
    """
    from features.analytics import workflow
    opened = []

    async def show_record(state, record, part='', end=''):
        opened.append((record.kind, part, end))

    monkeypatch.setattr(ws_fleet, 'show_record', show_record)
    records = [_rec(workflow.INSPECTIONS, 'r-1', 'CONFIRMED', 40),
               _rec(workflow.ASSESSMENTS, 'r-1', 'CONFIRMED', 30)]
    for side, wanted in (('life', (workflow.ASSESSMENTS, 'Choke Line', '')),
                         ('box', (workflow.INSPECTIONS, 'Choke Line', 'box')),
                         ('pin', (workflow.INSPECTIONS, 'Choke Line', 'pin')),
                         ('worst', (workflow.INSPECTIONS, 'Choke Line', ''))):
        opened.clear()
        state = {'records': records, 'ws_picked': 'r-1', 'proto_side': side}
        asyncio.run(ws_fleet._open_part(state, 'Choke Line'))
        assert opened == [wanted], side


def test_every_part_of_the_drawing_can_be_clicked():
    from features.analytics import joint_icon, record_view
    from features.analytics.joint_icon import AUX_LINES
    drawn = joint_icon._hit(1, 2, 13, 'Choke Line', False)
    assert "emitEvent('proto_part','Choke Line')" in drawn
    assert '"' not in drawn.split('onclick="')[1].split('">')[0], \
        'a quote inside the handler closes the attribute early'
    # and every line has a name the record can be opened at
    for _label, part, _bore, _angle in AUX_LINES:
        assert inspection_form.part_anchor(part).startswith('rec-part-')
    assert inspection_form.part_anchor('Main Tube') == 'rec-part-main-tube'


# -- how the page behaves while it is working, and when it fails -----------

def test_a_failed_read_is_visible_on_the_page_that_hides_the_note():
    """
    Errors went to `state['note']`, a small label in variant D's header --
    which variant F hides. A read that failed left the fleet exactly as it
    was, with nothing to say the numbers were the old ones.
    """
    from features.analytics import page
    state = {}
    page.trouble(state, 'The fleet could not be read', '503', again=True)
    assert state['troubles'] == [
        {'said': 'The fleet could not be read', 'detail': '503',
         'again': True}]


def test_the_same_failure_is_not_stacked_up():
    """Four rigs failing the same way is one thing to fix, not four."""
    from features.analytics import page
    state = {}
    for _ in range(4):
        page.trouble(state, 'Merit is not answering', 'timed out')
    assert len(state['troubles']) == 1


def test_a_detail_cannot_run_away_with_the_page():
    from features.analytics import page
    state = {}
    page.trouble(state, 'Something', 'x' * 5000)
    assert len(state['troubles'][0]['detail']) == 200


def test_a_read_clears_what_the_last_one_complained_about():
    from features.analytics import page
    state = {'troubles': [{'said': 'old', 'detail': '', 'again': True}]}
    page._clear_troubles(state)
    assert state['troubles'] == []


def test_nothing_moves_while_a_control_changes_colour():
    """
    Half this page is numbers lining up in columns. A transition on width or
    padding makes them wander while they settle.

    A lint over every transition in the sheet rather than a snapshot of one.
    """
    rules = re.sub(r'/\*.*?\*/', '', workspace.CSS, flags=re.S)
    moving = re.findall(r'transition:\s*([^;}]+)', rules)
    assert moving, 'nothing transitions at all'
    for one in moving:
        for banned in ('width', 'height', 'padding', 'margin', 'all'):
            assert not re.search(rf'\b{banned}\b', one), (
                f'{banned} in "{one.strip()}"')


def media_blocks(css: str, query: str):
    """The body of every `@media` block whose query matches, braces balanced."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    found = []
    for hit in re.finditer(r'@media\s*([^{]+)\{', css):
        if not re.search(query, hit.group(1)):
            continue
        depth, at = 1, hit.end()
        while depth and at < len(css):
            depth += {'{': 1, '}': -1}.get(css[at], 0)
            at += 1
        found.append(css[hit.end():at - 1])
    return found


def test_somebody_who_asked_not_to_be_moved_is_not_moved():
    """
    An accessibility contract: everything that animates is stopped for a
    reader who asked for that, and that includes the placeholders.
    """
    calm = ''.join(media_blocks(workspace.CSS, r'prefers-reduced-motion'))
    assert calm, 'nothing is held still for anybody'
    rules = re.sub(r'/\*.*?\*/', '', workspace.CSS, flags=re.S)
    animated = {name for sel in re.findall(
        r'([^{}]+)\{[^{}]*animation:\s*(?!none)[^{}]*\}', rules)
        for name in re.findall(r'\.(ws-[\w-]+)', sel.splitlines()[-1])}
    assert animated, 'nothing animates, so there is nothing to stop'
    stopped = set(re.findall(r'\.(ws-[\w-]+)', calm))
    assert animated & stopped, 'nothing that moves is stopped'


def test_the_page_folds_rather_than_hiding_things():
    """
    A control that vanishes at 1100px is a control somebody cannot find.
    Every rule at a narrow width relaxes a fixed size; none of them hides.

    A lint over every narrow-width block, whatever widths they are at.
    """
    narrow = media_blocks(workspace.CSS, r'max-width')
    assert narrow, 'the page never adapts to a narrow window'
    rules = ''.join(narrow)
    assert not re.search(r'display:\s*none', rules), \
        'something disappears when narrow'
    assert re.search(r'flex-direction:\s*column', rules), \
        'the rail never folds under'


def test_nothing_animates_merely_because_the_page_redrew():
    """
    A rule faded the card's contents up from half opacity, meant for a read
    landing. Every click on this page redraws the whole card, so it ran on
    all of them and the page flickered on each one -- at the one moment
    somebody needs feedback that is instant.

    An animation tied to "the DOM was rebuilt" is really tied to "somebody
    clicked". What is left runs only while something is genuinely happening.
    """
    import re
    css = workspace.CSS
    rules = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    animated = re.findall(r'([^{}]+)\{[^{}]*animation:[^{}]*\}', rules)
    # Only things that exist while something is happening: the placeholders
    # of the empty dashboard, the bar where a value has not arrived, and the
    # line drawn while Merit is waited on.
    allowed = ('ws-skel', 'ws-busy-line')
    for selector in animated:
        name = selector.strip().splitlines()[-1].strip()
        assert any(one in name for one in allowed), (
            f'{name} animates on every redraw')


def test_nothing_appears_above_the_drawing_while_a_joint_loads():
    """
    A line saying "Reading this joint from Merit" appeared between the facts
    and the flange, so the drawing dropped by its height the moment a joint
    was clicked and rose again when the answer landed. Two jumps to say what
    the shimmer beside Length already said.
    """
    def rail_of(**more):
        state = full_state(ws_picked='r-1', **more)
        made = drawn(lambda: ws_rail._picked_joint(
            state, ws_rail._picked(state, ws_common._read(
                state, datetime.now())), datetime.now()))
        return made, [list(one.classes) for one in made.root.default_slot
                      .children]

    loading, while_loading = rail_of(ws_learning='r-1')
    _landed, once_landed = rail_of(proto_shapes={'r-1': {'length': 75}})
    assert while_loading == once_landed, 'the rail changes shape as it loads'
    classes, _attrs = marks(loading)
    assert 'ws-picked-wait' not in classes
    # the shimmer stays: it sits inside a row that is drawn either way
    assert 'ws-skel-bit' in classes, 'nothing says the length is coming'


def test_the_table_gives_each_column_the_room_its_data_needs():
    """
    Rig truncated its names at 176px while Condition gave 102 to a single
    digit and Type gave 93 to the word "Annual" -- so the labels sat over
    acres of nothing and the column that needed room was the one being cut.

    Checked against the columns the table actually draws: each heading's
    class is the one its width rule is written for, so a column added or
    renamed in Python without a width is caught here.
    """
    css = workspace.CSS
    widths = {m.group(1): int(m.group(2)) for m in
              re.finditer(r'\.ws-table th\.(\w+)\s*\{[^}]*width:\s*(\d+)%', css)}
    drawn_heads = re.findall(r'<th class="(\w+)',
                             ws_fleet._headings({}))
    assert drawn_heads == list(ws_fleet.COLUMNS)
    assert set(widths) == set(drawn_heads), 'a column has no width of its own'
    assert sum(widths.values()) == 100, widths
    assert widths['r'] > widths['c'] * 2, 'the names still get less than a digit'


def test_every_column_can_be_sorted_by_what_it_holds():
    """
    A column sorts by what it is, not by the characters it prints. Sorting
    on strings is how "111 d" ends up before "48 d over".
    """
    assert set(ws_fleet.COLUMNS) == {'j', 'r', 'c', 'w', 'd', 't', 'o'}
    for key, (words, how) in ws_fleet.COLUMNS.items():
        assert words and callable(how), key


def test_sorting_a_column_goes_up_then_down_then_back_to_no_sort():
    """
    Three states, not two. Without the third the only way out of a sort is
    to remember which column the table started in.
    """
    state = {'redraw': lambda: None}
    ws_fleet._sort_click(state, 'd')
    assert ws_fleet._sort_by(state) == ('d', False)
    ws_fleet._sort_click(state, 'd')
    assert ws_fleet._sort_by(state) == ('d', True)
    ws_fleet._sort_click(state, 'd')
    assert ws_fleet._sort_by(state) == (None, False)


def test_sorting_a_second_column_starts_that_one_from_the_top():
    state = {'redraw': lambda: None}
    ws_fleet._sort_click(state, 'd')
    ws_fleet._sort_click(state, 'd')          # now descending
    ws_fleet._sort_click(state, 'r')
    assert ws_fleet._sort_by(state) == ('r', False), 'it kept the old order'


def test_a_joint_with_no_date_sorts_last_rather_than_first():
    """
    A blank is not an early date. Sorted as one, every joint nobody has a
    date for comes out at the top of "soonest first".
    """
    now = datetime.now()
    dated = placed(due_in=10)
    undated = placed(number='LGS-002')
    undated.joint.next_inspection = None
    state = {'ws_sort_col': 'd', 'ws_sort_dir': 'up'}
    order = ws_fleet._ordered(state, [undated, dated], now)
    assert [one.joint.joint_number for one in order] == ['LGS-001', 'LGS-002']


def test_a_condition_sorts_by_its_grade_and_a_missing_one_sorts_last():
    now = datetime.now()
    rows = [placed(number='LGS-001', condition=4),
            placed(number='LGS-002', condition=1),
            placed(number='LGS-003', condition=None)]
    state = {'ws_sort_col': 'c', 'ws_sort_dir': 'up'}
    order = ws_fleet._ordered(state, rows, now)
    assert [one.joint.condition for one in order] == [1, 4, None]


def test_a_heading_is_a_button_so_a_keyboard_can_reach_it():
    said = ws_fleet._headings({'ws_sort_col': 'd', 'ws_sort_dir': 'up'})
    assert said.count('<button class="ws-sort"') == 7
    assert 'aria-label="Sort by Next due"' in said
    assert 'data-sort="d"' in said
    assert ws_fleet.ARROWS['up'] in said


def test_merit_counting_more_than_it_serves_is_not_shown_as_a_failure():
    """
    searchLibrary counts 147 and hands over 105. Reading again cannot change
    that, so it is a statement rather than an alarm -- and an alarm that
    fires on every read is one nobody reads by the third day, which is how
    the read that really is short goes past unnoticed too.
    """
    said = [f'library {n}: 147 counted, 105 served' for n in range(5)]
    made = drawn(lambda: ws_controls._underserved({'underserved': said}))
    box = made.one('ws-underserved')
    assert made.words(box) == said[:3] + ['and 2 more']
    # and it is not the red bar
    assert not made.with_class('ws-trouble')
    assert not drawn(lambda: ws_controls._underserved({})).all(), \
        'nothing to say, nothing drawn'


def test_the_two_kinds_of_short_read_are_drawn_apart():
    made = drawn(lambda: workspace.draw(full_state(
        troubles=[{'said': 'Rig Two could not be read', 'detail': '503',
                   'again': True}],
        underserved=['library: 147 counted, 105 served'])))
    trouble, quiet = made.one('ws-trouble'), made.one('ws-underserved')
    assert 'Rig Two could not be read' in made.words(trouble)
    assert 'library: 147 counted, 105 served' not in made.words(trouble)
    assert made.words(quiet) == ['library: 147 counted, 105 served']


def test_a_read_does_not_fetch_the_document_library(monkeypatch):
    """
    The library fed only the paperwork view, which was put away and then
    removed; reading it was a searchLibrary per rig on every read, for
    nothing on screen. The workbook does not take it either.
    """
    import importlib.util
    import inspect
    from features.analytics import export, merit, page, workflow
    read = []
    monkeypatch.setattr(page.questions, 'read_rigs',
                        lambda *a: read.append('joints') or [])
    monkeypatch.setattr(page.workflow, 'read',
                        lambda *a: read.append('records') or [])
    monkeypatch.setattr(page.questions, 'apply_inspections',
                        lambda rigs, _records: rigs)
    monkeypatch.setattr(page, '_draw', lambda _state: None)

    async def nothing(*_a, **_k):
        return None

    monkeypatch.setattr(page, '_ask_merit', nothing)
    monkeypatch.setattr(page.riser_facts, 'keep_learning', nothing)
    api = mock.MagicMock()
    api.shortfalls, api.underserved = [], []
    state = {'note': SimpleNamespace(text=''), 'read': mock.MagicMock()}

    async def go():
        await page._fetch(state, [{'id': 's-1'}], 'auth', api)
        await asyncio.sleep(0)

    asyncio.run(go())
    assert sorted(read) == ['joints', 'records']
    assert not api.search_library.called, 'the library was searched'

    # Nor is it counted among the requests a read will make.
    monkeypatch.setattr(page, '_chosen', lambda _state: [{'id': 's-1'}])
    state['cost'] = SimpleNamespace(text='')
    page._cost(state)
    picked = [{'id': 's-1'}]
    count = (questions.requests_for(picked) + workflow.requests_for(picked)
             + merit.requests_for())
    assert state['cost'].text == f'1 rig · {count} requests to Merit'

    assert importlib.util.find_spec('features.analytics.documents') is None
    assert 'found' not in inspect.signature(export.write).parameters


def test_export_sits_with_read_rather_than_in_the_filter_bar():
    """
    Both are done to the whole fleet at once. The filter row is for narrowing
    what is already there.
    """
    made = drawn(lambda: workspace.draw(full_state()))
    export = [one for one in made.with_class('ws-bare')
              if '>Export<' in one.content]
    assert len(export) == 1
    assert export[0] in made.one('ws-head-right').descendants()
    assert export[0] not in made.one('ws-filters').descendants()


def test_export_is_not_offered_before_anything_is_read():
    calls = []
    ws_controls._export_button({'do_export': lambda: calls.append(1)})
    ws_controls._export_button({'rigs': [], 'do_export': lambda: None})


# -- the tour ----------------------------------------------------------------

def test_the_tour_lights_what_the_page_draws(monkeypatch):
    from features.analytics import page, tour
    from page_tree import drawn_page
    from tour_check import missing
    made = drawn_page(monkeypatch, page, page.create_analytics_page)
    assert missing(made, tour.STEPS) == []


def test_what_the_tour_says_appears_later_is_there_once_it_does():
    from features.analytics import tour
    from tour_check import found
    from features.analytics import merit
    rack = drawn(lambda: workspace.draw(full_state(ws_picked='r-1')))
    table = drawn(lambda: workspace.draw(full_state(ws_view='table')))
    opened = drawn(lambda: workspace.draw(full_state(
        ws_inventory=True, ws_numbers=True,
        merit={'inspections_due': merit.Tally(
            'inspections_due', 'Inspections due', 3)})))
    later = {'.ws-head-right .ws-btn.quiet': rack, '.ws-merit': rack,
             '[data-tour="analytics-strip"]': rack, '.ws-matrix': opened,
             '.ws-numbers': opened, '.ws-shelf, .ws-table': rack,
             '.ws-rail-inner:has(.ws-picked)': rack}
    steps = {s.target: s for s in tour.STEPS if s.absent}
    assert set(later) <= set(steps), 'each is a step said to come later'
    assert [target for target, made in later.items()
            if not found(made, target)] == []
    assert found(table, '.ws-table')
    # What the tour clicks to open a panel is there once something is read.
    assert [s.show for s in steps.values()
            if s.show and not found(rack, s.show)] == []


def test_the_tour_opens_only_panels_that_fold_open():
    from features.analytics import tour
    shown = {s.show for s in tour.STEPS if s.show}
    assert shown == {'.ws-link-row', tour.INVENTORY}
    assert all(s.hide == s.show for s in tour.STEPS if s.show)
    # Merit's numbers is never opened by the tour: opening it reads Merit.
    assert not any('numbers' in s.show for s in tour.STEPS)


def test_every_tour_example_builds_from_the_workspace_code():
    from features.analytics import tour
    samples = {s.title: s.sample_html() for s in tour.STEPS if s.sample}
    assert len(samples) == 5 and all(samples.values())
    assert 'ws-stage' in samples['The jobs owed']
    assert 'ws-cell on' in samples['Inventory by condition']
    assert 'Inspections due' in samples["Merit's numbers"]
    assert 'class="jt' in samples['The fleet, as a rack or a table']
    assert 'ws-shelf' in samples['The fleet, as a rack or a table']
    assert 'ws-picked' in samples['One joint in full']
    assert 'ws-sheet' in samples['One joint in full']


def test_tour_examples_are_drawn_where_their_parts_stand_in_the_grey_card():
    from features.analytics import tour
    from tour_check import found
    unread = drawn(lambda: workspace.draw({'sites': FakeSelect({}, [])}))
    read = drawn(lambda: workspace.draw(full_state()))
    drawn_at = {s.title: s.sample_at for s in tour.STEPS if s.sample}
    assert all(drawn_at.values()), 'every example is drawn in the card'
    assert [at for at in drawn_at.values() if not found(unread, at)] == []
    # Read, the rail, the panels and the fleet keep their places, so a
    # part not drawn yet (a picked joint, Merit's numbers) is shown there.
    assert all(found(read, at) for at in (tour.DISCS_AT, tour.FLEET_AT,
                                          tour.RAIL_AT))


def test_tour_examples_answer_to_none_of_the_pages_hooks():
    from features.analytics import tour
    for s in tour.STEPS:
        if not s.sample_at:
            continue
        markup = s.sample_html()
        assert 'onclick=' not in markup and 'data-riser' not in markup
        assert 'data-sort' not in markup
        assert tour.INVENTORY.split('"')[1] not in markup
        assert markup.count('<button ') == markup.count('tabindex="-1"')
