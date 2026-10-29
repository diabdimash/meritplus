"""
Step four: choosing where a joint's scans go, and saying what happened.

The writing itself is tested in test_ndt_sending. What is here is the
choosing: which joints may be offered at all, which inspections may be
offered against them, and what a row says once a run is over.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

from features.ndt import (answer, asides, correcting, filing, gather, match,
                          pieces, style, tofile, tomerit, welds)
from features.ndt.pagestate import Page

def placed(names, riser_id='r-1', number='026'):
    joint = gather.gather(names).joints[0]
    return SimpleNamespace(
        joint=joint, placed=True,
        riser=match.Riser(id=riser_id, number=number, serial='s', rig='Rig'))


WHOLE = [f'AMS-001-{w}.{e}' for w in gather.OWED for e in ('scn', 'csv')]
HALF = ['AMS-002-MW.scn']


def inspection(ident, kind=filing.ADHOC, days_ago=1, riser='r-1'):
    when = datetime.now() - timedelta(days=days_ago)
    return {'id': ident, 'type': {'id': kind}, 'riser': {'id': riser},
            'dateCreated': when.timestamp(),
            'status': {'name': 'CONFIRMED'}}


# -- which joints may be offered -------------------------------------------

def test_every_joint_is_offered_finished_or_not():
    """
    This used to offer only finished joints, which was the tool making a
    judgement that is not its to make: a tube may have gone unscanned because
    it did not need scanning, and the scans that do exist are worth having on
    the record either way.
    """
    state = Page.of(shown=[placed(WHOLE), placed(HALF, number='027')])
    assert [m.joint.id for m in tofile.joints_here(state)] == ['AMS-001',
                                                               'AMS-002']


def test_a_joint_no_rig_claims_is_shown_but_has_nowhere_to_go():
    """
    Shown, because a joint that quietly is not there is a joint nobody knows
    to fix. It still cannot be sent: an inspection belongs to a riser.
    """
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    state = Page.of(shown=[loose], inspections=[inspection('i-1')])
    assert len(tofile.joints_here(state)) == 1
    assert tofile.chosen_for(state, 'AMS-001') is None
    assert tofile.tickable(state) == []
    assert 'not on a chosen rig' in tofile.rows_html(state)


def test_an_unfinished_joint_says_what_it_is_short_of():
    """
    Said on the row, loudly, rather than used to hide it. Somebody filing an
    unfinished joint should know they are doing it, not be stopped.
    """
    state = Page.of(shown=[placed(HALF)], inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    assert '4 lines owed' in html
    assert 'ndt-dot part' in html, 'and marked as unfinished at a glance'
    # It can still be sent.
    assert tofile.tickable(state) == ['AMS-002']


def test_what_is_owed_is_named_when_it_is_one_or_two_lines():
    state = Page.of(shown=[placed(['AMS-002-MW.scn', 'AMS-002-MW.csv',
                                     'AMS-002-BR.scn', 'AMS-002-BR.csv',
                                     'AMS-002-CK.scn', 'AMS-002-CK.csv'])],
                    inspections=[inspection('i-1')])
    assert 'Kill Line owed' in tofile.rows_html(state)


def test_a_finished_joint_says_nothing_about_what_it_owes():
    import re
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    said = re.findall(r'class="ndt-file-owed">([^<]*)<', html)[1]
    assert said == '', 'nothing is owed, so nothing is said'
    assert 'ndt-dot done' in html


def test_tick_all_takes_only_what_could_be_sent():
    """
    Ticking a joint that cannot go would be a count that means nothing. Two
    hundred and twenty-five tick boxes is not a thing to ask somebody to
    click, so the ones that can go are ticked together.
    """
    loose = SimpleNamespace(joint=gather.gather(['ZZZ-9-MW.scn']).joints[0],
                            placed=False, riser=None)
    state = Page.of(shown=[placed(WHOLE), placed(HALF, number='027'), loose],
                    inspections=[inspection('i-1')])
    assert sorted(tofile.tickable(state)) == ['AMS-001', 'AMS-002']


def test_a_joint_filed_this_session_waits_for_its_inspection_to_be_read():
    """
    Unread, what is on the inspection is not known, and the record that was
    read before the filing predates it. The joint is not offered on the
    strength of that.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    filed={'AMS-001': filing.Outcome('AMS-001', 'i-1')})
    assert tofile.tickable(state) == []


# -- which inspections may be offered --------------------------------------

def test_only_this_joints_own_riser():
    """
    An inspection belongs to one riser. Offering a rig's whole list against
    every joint would be offering the wrong answer two hundred times over.
    """
    state = Page.of(shown=[placed(WHOLE, riser_id='r-1')],
                    inspections=[inspection('mine', riser='r-1'),
                                 inspection('theirs', riser='r-2')])
    assert [c.id for c in tofile.suggest(state)['AMS-001']] == ['mine']


def test_an_annual_is_never_offered():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('a', kind=filing.ANNUAL),
                                 inspection('b', kind=filing.MAJOR)])
    assert [c.id for c in tofile.suggest(state)['AMS-001']] == ['b']


def test_the_newest_is_suggested_and_can_be_overridden():
    """
    A suggestion so the common case is one button; shown on the row rather
    than applied silently, so the uncommon case is visible.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('old', days_ago=90),
                                 inspection('new', days_ago=2)])
    assert tofile.chosen_for(state, 'AMS-001') == 'new'
    state.work.pick = {'AMS-001': 'old'}
    assert tofile.chosen_for(state, 'AMS-001') == 'old'


def test_a_joint_with_nowhere_to_go_chooses_nothing():
    state = Page.of(shown=[placed(WHOLE)], inspections=[])
    assert tofile.chosen_for(state, 'AMS-001') is None


# -- what gets sent --------------------------------------------------------

def test_only_what_was_ticked_is_sent():
    """No joint is filed because it looked ready."""
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i')],
                    ticked=set())
    assert tofile.to_send(state) == []
    state.work.ticked = {'AMS-001'}
    assert [m.joint.id for m in tofile.to_send(state)] == ['AMS-001']


def test_a_joint_filed_this_session_is_not_sent_again_unread():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i')],
                    ticked={'AMS-001'},
                    filed={'AMS-001': filing.Outcome('AMS-001', 'i')})
    assert tofile.to_send(state) == []


def test_a_joint_wholly_on_its_inspection_cannot_be_ticked():
    """
    Read, and everything it has is already there. Sending it would put every
    file on the inspection a second time under a second stored name.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1', WHOLE)},
                    ticked={'AMS-001'})
    assert tofile.tickable(state) == []
    assert tofile.to_send(state) == []
    assert 'all on it' in tofile.rows_html(state)


def test_only_what_is_missing_goes_up():
    """
    The case somebody asked for: every scan filed, the girth weld report
    forgotten. Choose the report, tick the joint, send -- and only the
    report goes.
    """
    welded = placed(WHOLE + ['AMS-001-BOX-GW.scn'])
    report_file = 'YARD/Girth Weld Report REV4.xls'
    state = Page.of(shown=[welded],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1', WHOLE + ['AMS-001-BOX-GW.scn'])},
                    filenames=WHOLE + ['AMS-001-BOX-GW.scn', report_file],
                    ticked={'AMS-001'},
                    filed={'AMS-001': filing.Outcome('AMS-001', 'i-1')})
    assert tofile.tickable(state) == ['AMS-001']
    assert [m.joint.id for m in tofile.to_send(state)] == ['AMS-001']
    run = tofile.open_run(state, welded)
    assert run.wanted == [report_file]
    assert '1 to send' in tofile.rows_html(state)


def test_a_joint_with_some_files_missing_sends_only_those():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1', WHOLE[:6])},
                    ticked={'AMS-001'})
    run = tofile.open_run(state, state.shown[0])
    assert run.wanted == WHOLE[6:]
    assert '2 to send' in tofile.rows_html(state)


def test_a_ticked_joint_with_nowhere_to_go_is_not_sent():
    state = Page.of(shown=[placed(WHOLE)], inspections=[], ticked={'AMS-001'})
    assert tofile.to_send(state) == []


def test_a_run_knows_the_files_before_the_browser_sends_them():
    """
    That is what lets the route refuse everything else: it reaches Merit with
    this server's session, so it must not take whatever it is offered.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    run = tofile.open_run(state, tofile.joints_here(state)[0])
    assert run.inspection_id == 'i-1'
    assert len(run.wanted) == 8
    assert run.wants('AMS-001-MW.scn')
    assert not run.wants('/etc/passwd')


# -- the window ------------------------------------------------------------

def test_the_default_window_has_no_floor():
    """
    A campaign can be filed long after it was run. What is wanted is the
    latest inspection that exists, not the ones inside an arbitrary few
    months, so nothing is asked for by date unless somebody types a range.
    """
    assert tofile.window(Page.of()) == (None, None)
    assert tofile.window(Page.of(window='latest')) == (None, None)


def test_a_range_is_read_from_what_was_typed():
    since, until = tofile.window(
        Page.of(window='range', date_from='2026-01-01', date_to='2026-03-31'))
    assert since == datetime(2026, 1, 1)
    assert until == datetime(2026, 3, 31)


def test_a_date_nobody_finished_typing_is_no_date():
    assert tofile.window(Page.of(window='range', date_from='2026-0'))[0] is None
    assert tofile.window(Page.of(window='range', date_to=''))[1] is None


# -- what is waiting for a second person -----------------------------------

def test_only_what_went_up_is_waiting_to_be_confirmed():
    good = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('saved', True)])
    bad = filing.Outcome('AMS-002', 'i-2',
                         steps=[filing.Step('saved', False, 'no')])
    state = Page.of(filed={'AMS-001': good, 'AMS-002': bad})
    assert tofile.awaiting(state) == ['i-1']


def test_two_joints_on_one_inspection_are_confirmed_once():
    a = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('saved', True)])
    b = filing.Outcome('AMS-002', 'i-1', steps=[filing.Step('saved', True)])
    assert tofile.awaiting(Page.of(filed={'a': a, 'b': b})) == ['i-1']


# -- what the rows say -----------------------------------------------------

def test_a_row_says_where_it_is_going_before_anything_is_sent():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1', kind=filing.MAJOR, days_ago=3)])
    html = tofile.rows_html(state)
    assert 'Major' in html
    assert 'data-ndt-tick="AMS-001"' in html


def test_a_row_says_when_there_is_nowhere_for_it_to_go():
    state = Page.of(shown=[placed(WHOLE)], inspections=[])
    assert 'no major or ad hoc inspection' in tofile.rows_html(state)


def test_a_row_says_what_happened_to_it_rather_than_a_count_at_the_end():
    """
    "Eighteen filed" over a campaign somebody has to answer for is not
    something anybody can act on. The one that failed is the row that matters.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    filed={'AMS-001': filing.Outcome(
                     'AMS-001', 'i-1',
                     steps=[filing.Step('saved the inspection', False,
                                        'no permission')])})
    html = tofile.rows_html(state)
    # Merit's own words, on the row rather than only in a tooltip: the first
    # live run put the reason in the server log and nowhere a person looks.
    assert 'no permission' in html
    assert 'ndt-file-said bad' in html


def test_a_filed_row_cannot_be_ticked_again():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    filed={'AMS-001': filing.Outcome('AMS-001', 'i-1')})
    assert 'disabled' in tofile.rows_html(state)


def detail(ident, ndt_files=(), elsewhere=0):
    """A full inspection, as getInspection answers it."""
    comps = {'mainTube': {'subComponents': {'zndt': {
        'attachments': [{'originalFilename': n} for n in ndt_files]}}}}
    if elsewhere:
        comps['box'] = {'subComponents': {'zndt': {
            'attachments': [{'generatedFilename': 'x'}] * elsewhere}}}
    return {'inspection': {'id': ident, 'components': comps}}


def test_nothing_is_known_about_an_inspection_until_it_is_read():
    """
    searchInspections answers with summary rows and no components, so what is
    in an NDT section is not knowable from the search at all. "Nothing in
    NDT" and "nobody has checked" are opposite answers to the question
    somebody asks before sending, and they must not look the same.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    assert 'not checked' in html
    assert 'ndt-file-where unread' in html
    assert tofile.read_yet(state, 'i-1') is False


def test_an_inspection_read_and_empty_says_so():
    """The answer somebody wanted, not the absence of one."""
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1')})
    html = tofile.rows_html(state)
    assert 'NDT empty' in html
    assert 'ndt-file-where empty' in html


def test_an_inspection_read_and_holding_files_says_how_many():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1',
                                          ['AMS-001-MW.scn', 'AMS-001-MW.CSV'])})
    html = tofile.rows_html(state)
    assert '2 files already in NDT' in html
    assert 'ndt-file-where holds' in html


def test_files_elsewhere_on_the_record_are_not_the_same_warning():
    """
    A scan under the box end was put there by somebody working differently
    and is not about to be joined. Worth mentioning, not worth warning about.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1', elsewhere=1)})
    html = tofile.rows_html(state)
    assert '1 elsewhere on it' in html
    assert 'already in NDT' not in html
    assert 'ndt-file-where holds' not in html


def test_the_ticked_joints_nobody_has_checked_are_named():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    ticked={'AMS-001'})
    assert tofile.unchecked(state) == ['i-1']
    state.work.detail = {'i-1': detail('i-1')}
    assert tofile.unchecked(state) == []


def test_the_ticked_joints_headed_somewhere_occupied_are_named():
    """
    So somebody can be told before the run rather than after it. Not blocked:
    a second campaign on one inspection is a real thing, and so is adding the
    export a week after the scan.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    ticked={'AMS-001'},
                    detail={'i-1': detail('i-1', ['old.scn'])})
    assert tofile.already_filed(state) == ['AMS-001']
    state.work.detail = {'i-1': detail('i-1')}
    assert tofile.already_filed(state) == []


def test_what_is_in_there_can_be_named_not_only_counted():
    """
    "Three files already" is a warning; "AMS-001-MW.scn already" says at a
    glance whether this is the same campaign going up twice.
    """
    assert filing.names_here(detail('i-1', ['AMS-001-MW.scn']))         == ['AMS-001-MW.scn']
    assert filing.names_here(detail('i-2')) == []


def test_nothing_to_file_says_why_rather_than_showing_an_empty_list():
    assert 'Nothing read yet' in tofile.rows_html(Page.of(shown=[]))


def test_the_heading_says_where_the_step_has_got_to():
    state = Page.of(shown=[placed(WHOLE)])
    assert tofile.note(state) == '1 joints'
    state.work.filed = {'AMS-001': filing.Outcome('AMS-001', 'i')}
    assert tofile.note(state) == '1 of 1 filed'
    assert tofile.note(Page.of(shown=[])) == 'nothing read yet'


def test_nothing_in_a_joint_number_can_break_the_markup():
    state = Page.of(shown=[placed(WHOLE, number='<script>x</script>')],
                    inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    assert '<script>' not in html
    assert '&lt;script&gt;' in html


def test_one_file_is_one_file():
    state = Page.of(shown=[placed(['AMS-001-MW.scn'])],
                    inspections=[inspection('i-1')])
    assert '1 file<' in tofile.rows_html(state)


# -- which inspection is suggested -----------------------------------------

def test_a_major_is_suggested_over_a_newer_adhoc():
    """
    A major inspection is the fuller record and the one a scan belongs on
    when there is a choice. An ad hoc raised afterwards for something
    unrelated should not take the scans off it just for being more recent.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('adhoc', kind=filing.ADHOC, days_ago=2),
                                 inspection('major', kind=filing.MAJOR,
                                            days_ago=40)])
    assert tofile.chosen_for(state, 'AMS-001') == 'major'


def test_the_latest_major_wins_among_majors():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('old', kind=filing.MAJOR, days_ago=90),
                                 inspection('new', kind=filing.MAJOR,
                                            days_ago=10)])
    assert tofile.chosen_for(state, 'AMS-001') == 'new'


def test_an_adhoc_is_suggested_when_there_is_no_major():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('old', kind=filing.ADHOC, days_ago=90),
                                 inspection('new', kind=filing.ADHOC, days_ago=2)])
    assert tofile.chosen_for(state, 'AMS-001') == 'new'


def test_a_person_still_overrides_the_suggestion():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('major', kind=filing.MAJOR),
                                 inspection('adhoc', kind=filing.ADHOC)],
                    pick={'AMS-001': 'adhoc'})
    assert tofile.chosen_for(state, 'AMS-001') == 'adhoc'


def test_best_of_nothing_is_nothing():
    assert tofile.best_of([]) is None


# -- the heading row -------------------------------------------------------

def test_the_heading_carries_the_box_that_ticks_the_lot():
    """
    It replaced two buttons. A heading with a box in it is where anybody
    looks for select-all, and it names the columns at the same time.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    assert 'data-ndt-tickall' in html
    assert 'ndt-file-row head' in html
    assert html.index('ndt-file-row head') < html.index('data-ndt-tick=')


def test_the_heading_box_is_ticked_when_everything_that_can_go_is():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    ticked={'AMS-001'})
    assert 'data-ndt-tickall checked' in tofile.rows_html(state)
    state.work.ticked = set()
    assert 'data-ndt-tickall checked' not in tofile.rows_html(state)


def test_the_heading_box_is_dead_when_nothing_can_go():
    state = Page.of(shown=[placed(WHOLE)], inspections=[])
    assert 'data-ndt-tickall disabled' in tofile.rows_html(state)


def test_the_heading_alone_is_not_a_list():
    assert 'Nothing read yet' in tofile.rows_html(Page.of(shown=[]))


def test_the_joint_picker_is_a_column_not_a_wall_of_chips():
    """
    Four hundred joint numbers as wrapped chips is near-identical text with
    no edge to run the eye down: the one being looked for is found by reading
    rather than by scanning.
    """
    wall = pieces.picks({'a': 'AMS-001'}, '', 'joint')
    column = pieces.picks({'a': 'AMS-001'}, '', 'joint', rows=True)
    assert 'ndt-picks rows' in column
    assert 'ndt-picks rows' not in wall


def test_the_short_fixed_sets_stay_as_chips():
    """Five lines read better side by side than as five rows."""
    html = pieces.picks(correcting.type_choices(), '', 'line', word=True)
    assert 'ndt-picks rows' not in html


# -- what is still waiting, and what is done with ---------------------------

def test_a_confirmed_inspection_stops_waiting():
    """
    It did not, so the buttons stayed up and pressing one asked Merit to move
    a confirmed inspection to confirmed. Merit answered "Invalid State
    Transition", which was the right answer to a question never worth putting.
    """
    done = filing.Outcome('AMS-001', 'i-1',
                          steps=[filing.Step('saved the inspection', True)])
    state = Page.of(filed={'AMS-001': done})
    assert tofile.awaiting(state) == ['i-1']
    assert tofile.confirmed(state) == []

    done.steps.append(filing.Step('confirmed', True))
    assert tofile.awaiting(state) == []
    assert tofile.confirmed(state) == ['i-1']


def test_two_joints_on_one_confirmed_inspection_count_once():
    a = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('confirmed', True)])
    b = filing.Outcome('AMS-002', 'i-1', steps=[filing.Step('confirmed', True)])
    assert tofile.confirmed(Page.of(filed={'a': a, 'b': b})) == ['i-1']


def test_one_that_failed_to_file_is_neither_waiting_nor_done():
    bad = filing.Outcome('AMS-001', 'i-1',
                         steps=[filing.Step('saved', False, 'no')])
    state = Page.of(filed={'AMS-001': bad})
    assert tofile.awaiting(state) == []
    assert tofile.confirmed(state) == []


# -- reading them without being asked --------------------------------------

def test_every_inspection_a_joint_is_headed_for_is_read_not_just_ticked():
    """
    What is already in an inspection is part of deciding whether to tick it,
    so waiting for the tick means the answer arrives after the decision.
    """
    state = Page.of(shown=[placed(WHOLE), placed(HALF, number='027')],
                    inspections=[inspection('i-1')])
    assert tofile.headed_for(state) == ['i-1']
    assert tofile.still_to_read(state) == ['i-1']
    # No ticking involved.
    assert state.work.ticked == set()


def test_one_inspection_shared_by_two_joints_is_read_once():
    state = Page.of(shown=[placed(WHOLE), placed(HALF, number='027')],
                    inspections=[inspection('i-1')])
    assert len(tofile.headed_for(state)) == 1


def test_a_joint_with_nowhere_to_go_adds_nothing_to_read():
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    assert tofile.headed_for(Page.of(shown=[loose], inspections=[])) == []


def test_once_read_it_is_not_read_again():
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': detail('i-1')})
    assert tofile.headed_for(state) == ['i-1']
    assert tofile.still_to_read(state) == []


def test_one_that_could_not_be_read_is_not_asked_for_for_ever():
    """
    Remembered as read-and-empty rather than left unread, or the background
    loop would come back to it until the tab was closed.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    detail={'i-1': {}})
    assert tofile.still_to_read(state) == []
    assert tofile.read_yet(state, 'i-1') is True


# -- what it costs to draw -------------------------------------------------

def test_the_roster_is_walked_once_a_draw_not_once_a_row():
    """
    `chosen_for` asked `suggest` for the whole map, and every row asked
    `chosen_for`. A hundred and fifteen joints asking a hundred and fifteen
    times each is thirteen thousand passes over the roster: nine seconds to
    draw the filing table, three more for the box in its heading, three more
    to see what still wanted reading, all on the thread answering the
    browser. That was the "trying to reconnect".

    Counted rather than timed, so this cannot pass on a fast machine and fail
    on a slow one.
    """
    from features.ndt import filing as filing_mod
    joints = [placed(WHOLE if n % 2 else HALF, number=f'{n:03d}')
              for n in range(1, 21)]
    for n, one in enumerate(joints):
        one.joint.id = f'AMS-{n:03d}'
        one.riser = match.Riser(id=f'r-{n}', number=f'{n:03d}', serial='s',
                                rig='Rig')
    state = Page.of(shown=joints,
                    inspections=[inspection(f'i-{n}', riser=f'r-{n}')
                                 for n in range(len(joints))])

    calls = []
    real = filing_mod.candidates
    filing_mod.candidates = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
    try:
        tofile.forget_suggestions(state)
        tofile.rows_html(state)
        drawing = len(calls)
        calls.clear()
        tofile.tickable(state)
        tofile.still_to_read(state)
        tofile.already_filed(state)
        after = len(calls)
    finally:
        filing_mod.candidates = real

    # Once per joint for the draw, and nothing at all for the rest of it.
    assert drawing == len(joints), f'{drawing} passes for {len(joints)} joints'
    assert after == 0, 'the rest of a draw reuses what the first one worked out'


def test_new_inspections_are_not_answered_from_the_old_ones():
    state = Page.of(shown=[placed(WHOLE)], inspections=[])
    assert tofile.chosen_for(state, 'AMS-001') is None
    state.work.inspections = [inspection('i-1')]
    tofile.forget_suggestions(state)
    assert tofile.chosen_for(state, 'AMS-001') == 'i-1'


def test_reading_an_inspection_is_not_answered_from_before_it_was_read():
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    assert tofile.rows_html(state).count('not checked') == 1
    state.work.detail = {'i-1': detail('i-1', ['old.scn'])}
    tofile.forget_suggestions(state)
    assert '1 file already in NDT' in tofile.rows_html(state)


def test_the_worked_out_set_notices_when_it_is_out_of_date():
    """
    The explicit clearing is the honest half. This catches the case where
    somebody adds an inspection or reads one and forgets to say so, which
    shows as an answer quietly one step behind rather than as a failure.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[])
    assert tofile.chosen_for(state, 'AMS-001') is None
    state.work.inspections = [inspection('i-1')]        # and nobody says so
    assert tofile.chosen_for(state, 'AMS-001') == 'i-1'
    state.work.detail = {'i-1': detail('i-1', ['old.scn'])}
    assert '1 file already in NDT' in tofile.rows_html(state)


# -- the run, as a whole plan ---------------------------------------------

def test_a_run_opens_a_door_for_every_ticked_joint_at_once():
    """
    All of them up front, so nothing has to reach the browser between joints
    for the run to continue. A run holds paths and no bytes, so a hundred
    open at once is a few hundred bytes.
    """
    from features.ndt import carry
    joints = []
    for n in range(1, 6):
        one = placed(WHOLE, number=f'{n:03d}')
        one.joint.id = f'AMS-{n:03d}'
        one.riser = match.Riser(id='r-1', number=f'{n:03d}', serial='s',
                                rig='Rig')
        joints.append(one)
    state = Page.of(shown=joints,
                    inspections=[inspection('i-1')],
                    ticked={j.joint.id for j in joints})

    opened = [tofile.open_run(state, j) for j in tofile.to_send(state)]
    assert len(opened) == 5
    assert len({r.token for r in opened}) == 5, 'a token each'
    for run in opened:
        assert len(run.wanted) == 8
        assert carry.carrier.get(run.token) is run
        assert not any(isinstance(v, (bytes, bytearray))
                       for v in vars(run).values())


def test_a_joint_that_fails_is_recorded_against_the_joint_it_failed_on():
    """
    The browser has already moved on. The token is what says which joint it
    was, because by then `running` is describing a different one.
    """
    from features.ndt import carry
    run = carry.carrier.open('AMS-007', 'i-1', ['a.scn'])
    got = carry.carrier.get(run.token)
    assert got.joint_id == 'AMS-007'
    assert got.inspection_id == 'i-1'


def test_a_stopped_run_leaves_what_was_not_reached_ticked():
    """
    So sending again carries on from where it stopped rather than starting
    over or skipping what it never tried.
    """
    joints = []
    for n in range(1, 4):
        one = placed(WHOLE, number=f'{n:03d}')
        one.joint.id = f'AMS-{n:03d}'
        one.riser = match.Riser(id='r-1', number=f'{n:03d}', serial='s',
                                rig='Rig')
        joints.append(one)
    state = Page.of(shown=joints,
                    inspections=[inspection('i-1')],
                    ticked={j.joint.id for j in joints},
                    filed={'AMS-001': filing.Outcome('AMS-001', 'i-1',
                                                     steps=[filing.Step('x',
                                                                        True)])})
    # The first went; the other two were never reached and are still ticked.
    assert [m.joint.id for m in tofile.to_send(state)] == ['AMS-002',
                                                           'AMS-003']


def test_every_filing_row_can_be_found_on_its_own():
    """
    Redrawing the filing panel sends fifty-five kilobytes of markup. Doing
    that once per joint put a megabyte down the same socket three uploads
    were saturating, the heartbeat missed, and the browser called the
    connection lost -- which is why it appeared at twenty joints and not at
    five. A finished row is patched in place instead, and this is the handle
    that makes that possible.
    """
    import re
    state = Page.of(shown=[placed(WHOLE), placed(HALF, number='027')],
                    inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    found = re.findall(r'data-ndt-frow="([^"]+)"', html)
    assert found == ['AMS-001', 'AMS-002'], 'one handle per joint, in order'


def test_a_joint_id_with_a_quote_in_it_still_gets_a_handle():
    """
    The ids come off somebody else's disk. The patch walks the attribute
    rather than building a selector around the id, but the handle still has
    to survive being written.
    """
    import re
    one = placed(WHOLE)
    one.joint.id = 'AMS-"001'
    state = Page.of(shown=[one], inspections=[inspection('i-1')])
    html = tofile.rows_html(state)
    assert 'AMS-"001' not in html, 'the raw quote never reaches the markup'
    assert 'AMS-&quot;001' in html
    assert len(re.findall(r'data-ndt-frow="[^"]*"', html)) == 1


# -- the girth weld report, and the end of a row's life --------------------

def test_the_campaigns_girth_weld_report_is_found_by_its_name():
    """
    It has no scan type and no joint in it, so its name is all there is to go
    on. Read loosely, because spaces, underscores and hyphens all read the
    same and the rest of the name is a client, a rig and a revision.
    """
    from features.ndt import naming
    for one in ('HMH-NOB-VIK-Girth Weld Report REV4.xls',
                'YARD/GW/Girth_Weld_Report_rev2.pdf',
                'GIRTHWELD REPORT.xlsx', 'gw-report-final.docx'):
        assert naming.is_weld_report(one), one
    for one in ('AMS-001-MW.scn', 'notes.txt', 'weld report.xls'):
        assert not naming.is_weld_report(one), one


def test_the_report_goes_on_every_joint_that_has_a_weld():
    """
    One file for the whole campaign and evidence for every weld in it, so a
    joint's welds are not fully evidenced without it.
    """
    report = 'P/YARD/HMH-Girth Weld Report REV4.xls'
    welded = placed(WHOLE + ['AMS-001-BOX-GW.scn'])
    state = Page.of(shown=[welded],
                    filenames=WHOLE + [report],
                    inspections=[inspection('i-1')])
    assert tofile.weld_reports(state) == [report]
    ready = filing.to_file(welded.joint, 'i-1', tofile.weld_reports(state))
    assert report in [p for p, _n in ready.files]


def test_a_joint_with_no_weld_does_not_get_it():
    """It has nothing for the report to be about."""
    report = 'P/YARD/HMH-Girth Weld Report REV4.xls'
    bare = placed(WHOLE)
    ready = filing.to_file(bare.joint, 'i-1', [report])
    assert report not in [p for p, _n in ready.files]
    assert ready.count == 8, 'its own eight and nothing else'


def test_the_report_is_named_rather_than_called_unreadable():
    """
    It used to sit in "set aside" reading "not a scan or a data export",
    which is true and unhelpful: it is a known thing with a job to do.
    """
    from features.ndt import naming
    said = naming.read('P/HMH-Girth Weld Report REV4.xls')
    assert 'girth weld report' in said.trouble
    assert 'every joint that has a weld' in said.trouble


def test_a_confirmed_row_says_confirmed_rather_than_waiting():
    """
    It said "filed, waiting to be confirmed" after it had been, which is the
    one thing somebody looks at the list to find out.
    """
    import re
    done = filing.Outcome('AMS-001', 'i-1',
                          steps=[filing.Step('saved the inspection', True)])
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    filed={'AMS-001': done})

    def status(html):
        return re.findall(r'class="(ndt-file-said[^"]*)"[^>]*>([^<]*)<',
                          html)[1]

    assert status(tofile.rows_html(state)) == ('ndt-file-said ok',
                                               'filed, waiting to be confirmed')
    done.steps.append(filing.Step('confirmed', True))
    assert status(tofile.rows_html(state)) == ('ndt-file-said done',
                                               'confirmed')


# -- and where somebody can see it -----------------------------------------

def slot_note(reports, welded, joints):
    return welds.weld_note([gather.Aside(r, 'girth weld report')
                            for r in reports], welded, joints)


def test_the_slot_says_how_many_joints_it_goes_on():
    """
    It is the one file in the drop that is filed more than once, so how many
    times is the thing worth saying on the head of its own slot.
    """
    assert slot_note(['Girth Weld Report.xls'], 14, 18) == 'on 14 of 18 joints'


def test_the_slot_says_when_it_would_go_nowhere():
    """
    A report with no welded joint to go on is worth knowing before a campaign
    is filed, not after. "on 0 of 12 joints" is a number, not an answer.
    """
    assert slot_note(['Girth Weld Report.xls'], 0, 12) == 'no joint has a weld'


def test_the_slot_says_when_it_is_empty():
    assert slot_note([], 4, 9) == 'none found'


def test_two_reports_are_counted_as_two():
    """A campaign that ran over two yards arrives with one from each."""
    said = slot_note(['A/Girth Weld Report.xls', 'B/GW Report.pdf'], 3, 3)
    assert said == '2 files, each on 3 of 3 joints'


def test_the_slot_says_which_folder_each_came_out_of():
    """
    Two reports from two yards are often the same filename. The folder is the
    only thing that tells them apart.
    """
    assert welds.weld_where(gather.Aside(
        'YARD B/reports/Girth Weld Report.xls', '')) == 'YARD B/reports'
    assert welds.weld_where(
        gather.Aside('Girth Weld Report.xls', '')) == 'the top of the drop'


def test_only_the_unreadable_files_may_be_named_as_the_report():
    """
    A scan named as the report would be taken off its joint and the joint
    reported unfinished, which is worse than the mistake this fixes. And a
    report named like a scan would have been read as one.
    """
    found = gather.gather(WHOLE + ['Weld Summary REV2.xls', 'snaps.jpg'])
    offered = welds.weld_choices(Page.of(gathering=found))
    assert sorted(offered.values()) == ['Weld Summary REV2.xls', 'snaps.jpg']
    assert not any(one.endswith('.scn') for one in offered)


def test_a_file_somebody_named_becomes_the_report():
    """
    The crew called it a weld summary. Nothing about that name says girth
    weld report, and no rule was ever going to guess it.
    """
    from features.ndt import edits as fixes_mod
    fixes = fixes_mod.Edits()
    fixes.weld_report['Weld Summary REV2.xls'] = True
    found = gather.gather(WHOLE + ['Weld Summary REV2.xls'], fixes)
    assert [a.shown for a in found.weld_reports] == ['Weld Summary REV2.xls']
    assert found.review == []
    assert tofile.weld_reports(Page.of(gathering=found)) ==         ['Weld Summary REV2.xls']


def test_a_file_the_tool_claimed_can_be_given_back():
    """
    "Not it" puts it back among the set-aside files rather than dropping it:
    it is still a file that came in, and the accounting still has to balance.
    """
    from features.ndt import edits as fixes_mod
    names = WHOLE + ['Girth Weld Report REV4.xls']
    fixes = fixes_mod.Edits()
    fixes.weld_report['Girth Weld Report REV4.xls'] = False
    found = gather.gather(names, fixes)
    assert found.weld_reports == []
    assert [a.shown for a in found.review] == ['Girth Weld Report REV4.xls']
    ok, out = found.accounted
    assert ok and out == len(names)


def test_a_report_chosen_by_hand_says_so():
    """So the row does not claim the tool worked it out."""
    from features.ndt import edits as fixes_mod
    fixes = fixes_mod.Edits()
    fixes.weld_report['Weld Summary.xls'] = True
    found = gather.gather(['Weld Summary.xls'], fixes)
    assert 'chosen by hand' in found.weld_reports[0].why


def test_a_report_in_a_folder_left_out_is_not_filed_anyway():
    """
    It used to be read off the whole pile of filenames, which is the pile
    before the folder rules and the hand-drops have been applied. A report
    somebody deliberately excluded would still go onto every welded joint.
    """
    report = 'IGNORED/Girth Weld Report REV4.xls'
    state = Page.of(gathering=gather.gather(WHOLE), filenames=WHOLE + [report])
    assert tofile.weld_reports(state) == []


def test_it_is_still_read_off_the_pile_before_anything_is_gathered():
    report = 'Girth Weld Report REV4.xls'
    assert tofile.weld_reports(Page.of(filenames=WHOLE + [report])) == [report]


def test_two_reports_named_the_same_are_told_apart_in_the_chooser():
    """
    Two yards send two reports and they are usually the same filename. Two
    identical choices is a choice nobody can make.
    """
    found = gather.gather(WHOLE + ['YARD A/Girth Weld Report.xls',
                                   'YARD B/Girth Weld Report.xls'])
    shown = sorted(welds.weld_choices(Page.of(gathering=found)).values())
    assert shown == ['YARD A/Girth Weld Report.xls',
                     'YARD B/Girth Weld Report.xls']


def test_a_name_that_stands_alone_keeps_its_short_form():
    found = gather.gather(WHOLE + ['YARD A/Girth Weld Report.xls'])
    assert list(welds.weld_choices(
        Page.of(gathering=found)).values()) == ['Girth Weld Report.xls']


def a_page(names, fixes=None):
    """Enough page state to work the slot's buttons, without drawing."""
    from features.ndt import edits as fixes_mod
    state = Page.of(filenames=list(names),
                    edits=fixes or fixes_mod.Edits(),
                    plan=None,
                    risers=[],
                    picking={})
    was, answer.draw = answer.draw, lambda st: None
    try:
        answer.rematch(state)
    finally:
        answer.draw = was
    return state


def test_choosing_a_file_puts_it_in_the_slot_and_sends_it():
    """
    The whole point: a report the parser could not name still goes onto every
    welded joint.
    """
    odd = 'Weld Summary REV2.xls'
    state = a_page(WHOLE + ['AMS-001-BOX-GW.scn', odd])
    assert state.gathering.weld_reports == [], 'nothing found by name'

    state.work.picking = {'weld': odd}
    was, answer.draw = answer.draw, lambda st: None
    try:
        welds.weld_done(state, 'use')
    finally:
        answer.draw = was
    assert [a.shown for a in state.gathering.weld_reports] == [odd]
    assert tofile.weld_reports(state) == [odd]


def test_choosing_a_second_replaces_the_first():
    """
    Two reports on a campaign that has one is two files filed against every
    welded joint. The one being replaced goes back to the set-aside pile
    rather than being dropped.
    """
    first, second = 'Girth Weld Report.xls', 'Weld Summary REV2.xls'
    state = a_page(WHOLE + [first, second])
    assert [a.shown for a in state.gathering.weld_reports] == [first]

    state.work.picking = {'weld': second}
    was, answer.draw = answer.draw, lambda st: None
    try:
        welds.weld_done(state, 'use')
    finally:
        answer.draw = was
    assert [a.shown for a in state.gathering.weld_reports] == [second]
    assert first in [a.shown for a in state.gathering.review]


def test_not_it_gives_the_file_back():
    report_file = 'Girth Weld Report.xls'
    state = a_page(WHOLE + [report_file])
    was, answer.draw = answer.draw, lambda st: None
    try:
        welds.weld_off(state, report_file)
    finally:
        answer.draw = was
    assert state.gathering.weld_reports == []
    assert report_file in [a.shown for a in state.gathering.review]


def test_cancelling_changes_nothing():
    state = a_page(WHOLE + ['Girth Weld Report.xls'])
    state.work.picking = {'weld': 'Girth Weld Report.xls'}
    welds.weld_done(state, 'cancel')
    assert state.work.edits.weld_report == {}


def test_the_decision_survives_the_same_folder_dropped_again():
    """
    Corrections are kept apart from the parse and re-applied to a fresh read,
    which is what makes them survive a re-drop. This one has to as well.
    """
    from features.ndt import edits as fixes_mod
    odd = 'Weld Summary REV2.xls'
    fixes = fixes_mod.Edits()
    fixes.weld_report[odd] = True
    again = a_page(WHOLE + [odd], fixes)
    assert [a.shown for a in again.gathering.weld_reports] == [odd]


def test_every_button_the_slot_draws_is_listened_for():
    """
    A button wired at one end only does nothing, and nothing is exactly what
    it looks like when the parser missed the report in the first place.
    """
    import pathlib
    import re
    from features.ndt import page
    where = ''.join(p.read_text('utf-8') for p in
                    pathlib.Path(page.__file__).parent.glob('*.py'))
    drawn = set(re.findall(r'data-ndt-(weld\w+)', where))
    assert drawn == {'weldpick', 'weldoff', 'welddo'}
    for name in drawn:
        assert f"ndt_{name}'" in where, name
        assert f'data-ndt-{name}' in style.WIRING, name


# -- what a joint is called, and whether it has been looked at -------------

def test_the_run_line_names_a_joint_as_the_row_does():
    """
    The row said 109 and the run line said NOB-VAK-DDS2-083, and somebody
    reading both had to work out they were the same joint. One rule now,
    and this is it.
    """
    on_rig = placed(WHOLE, number='109')
    assert tofile.shown_as(on_rig) == '109'
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    assert tofile.shown_as(loose) == 'AMS-001'


def test_a_rig_joint_with_no_number_falls_back_to_its_id():
    bare = placed(WHOLE, number='')
    assert tofile.shown_as(bare) == 'AMS-001'


def test_a_picked_inspection_counts_as_somewhere_to_go():
    """
    It said "0 of 2 joints have somewhere to go" above two rows that each
    named where they were going, because it counted suggestions and the
    inspections had been picked by hand.
    """
    joint = placed(WHOLE)
    state = Page.of(shown=[joint],
                    inspections=[inspection('i-1')],
                    pick={'AMS-001': 'i-1'})
    said = tofile._found_note(state, state.work.inspections)
    assert '1 of 1 joints have somewhere to go' in said


def test_the_reader_does_not_start_while_a_run_is_writing():
    """
    It would fetch an inspection the run is about to change and store the
    old shape after the run has dropped it, and the row would be wrong in
    exactly the way it was wrong before.
    """
    state = Page.of(shown=[placed(WHOLE)],
                    inspections=[inspection('i-1')],
                    busy='send')
    tomerit.read_them(state)
    assert not state.work.reading


def test_the_reader_started_from_a_draw_does_not_draw_back():
    """
    Drawing the filing panel from inside the draw that is building it
    re-enters it. Quiet, it sets the reading state and leaves the draw under
    way to render it.
    """
    state = Page.of(shown=[placed(WHOLE)], inspections=[inspection('i-1')])
    drew = []
    was_draw, was_task = tomerit.draw_filing, tomerit.asyncio.create_task
    tomerit.draw_filing = lambda st: drew.append(1)
    tomerit.asyncio.create_task = lambda coro: coro.close()
    try:
        tomerit.read_them(state, quiet=True)
    finally:
        tomerit.draw_filing, tomerit.asyncio.create_task = was_draw, was_task
    assert state.work.reading is True
    assert drew == []


def test_the_reader_is_asked_from_every_draw():
    """
    It used to run once, after the search, and never again: a joint placed
    afterwards or an inspection picked afterwards sat at "not checked" until
    somebody clicked it. The guard makes asking cheap, so every draw asks.
    """
    import inspect
    body = inspect.getsource(answer.draw)
    assert 'tomerit.read_them(state, quiet=True)' in body
    # And before the panels, so the reading state is set when they draw it.
    assert body.index('tomerit.read_them(state, quiet=True)') \
        < body.index('_headline(state, found)')


def test_the_unread_note_says_unread_rather_than_unreadable():
    """
    It counts the ones nobody has read. A read that fails is remembered as
    read so the loop does not come back to it for ever, so "could not be
    read" was never what this measured, and it sent somebody looking for a
    fault in Merit.
    """
    import inspect
    body = inspect.getsource(tomerit.unread_note)
    assert 'not been read yet' in body
    assert 'could not be' not in body.split('"""')[-1]


# -- the order a person counts in --------------------------------------------

def test_the_filing_rows_count_the_way_a_person_does():
    """
    The matches arrive in the order the gathered ids sort as text, and the
    rows show Merit's numbers, so the list read 1, 10, 100, 101, 102, 11.
    """
    rows = [placed([f'AMS-{i:03d}-MW.scn'], number=str(n))
            for i, n in enumerate((100, 11, 2, 1, 10, 101), start=1)]
    state = Page.of(shown=rows)
    assert [tofile.shown_as(m) for m in tofile.joints_here(state)] == [
        '1', '2', '10', '11', '100', '101']


def test_the_riser_chips_count_the_way_a_person_does():
    state = Page.of(risers=[{'id': f'r{n}', 'jointNumber': str(n),
                             'serialNumber': 's'} for n in (100, 11, 2, 1, 10)])
    assert list(correcting.riser_choices(state).values()) == [
        '1 - s', '2 - s', '10 - s', '11 - s', '100 - s']


# -- saying a joint is not one -----------------------------------------------

def test_the_unplaced_list_shows_what_each_joint_holds_and_offers_to_disown():
    """
    Whether NOB-VAK-DDS2-083 is Merit's 083 or a typo for 038 is answered by
    what its files are called, and the row gave a count.
    """
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None, how='no such joint')
    drawn = []
    was = asides.ui.html
    asides.ui.html = drawn.append
    try:
        asides.unplaced_list(Page.of(edits=__import__(
                'features.ndt.edits', fromlist=['Edits']).Edits(),
                                     risers=[]), [loose])
    finally:
        asides.ui.html = was
    html = drawn[0]
    assert 'data-ndt-disown="AMS-001"' in html
    assert 'Not a joint' in html
    assert 'AMS-001-MW.scn, AMS-001-MW.csv' in html
    assert 'and 2 more' in html, 'eight files: six shown, two in the tooltip'


def test_disowning_sends_the_files_to_set_aside_and_undo_brings_them_back():
    from features.ndt import edits as fixes_mod
    fixes = fixes_mod.Edits()
    fixes.not_a_joint.add('AMS-001')
    found = gather.gather(WHOLE, fixes)
    assert found.joints == []
    assert all(a.why == 'AMS-001 is not a joint' for a in found.review)
    assert all(a.joint == 'AMS-001' for a in found.review)
    assert fixes.touched(found.review[0].filename, found.review[0].joint)

    fixes.own('AMS-001')
    again = gather.gather(WHOLE, fixes)
    assert [j.id for j in again.joints] == ['AMS-001']


def test_undoing_one_set_aside_file_owns_the_joint_again():
    """
    The decision was about the joint. Undoing it for one file while the joint
    stayed disowned would be no undo at all.
    """
    from features.ndt import edits as fixes_mod
    fixes = fixes_mod.Edits()
    fixes.not_a_joint.add('AMS-001')
    found = gather.gather(WHOLE, fixes)
    state = Page.of(edits=fixes, asides=list(found.review))
    was = answer.rematch
    answer.rematch = lambda st: None
    try:
        asides.undo_one(state, 0)
    finally:
        answer.rematch = was
    assert 'AMS-001' not in fixes.not_a_joint


def test_the_disown_button_is_listened_for_at_both_ends():
    import pathlib
    from features.ndt import page
    where = ''.join(p.read_text('utf-8') for p in
                    pathlib.Path(page.__file__).parent.glob('*.py'))
    assert "ui.on('ndt_disown'" in where
    assert "closest('[data-ndt-disown]')" in style.WIRING
