"""
Step four: choosing where a joint's scans go, and saying what happened.

The writing itself is tested in test_ndt_sending. What is here is the
choosing: which joints may be offered at all, which inspections may be
offered against them, and what a row says once a run is over.
"""

from datetime import datetime, timedelta
from types import SimpleNamespace

from features.ndt import filing, gather, match, tofile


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
    state = {'shown': [placed(WHOLE), placed(HALF, number='027')]}
    assert [m.joint.id for m in tofile.joints_here(state)] == ['AMS-001',
                                                               'AMS-002']


def test_a_joint_no_rig_claims_is_shown_but_has_nowhere_to_go():
    """
    Shown, because a joint that quietly is not there is a joint nobody knows
    to fix. It still cannot be sent: an inspection belongs to a riser.
    """
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    state = {'shown': [loose], 'inspections': [inspection('i-1')]}
    assert len(tofile.joints_here(state)) == 1
    assert tofile.chosen_for(state, 'AMS-001') is None
    assert tofile.tickable(state) == []
    assert 'not on a chosen rig' in tofile.rows_html(state)


def test_an_unfinished_joint_says_what_it_is_short_of():
    """
    Said on the row, loudly, rather than used to hide it. Somebody filing an
    unfinished joint should know they are doing it, not be stopped.
    """
    state = {'shown': [placed(HALF)], 'inspections': [inspection('i-1')]}
    html = tofile.rows_html(state)
    assert '4 lines owed' in html
    assert 'ndt-dot part' in html, 'and marked as unfinished at a glance'
    # It can still be sent.
    assert tofile.tickable(state) == ['AMS-002']


def test_what_is_owed_is_named_when_it_is_one_or_two_lines():
    state = {'shown': [placed(['AMS-002-MW.scn', 'AMS-002-MW.csv',
                                 'AMS-002-BR.scn', 'AMS-002-BR.csv',
                                 'AMS-002-CK.scn', 'AMS-002-CK.csv'])],
             'inspections': [inspection('i-1')]}
    assert 'Kill Line owed' in tofile.rows_html(state)


def test_a_finished_joint_says_nothing_about_what_it_owes():
    import re
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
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
    state = {'shown': [placed(WHOLE), placed(HALF, number='027'), loose],
             'inspections': [inspection('i-1')]}
    assert sorted(tofile.tickable(state)) == ['AMS-001', 'AMS-002']


def test_a_joint_already_filed_is_not_ticked_again():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'filed': {'AMS-001': filing.Outcome('AMS-001', 'i-1')}}
    assert tofile.tickable(state) == []


# -- which inspections may be offered --------------------------------------

def test_only_this_joints_own_riser():
    """
    An inspection belongs to one riser. Offering a rig's whole list against
    every joint would be offering the wrong answer two hundred times over.
    """
    state = {'shown': [placed(WHOLE, riser_id='r-1')],
             'inspections': [inspection('mine', riser='r-1'),
                             inspection('theirs', riser='r-2')]}
    assert [c.id for c in tofile.suggest(state)['AMS-001']] == ['mine']


def test_an_annual_is_never_offered():
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('a', kind=filing.ANNUAL),
                             inspection('b', kind=filing.MAJOR)]}
    assert [c.id for c in tofile.suggest(state)['AMS-001']] == ['b']


def test_the_newest_is_suggested_and_can_be_overridden():
    """
    A suggestion so the common case is one button; shown on the row rather
    than applied silently, so the uncommon case is visible.
    """
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('old', days_ago=90),
                             inspection('new', days_ago=2)]}
    assert tofile.chosen_for(state, 'AMS-001') == 'new'
    state['pick'] = {'AMS-001': 'old'}
    assert tofile.chosen_for(state, 'AMS-001') == 'old'


def test_a_joint_with_nowhere_to_go_chooses_nothing():
    state = {'shown': [placed(WHOLE)], 'inspections': []}
    assert tofile.chosen_for(state, 'AMS-001') is None


# -- what gets sent --------------------------------------------------------

def test_only_what_was_ticked_is_sent():
    """No joint is filed because it looked ready."""
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i')],
             'ticked': set()}
    assert tofile.to_send(state) == []
    state['ticked'] = {'AMS-001'}
    assert [m.joint.id for m in tofile.to_send(state)] == ['AMS-001']


def test_a_joint_already_filed_is_not_sent_again():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i')],
             'ticked': {'AMS-001'},
             'filed': {'AMS-001': filing.Outcome('AMS-001', 'i')}}
    assert tofile.to_send(state) == []


def test_a_ticked_joint_with_nowhere_to_go_is_not_sent():
    state = {'shown': [placed(WHOLE)], 'inspections': [],
             'ticked': {'AMS-001'}}
    assert tofile.to_send(state) == []


def test_a_run_knows_the_files_before_the_browser_sends_them():
    """
    That is what lets the route refuse everything else: it reaches Merit with
    this server's session, so it must not take whatever it is offered.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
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
    assert tofile.window({}) == (None, None)
    assert tofile.window({'window': 'latest'}) == (None, None)


def test_a_range_is_read_from_what_was_typed():
    since, until = tofile.window(
        {'window': 'range', 'from': '2026-01-01', 'to': '2026-03-31'})
    assert since == datetime(2026, 1, 1)
    assert until == datetime(2026, 3, 31)


def test_a_date_nobody_finished_typing_is_no_date():
    assert tofile.window({'window': 'range', 'from': '2026-0'})[0] is None
    assert tofile.window({'window': 'range', 'to': ''})[1] is None


# -- what is waiting for a second person -----------------------------------

def test_only_what_went_up_is_waiting_to_be_confirmed():
    good = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('saved', True)])
    bad = filing.Outcome('AMS-002', 'i-2',
                         steps=[filing.Step('saved', False, 'no')])
    state = {'filed': {'AMS-001': good, 'AMS-002': bad}}
    assert tofile.awaiting(state) == ['i-1']


def test_two_joints_on_one_inspection_are_confirmed_once():
    a = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('saved', True)])
    b = filing.Outcome('AMS-002', 'i-1', steps=[filing.Step('saved', True)])
    assert tofile.awaiting({'filed': {'a': a, 'b': b}}) == ['i-1']


# -- what the rows say -----------------------------------------------------

def test_a_row_says_where_it_is_going_before_anything_is_sent():
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('i-1', kind=filing.MAJOR, days_ago=3)]}
    html = tofile.rows_html(state)
    assert 'Major' in html
    assert 'data-ndt-tick="AMS-001"' in html


def test_a_row_says_when_there_is_nowhere_for_it_to_go():
    state = {'shown': [placed(WHOLE)], 'inspections': []}
    assert 'no major or ad hoc inspection' in tofile.rows_html(state)


def test_a_row_says_what_happened_to_it_rather_than_a_count_at_the_end():
    """
    "Eighteen filed" over a campaign somebody has to answer for is not
    something anybody can act on. The one that failed is the row that matters.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'filed': {'AMS-001': filing.Outcome(
                 'AMS-001', 'i-1',
                 steps=[filing.Step('saved the inspection', False,
                                    'no permission')])}}
    html = tofile.rows_html(state)
    # Merit's own words, on the row rather than only in a tooltip: the first
    # live run put the reason in the server log and nowhere a person looks.
    assert 'no permission' in html
    assert 'ndt-file-said bad' in html


def test_a_filed_row_cannot_be_ticked_again():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'filed': {'AMS-001': filing.Outcome('AMS-001', 'i-1')}}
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
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
    html = tofile.rows_html(state)
    assert 'not checked' in html
    assert 'ndt-file-where unread' in html
    assert tofile.read_yet(state, 'i-1') is False


def test_an_inspection_read_and_empty_says_so():
    """The answer somebody wanted, not the absence of one."""
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'detail': {'i-1': detail('i-1')}}
    html = tofile.rows_html(state)
    assert 'NDT empty' in html
    assert 'ndt-file-where empty' in html


def test_an_inspection_read_and_holding_files_says_how_many():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'detail': {'i-1': detail('i-1',
                                      ['AMS-001-MW.scn', 'AMS-001-MW.CSV'])}}
    html = tofile.rows_html(state)
    assert '2 files already in NDT' in html
    assert 'ndt-file-where holds' in html


def test_files_elsewhere_on_the_record_are_not_the_same_warning():
    """
    A scan under the box end was put there by somebody working differently
    and is not about to be joined. Worth mentioning, not worth warning about.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'detail': {'i-1': detail('i-1', elsewhere=1)}}
    html = tofile.rows_html(state)
    assert '1 elsewhere on it' in html
    assert 'already in NDT' not in html
    assert 'ndt-file-where holds' not in html


def test_the_ticked_joints_nobody_has_checked_are_named():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'}}
    assert tofile.unchecked(state) == ['i-1']
    state['detail'] = {'i-1': detail('i-1')}
    assert tofile.unchecked(state) == []


def test_the_ticked_joints_headed_somewhere_occupied_are_named():
    """
    So somebody can be told before the run rather than after it. Not blocked:
    a second campaign on one inspection is a real thing, and so is adding the
    export a week after the scan.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'},
             'detail': {'i-1': detail('i-1', ['old.scn'])}}
    assert tofile.already_filed(state) == ['AMS-001']
    state['detail'] = {'i-1': detail('i-1')}
    assert tofile.already_filed(state) == []


def test_what_is_in_there_can_be_named_not_only_counted():
    """
    "Three files already" is a warning; "AMS-001-MW.scn already" says at a
    glance whether this is the same campaign going up twice.
    """
    assert filing.names_here(detail('i-1', ['AMS-001-MW.scn']))         == ['AMS-001-MW.scn']
    assert filing.names_here(detail('i-2')) == []


def test_nothing_to_file_says_why_rather_than_showing_an_empty_list():
    assert 'Nothing read yet' in tofile.rows_html({'shown': []})


def test_the_heading_says_where_the_step_has_got_to():
    state = {'shown': [placed(WHOLE)]}
    assert tofile.note(state) == '1 joints'
    state['filed'] = {'AMS-001': filing.Outcome('AMS-001', 'i')}
    assert tofile.note(state) == '1 of 1 filed'
    assert tofile.note({'shown': []}) == 'nothing read yet'


def test_nothing_in_a_joint_number_can_break_the_markup():
    state = {'shown': [placed(WHOLE, number='<script>x</script>')],
             'inspections': [inspection('i-1')]}
    html = tofile.rows_html(state)
    assert '<script>' not in html
    assert '&lt;script&gt;' in html


def test_one_file_is_one_file():
    state = {'shown': [placed(['AMS-001-MW.scn'])],
             'inspections': [inspection('i-1')]}
    assert '1 file<' in tofile.rows_html(state)


# -- which inspection is suggested -----------------------------------------

def test_a_major_is_suggested_over_a_newer_adhoc():
    """
    A major inspection is the fuller record and the one a scan belongs on
    when there is a choice. An ad hoc raised afterwards for something
    unrelated should not take the scans off it just for being more recent.
    """
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('adhoc', kind=filing.ADHOC, days_ago=2),
                             inspection('major', kind=filing.MAJOR,
                                        days_ago=40)]}
    assert tofile.chosen_for(state, 'AMS-001') == 'major'


def test_the_latest_major_wins_among_majors():
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('old', kind=filing.MAJOR, days_ago=90),
                             inspection('new', kind=filing.MAJOR,
                                        days_ago=10)]}
    assert tofile.chosen_for(state, 'AMS-001') == 'new'


def test_an_adhoc_is_suggested_when_there_is_no_major():
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('old', kind=filing.ADHOC, days_ago=90),
                             inspection('new', kind=filing.ADHOC, days_ago=2)]}
    assert tofile.chosen_for(state, 'AMS-001') == 'new'


def test_a_person_still_overrides_the_suggestion():
    state = {'shown': [placed(WHOLE)],
             'inspections': [inspection('major', kind=filing.MAJOR),
                             inspection('adhoc', kind=filing.ADHOC)],
             'pick': {'AMS-001': 'adhoc'}}
    assert tofile.chosen_for(state, 'AMS-001') == 'adhoc'


def test_best_of_nothing_is_nothing():
    assert tofile.best_of([]) is None


# -- the heading row -------------------------------------------------------

def test_the_heading_carries_the_box_that_ticks_the_lot():
    """
    It replaced two buttons. A heading with a box in it is where anybody
    looks for select-all, and it names the columns at the same time.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
    html = tofile.rows_html(state)
    assert 'data-ndt-tickall' in html
    assert 'ndt-file-row head' in html
    assert html.index('ndt-file-row head') < html.index('data-ndt-tick=')


def test_the_heading_box_is_ticked_when_everything_that_can_go_is():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'}}
    assert 'data-ndt-tickall checked' in tofile.rows_html(state)
    state['ticked'] = set()
    assert 'data-ndt-tickall checked' not in tofile.rows_html(state)


def test_the_heading_box_is_dead_when_nothing_can_go():
    state = {'shown': [placed(WHOLE)], 'inspections': []}
    assert 'data-ndt-tickall disabled' in tofile.rows_html(state)


def test_the_heading_alone_is_not_a_list():
    assert 'Nothing read yet' in tofile.rows_html({'shown': []})


def test_the_joint_picker_is_a_column_not_a_wall_of_chips():
    """
    Four hundred joint numbers as wrapped chips is near-identical text with
    no edge to run the eye down: the one being looked for is found by reading
    rather than by scanning.
    """
    from features.ndt import page
    wall = page._picks({'a': 'AMS-001'}, '', 'joint')
    column = page._picks({'a': 'AMS-001'}, '', 'joint', rows=True)
    assert 'ndt-picks rows' in column
    assert 'ndt-picks rows' not in wall


def test_the_short_fixed_sets_stay_as_chips():
    """Five lines read better side by side than as five rows."""
    from features.ndt import page
    html = page._picks(page._type_choices(), '', 'line', word=True)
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
    state = {'filed': {'AMS-001': done}}
    assert tofile.awaiting(state) == ['i-1']
    assert tofile.confirmed(state) == []

    done.steps.append(filing.Step('confirmed', True))
    assert tofile.awaiting(state) == []
    assert tofile.confirmed(state) == ['i-1']


def test_two_joints_on_one_confirmed_inspection_count_once():
    a = filing.Outcome('AMS-001', 'i-1', steps=[filing.Step('confirmed', True)])
    b = filing.Outcome('AMS-002', 'i-1', steps=[filing.Step('confirmed', True)])
    assert tofile.confirmed({'filed': {'a': a, 'b': b}}) == ['i-1']


def test_one_that_failed_to_file_is_neither_waiting_nor_done():
    bad = filing.Outcome('AMS-001', 'i-1',
                         steps=[filing.Step('saved', False, 'no')])
    state = {'filed': {'AMS-001': bad}}
    assert tofile.awaiting(state) == []
    assert tofile.confirmed(state) == []


# -- reading them without being asked --------------------------------------

def test_every_inspection_a_joint_is_headed_for_is_read_not_just_ticked():
    """
    What is already in an inspection is part of deciding whether to tick it,
    so waiting for the tick means the answer arrives after the decision.
    """
    state = {'shown': [placed(WHOLE), placed(HALF, number='027')],
             'inspections': [inspection('i-1')]}
    assert tofile.headed_for(state) == ['i-1']
    assert tofile.still_to_read(state) == ['i-1']
    # No ticking involved.
    assert state.get('ticked') is None


def test_one_inspection_shared_by_two_joints_is_read_once():
    state = {'shown': [placed(WHOLE), placed(HALF, number='027')],
             'inspections': [inspection('i-1')]}
    assert len(tofile.headed_for(state)) == 1


def test_a_joint_with_nowhere_to_go_adds_nothing_to_read():
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    assert tofile.headed_for({'shown': [loose], 'inspections': []}) == []


def test_once_read_it_is_not_read_again():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'detail': {'i-1': detail('i-1')}}
    assert tofile.headed_for(state) == ['i-1']
    assert tofile.still_to_read(state) == []


def test_one_that_could_not_be_read_is_not_asked_for_for_ever():
    """
    Remembered as read-and-empty rather than left unread, or the background
    loop would come back to it until the tab was closed.
    """
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'detail': {'i-1': {}}}
    assert tofile.still_to_read(state) == []
    assert tofile.read_yet(state, 'i-1') is True


# -- the table as data, for the workbook ----------------------------------

def test_the_export_rows_are_the_rows_on_screen():
    """
    Built once and rendered twice, to the screen and to a workbook. Gathered
    again for the export they would eventually disagree, and then nobody can
    say which is right.
    """
    state = {'shown': [placed(WHOLE), placed(HALF, number='027')],
             'inspections': [inspection('i-1', kind=filing.MAJOR)],
             'detail': {'i-1': detail('i-1', ['old.scn'])},
             'ticked': {'AMS-001'}}
    rows = tofile.as_rows(state)
    assert [r['joint'] for r in rows] == ['AMS-001', 'AMS-002']
    first = rows[0]
    assert first['number'] == '026' and first['rig'] == 'Rig'
    assert first['files'] == 8 and first['owed'] == ''
    assert first['kind'] == 'Major' and first['inspection_id'] == 'i-1'
    assert first['in_ndt'] == '1'
    assert first['send'] is True
    assert rows[1]['send'] is False
    assert rows[1]['owed'] == '4 lines owed'


def test_an_unread_inspection_says_so_in_the_export_too():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
    assert tofile.as_rows(state)[0]['in_ndt'] == 'not checked'


def test_a_joint_on_no_rig_exports_saying_so():
    loose = SimpleNamespace(joint=gather.gather(WHOLE).joints[0],
                            placed=False, riser=None)
    row = tofile.as_rows({'shown': [loose], 'inspections': []})[0]
    assert row['rig'] == 'not on a chosen rig'
    assert row['inspection_id'] == ''


def test_a_filed_joint_is_not_exported_as_one_to_send():
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'},
             'filed': {'AMS-001': filing.Outcome('AMS-001', 'i-1')}}
    row = tofile.as_rows(state)[0]
    assert row['filed'] is True
    assert row['send'] is False, 'it has gone; it is not going again'


# -- and the decisions coming back ----------------------------------------

def test_a_workbook_replaces_the_ticks_rather_than_adding_to_them():
    """
    The file is the answer to "which of these am I sending". Merged with
    whatever was ticked on screen it would send joints nobody in the
    spreadsheet agreed to.
    """
    from features.ndt import sheet
    state = {'shown': [placed(WHOLE), placed(HALF, number='027')],
             'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'}}
    said = sheet.Read()
    said.ticked = {'AMS-002'}
    tofile.apply_sheet(state, said)
    assert state['ticked'] == {'AMS-002'}


def test_a_workbook_naming_no_inspection_keeps_the_one_chosen():
    from features.ndt import sheet
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'pick': {'AMS-001': 'i-9'}}
    said = sheet.Read()
    said.ticked = {'AMS-001'}
    tofile.apply_sheet(state, said)
    assert state['pick'] == {'AMS-001': 'i-9'}, 'nothing said, nothing changed'


def test_strangers_are_reported_back_in_words():
    from features.ndt import sheet
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
    said = sheet.Read()
    said.strangers = ['ZZZ-1', 'ZZZ-2']
    told = tofile.apply_sheet(state, said)
    assert 'ZZZ-1' in told and 'does not have' in told


def test_a_workbook_that_could_not_be_read_changes_nothing():
    from features.ndt import sheet
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')],
             'ticked': {'AMS-001'}}
    said = sheet.Read()
    said.trouble = 'That file could not be opened as a workbook.'
    told = tofile.apply_sheet(state, said)
    assert told == said.trouble
    assert state['ticked'] == {'AMS-001'}, 'left exactly as it was'


def test_a_tick_for_a_joint_that_is_not_here_is_dropped():
    from features.ndt import sheet
    state = {'shown': [placed(WHOLE)], 'inspections': [inspection('i-1')]}
    said = sheet.Read()
    said.ticked = {'AMS-001', 'ZZZ-9'}
    tofile.apply_sheet(state, said)
    assert state['ticked'] == {'AMS-001'}
