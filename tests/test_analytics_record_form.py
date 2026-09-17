"""
What the inspection record shows, and what it leaves out.

Merit sends a full set of fields whether or not they were used: an "after
repair" block of zeros on a joint nobody repaired, a component called NDT with
no grade, no note, no photograph and no reading. Printed, those read as
findings. The rules for dropping them live here, because they are the
difference between a report and a form that looks padded.
"""

from types import SimpleNamespace

import pytest

from features.analytics import questions, record_view, riser_facts
from ui import record_window
from ui import inspection_form, record_window
from ui import palette


def part(name='Choke Line', component='Box-End', grade=None, notes=None,
         photos=0, **recorded):
    """A sub-component shaped like the one `domain.model` builds."""
    return SimpleNamespace(
        name=name, component=component, grade=grade,
        was_graded=grade is not None, notes=notes,
        photographs=[{'id': f'f{n}'} for n in range(photos)],
        access_not_permitted=False, recorded=recorded)


# -- what counts as saying something ---------------------------------------

@pytest.mark.parametrize('value', [
    None, '', False, '   ', 0, '0', '0.000', 0.0,
    {'A': {'id': None}, 'B': {'id': None}},
    {'degree0': {'A': '0', 'B1': '0'}, 'degree90': {'A': '0'}},
    [],
])
def test_empty_and_zero_readings_say_nothing(value):
    assert not inspection_form._worth_showing(value)


@pytest.mark.parametrize('value', [
    '6.500', 6.5, True, 'Passed', {'A': {'id': '4'}}, ['x'],
    {'degree0': {'A': '0', 'B1': '6.009'}},
])
def test_a_real_reading_says_something(value):
    assert inspection_form._worth_showing(value)


# -- the repair rule --------------------------------------------------------

def test_after_repair_is_dropped_when_nothing_was_repaired():
    subject = part(
        repairPerformed=False,
        preRepairReading={'degree0': {'A': '6.006'}},
        postRepairReading={'degree0': {'A': '0', 'B1': '0'},
                           'degree90': {'A': '0', 'B1': '0'}},
        postRepairSurfaceFinish={'pitting': {'A': {'id': None}},
                                 'scoring': {'A': {'id': None}}},
        postRepairCondition={'id': None})

    shown = inspection_form._shown_readings(subject)

    assert set(shown) == {'preRepairReading'}


def test_after_repair_is_kept_when_something_was_repaired():
    subject = part(
        repairPerformed=True,
        preRepairReading={'degree0': {'A': '6.006'}},
        postRepairReading={'degree0': {'A': '6.001'}})

    shown = inspection_form._shown_readings(subject)

    assert 'postRepairReading' in shown


def test_the_repair_flag_itself_is_not_a_reading():
    assert 'repairPerformed' not in inspection_form._shown_readings(
        part(repairPerformed=True, wallThickness='0.512'))


def test_a_measurement_recorded_as_zero_is_not_shown():
    """Merit writes 0 for a wall thickness nobody took."""
    assert inspection_form._shown_readings(part(wallThickness='0')) == {}


# -- the qualifier on a heading --------------------------------------------

def test_before_repair_is_dropped_from_headings_when_there_was_no_repair():
    assert inspection_form._reading_title('preRepairReading', False) == 'Dimensions'
    assert inspection_form._reading_title('preRepair', False) == 'Wall conditions'


def test_before_repair_is_kept_when_there_is_an_after_to_tell_it_from():
    assert inspection_form._reading_title('preRepairReading', True) == (
        'Dimensions, before repair')


# -- components with nothing on them ---------------------------------------

def test_a_component_with_nothing_recorded_is_not_shown():
    assert not inspection_form._has_anything(part(name='NDT'))


@pytest.mark.parametrize('subject', [
    part(grade=3),
    part(notes='Corrosion on fasteners.'),
    part(photos=1),
    part(wallThickness='0.512'),
])
def test_a_component_with_anything_at_all_is_shown(subject):
    assert inspection_form._has_anything(subject)


def test_a_component_holding_only_empty_readings_is_not_shown():
    assert not inspection_form._has_anything(
        part(name='NDT', repairPerformed=False,
             postRepairCondition={'id': None}))


# -- the one judgement at the top ------------------------------------------

def test_the_overall_condition_is_the_worst_grade_and_what_carries_it():
    held = SimpleNamespace(sub_components=[
        part(name='Choke Line', grade=4),
        part(name='Kill Line', grade=3),
        part(name='Riser Hardware', grade=4),
        part(name='NDT'),
    ])

    worst, carriers = inspection_form.worst_of(held)

    assert worst == 4
    assert [p.name for p in carriers] == ['Choke Line', 'Riser Hardware']


def test_an_inspection_with_no_grades_has_no_overall_condition():
    held = SimpleNamespace(sub_components=[part(name='NDT')])
    assert inspection_form.worst_of(held) == (None, [])


# -- words -----------------------------------------------------------------

def test_a_flag_reads_as_yes_or_no():
    assert inspection_form._plain_words('sealChanged', True) == 'Yes'
    assert inspection_form._plain_words('sealChanged', False) == 'No'


def test_the_manual_ndt_test_passes_or_fails():
    """
    LP is a manual NDT test. It was briefly written out as "Low pressure
    test", which was an expansion nobody recognised -- so the code is kept
    beside the words rather than replaced by a guess at them.
    """
    assert inspection_form._words_for('lP') == 'Manual NDT (LP)'
    assert inspection_form._plain_words('lP', True) == 'Passed'
    assert inspection_form._plain_words('lP', False) == 'Failed'


def test_a_failed_test_is_marked_and_a_passed_one_is_not():
    """
    A failed NDT is a finding, not a reading. In a column of dimensions it is
    the one value that must not be read past.
    """
    assert 'rec-fail' in inspection_form._reading_html('Failed')
    assert 'rec-fail' not in inspection_form._reading_html('Passed')
    assert '.rec-fail' in inspection_form.CSS
    assert questions.CONDITION_COLOURS[5] in inspection_form.CSS.split(
        '.rec-fail')[1].split('}')[0]


# -- colour ----------------------------------------------------------------

def test_only_a_bad_grade_is_filled_in():
    """
    `ui/theme.py`: a status colour is for "where a state genuinely needs
    distinguishing, never as decoration". One and two in white-on-green said
    "look at me" about a joint with nothing wrong with it.
    """
    assert inspection_form.LOUD_GRADES == (4, 5)
    assert 1 not in inspection_form.LOUD_GRADES


# -- how a reading is drawn -------------------------------------------------

def test_a_grade_is_drawn_as_a_badge_and_a_dimension_as_a_number():
    assert inspection_form._reading_html('4') == '<span class="gr g4">4</span>'
    assert 'rec-reading' in inspection_form._reading_html('6.006')
    assert '6.006' in inspection_form._reading_html('6.006')


def test_a_zone_with_no_reading_is_a_dash_not_a_grade():
    for empty in (None, ''):
        assert 'gr g' not in inspection_form._reading_html(empty)
        assert '-' in inspection_form._reading_html(empty)


def test_a_reading_that_looks_like_a_grade_is_only_taken_as_one_in_range():
    """A wall thickness of 7 is not condition 7."""
    assert 'gr g' not in inspection_form._reading_html('7')
    assert 'gr g' not in inspection_form._reading_html('12')


def test_a_filename_in_a_reading_cannot_break_out_of_the_markup():
    out = inspection_form._reading_html('<script>alert(1)</script>')
    assert '<script>' not in out
    assert '&lt;script&gt;' in out


# -- the state on the record's header --------------------------------------

def test_a_confirmed_record_reads_as_settled_and_a_rejected_one_as_critical():
    name, tint = inspection_form.state_words('CONFIRMED')
    assert name == 'Confirmed'
    assert tint == questions.CONDITION_COLOURS[1]

    name, tint = inspection_form.state_words('REJECTED')
    assert name == 'Rejected'
    assert tint == questions.CONDITION_COLOURS[5]


def test_a_state_nobody_planned_for_still_reads_as_words():
    name, tint = inspection_form.state_words('SOMETHING_NEW')
    assert name == 'Something_New'
    assert tint == palette.FAINT


# -- the ends, named as the design names them ------------------------------

def test_the_ends_are_named_for_the_connector_not_the_side():
    assert [title for title, _keys in inspection_form.END_TABS] == [
        'Box end', 'Main tube', 'Pin end']


def test_the_condition_ramp_matches_the_approved_design():
    """
    The design fixes these six values. If the app and the drawing disagree
    about what a 2 looks like, one of them is wrong and it is not the drawing.
    """
    assert [palette.CONDITION[g] for g in range(6)] == [
        '#8b95a1', '#1f6b4d', '#4f7444', '#8a6100', '#9a4a1e', '#a32b23']


# -- class names that belong to somebody else ------------------------------

#: Class names Quasar and Tailwind already own. `lg` is the one that bit: it
#: is a Quasar responsive breakpoint declared inside a media query, so a badge
#: marked `gr lg` resolved to `display: none` and every large grade -- before
#: each component name, and the overall condition in the header -- rendered
#: as nothing at all. It looked like the data was missing.
TAKEN = ('xs', 'sm', 'md', 'lg', 'xl', 'none', 'hidden', 'block', 'flex',
         'row', 'col', 'fixed', 'absolute', 'relative', 'text', 'bg')


def test_a_grade_is_marked_with_names_this_app_owns():
    for markup in (inspection_form.grade_chip_html(4, big=True),
                   inspection_form.grade_chip_html(2),
                   inspection_form.grade_chip_html(None, big=True)):
        classes = markup.split('class="')[1].split('"')[0].split()
        assert classes[0] == 'gr'
        for name in classes:
            assert name not in TAKEN, (
                f'{name!r} is a framework utility, not ours: {markup}')


def test_the_big_grade_carries_its_own_size_class():
    assert 'gr-big' in inspection_form.grade_chip_html(4, big=True)
    assert 'gr-big' not in inspection_form.grade_chip_html(4)


def test_every_class_the_record_styles_is_namespaced():
    """
    Each selector in the record's stylesheet starts with a prefix of ours, so
    nothing here can be silently overridden by, or silently override, Quasar.
    """
    import re
    selectors = re.findall(r'^\s*(\.[a-zA-Z][\w.\- ]*)\s*\{',
                           inspection_form._RECORD_STYLE, re.M)
    stray = []
    for selector in selectors:
        for one in re.findall(r'\.([\w-]+)', selector):
            if one in TAKEN:
                stray.append(selector.strip())
    assert not stray, f'these lean on framework class names: {stray}'


def test_headings_inside_the_record_are_sized_here():
    """
    Quasar styles h1 and h2 as display type -- its h2 line height is 60px.
    Setting only a font-size leaves that inherited, which is what put "Choke
    Line" in a box three lines tall and broke the header's spacing.
    """
    assert ':where(h1, h2, h3)' in inspection_form._RECORD_STYLE
    reset = inspection_form._RECORD_STYLE.split(':where(h1, h2, h3)')[1]
    assert 'line-height' in reset.split('}')[0]


def test_the_heading_reset_cannot_outrank_the_rules_it_makes_room_for():
    """
    Written as `.rec h1` the reset is a class plus an element, which beats a
    bare class -- so it overrode `.rec-title` and the joint number rendered at
    weight 400 with no top margin. `:where()` contributes no specificity, so
    every rule below wins. This has now been the bug twice.
    """
    import re
    style = inspection_form._RECORD_STYLE
    # The comment above the reset quotes the bad selector to explain itself.
    rules = re.sub(r'/\*.*?\*/', '', style, flags=re.S)
    assert '.rec h1' not in rules, 'the reset outranks .rec-title again'
    assert ':where(.rec) :where(h1, h2, h3)' in rules

    # and the rules it clears the way for still say what they mean
    title = style.split('.rec-title {')[1].split('}')[0]
    assert 'font-weight: 650' in title
    assert 'line-height' in title
    name = style.split('.rec-part-name {')[1].split('}')[0]
    assert 'font-weight: 620' in name
    assert 'line-height' in name


def test_a_heading_sits_on_the_same_baseline_as_the_words_beside_it():
    """
    `align-items: center` lines up boxes, not text. A 16px component name
    beside a 12.5px condition word sat two and a half pixels lower, which
    reads as a mistake rather than as a choice.
    """
    row = inspection_form._RECORD_STYLE.split('.rec-part-head {')[1].split('}')[0]
    assert 'align-items: baseline' in row


def test_the_condition_pill_is_centred_on_its_own_wording():
    """
    The other way round from the heading above, and deliberately so: this is
    a pill beside its wording rather than two runs of text, and a pill hung
    off a baseline sits high.
    """
    overall = inspection_form._RECORD_STYLE.split('.rec-overall {')[1].split('}')[0]
    assert 'align-items: center' in overall


# -- the inspector's words for Merit's fields ------------------------------

def test_on_a_major_the_finish_rows_are_two_surfaces():
    """
    Merit files these under 'pitting' and 'scoring'. On a major inspection
    they are the seal groove and the through bore -- different parts of a
    connector, graded over their own zones, so they never share a table.
    """
    assert inspection_form._field_words('pitting', True) == 'Seal groove'
    assert inspection_form._field_words('scoring', True) == 'Through bore'
    assert 'preRepairSurfaceFinish' in inspection_form.SPLIT_MATRICES
    assert 'postRepairSurfaceFinish' in inspection_form.SPLIT_MATRICES


def test_on_an_annual_they_keep_merits_own_words():
    """An annual is a different job and reads these as Merit names them."""
    assert inspection_form._field_words('pitting') == 'Pitting'
    assert inspection_form._field_words('scoring') == 'Scoring'
    assert inspection_form._words_for('pitting') == 'Pitting'


def test_the_seal_readings_are_read_one_way_per_job():
    """
    One table of grooves on a major; Merit's own two tables on an annual.
    Between them they claim the same six fields, so nothing falls through to
    "Also recorded" under either reading.
    """
    fields = {'innerSealDepth', 'innerSealWidth', 'outerSealDepth',
              'outerSealWidth', 'innerThirdSeal1', 'innerThirdSeal2',
              'outerThirdSeal1', 'outerThirdSeal2'}
    major = {f for _n, a, b in inspection_form.SEAL_GROOVE for f in (a, b)}
    annual = {field for _t, _r, cols, layout in inspection_form.MEASURE_TABLES
              for row in layout.values() for c in cols
              if (field := row.get(c))}
    assert major == fields
    assert annual == fields


def test_rows_measured_over_different_zones_are_not_merged():
    """The real payload: A/B/C1/C2 against A/B1/B2/C."""
    assert inspection_form._ragged({
        'pitting': {'A': {'id': '1'}, 'B': {'id': '1'},
                    'C1': {'id': '1'}, 'C2': {'id': '1'}},
        'scoring': {'A': {'id': '2'}, 'B1': {'id': '2'},
                    'B2': {'id': '2'}, 'C': {'id': '2'}}})


def test_rows_measured_over_the_same_zones_can_share_a_table():
    assert not inspection_form._ragged({
        'degree0': {'A': '6.006', 'B1': '6.009'},
        'degree90': {'A': '6.008', 'B1': '6.008'}})


def test_a_wall_reading_is_named_for_what_a_major_inspection_measures():
    assert inspection_form._reading_title('preRepairReading', False, True) == (
        'Wall ID Dimensions')
    assert inspection_form._reading_title('preRepairReading', False, False) == (
        'Dimensions')


# -- the seal grooves -------------------------------------------------------

def test_every_seal_groove_reading_lands_in_the_one_table():
    """
    Six field names that say depth, width and third seal, holding one set of
    readings: each groove measured across its bore at nought and ninety.
    """
    assert inspection_form.SEAL_GROOVE == (
        ('Primary', 'innerSealDepth', 'innerSealWidth'),
        ('Secondary', 'outerSealDepth', 'outerSealWidth'),
        ('Tertiary 1', 'innerThirdSeal1', 'outerThirdSeal1'),
        ('Tertiary 2', 'innerThirdSeal2', 'outerThirdSeal2'))


def test_no_seal_field_is_left_to_fall_through_to_also_recorded():
    seal = {'innerSealDepth': '6.500', 'innerSealWidth': '6.500',
            'outerSealDepth': '6.499', 'outerSealWidth': '6.499',
            'innerThirdSeal1': '6.749', 'innerThirdSeal2': '6.497'}
    claimed = {f for _name, a, b in inspection_form.SEAL_GROOVE for f in (a, b)}
    assert set(seal) <= claimed


def test_a_groove_merit_sent_nothing_for_is_not_given_a_row():
    """Tertiary 2 exists on some connectors and not on others."""
    seal = {'innerSealDepth': '6.500', 'innerSealWidth': '6.500'}
    rows = [name for name, a, b in inspection_form.SEAL_GROOVE
            if inspection_form._worth_showing(seal.get(a))
            or inspection_form._worth_showing(seal.get(b))]
    assert rows == ['Primary']


# -- an abbreviation, kept beside its meaning ------------------------------

def test_the_two_letter_code_survives_next_to_the_words():
    """
    "Low pressure test" was an invention nobody recognised. The fix is not to
    invent a better expansion but to say what it is and keep the code that
    ties the row back to Merit and to the rig.
    """
    assert 'LP' in inspection_form.FIELD_WORDS['lP']
    assert 'pressure' not in inspection_form.FIELD_WORDS['lP'].lower()


# -- which layout an inspection gets ----------------------------------------

@pytest.mark.parametrize('kind, major_layout', [
    ('Annual', False),
    ('Major', True),
    ('Ad hoc', True),          # built the same way a major is
    ('Something Merit adds later', True),
])
def test_only_an_annual_reads_its_own_way(kind, major_layout):
    """
    An ad hoc records the same things in the same shape as a major, so the
    test is "not an annual" rather than a list of the kinds that exist today.
    """
    from features.analytics import questions
    assert (questions.inspection_kind(kind) != questions.ANNUAL) is major_layout


# -- the order the blocks are read in ---------------------------------------

def test_the_wall_comes_before_the_finish_found_on_it_on_an_annual():
    order = inspection_form._in_order(
        ['preRepairSurfaceFinish', 'preRepairReading', 'preRepair'], False)
    assert order.index('preRepair') < order.index('preRepairSurfaceFinish')


def test_a_major_keeps_the_order_it_was_signed_off_with():
    assert inspection_form._in_order(
        ['preRepair', 'preRepairReading', 'preRepairSurfaceFinish'], True) == [
        'preRepairSurfaceFinish', 'preRepairReading', 'preRepair']


def test_a_block_nobody_ordered_keeps_merits_own_place_at_the_end():
    order = inspection_form._in_order(
        ['somethingNew', 'preRepair', 'anotherNew'], False)
    assert order[0] == 'preRepair'
    assert order[1:] == ['somethingNew', 'anotherNew']


def test_the_order_spans_both_shapes_merit_stores_blocks_in():
    """
    A wall is one row and a surface finish is a matrix. Drawn as two loops --
    every matrix, then every row -- the order was decided by which shape Merit
    happened to use, so the wall could never come first however it was asked
    for.
    """
    import inspect
    body = inspect.getsource(inspection_form._component_readings)
    assert body.count('for key in _in_order') == 1
    assert 'blocks = {**matrices, **rows}' in body


# -- how many photographs fit across ---------------------------------------

def test_four_photographs_are_sized_to_fill_the_width():
    """
    Sized off the strip, not fixed in pixels, so a narrower or wider window
    still shows whole photographs rather than four and a sliver of a fifth.
    """
    strip = inspection_form.CSS.split('.rec-strip {')[1].split('}')[0]
    assert '--across: 4' in strip
    shot = inspection_form.CSS.split('.rec-shot {')[1].split('}')[0]
    assert 'var(--across)' in shot
    assert '100%' in shot


# -- nought is not always nothing ------------------------------------------

def test_a_grade_of_nought_is_a_reading_not_an_absence():
    """
    Merit's condition 0 means the inspector could not get to it. That is a
    finding about the joint, not a missing value -- and a component nobody
    could reach anywhere would otherwise have had its whole table dropped,
    which reads as "nothing was recorded".
    """
    blocked = {zone: {'id': '0'} for zone in ('A', 'B1', 'B2', 'C')}
    assert inspection_form._worth_showing(blocked)
    assert 'preRepair' in inspection_form._shown_readings(part(preRepair=blocked))


def test_a_grade_merit_never_filled_in_is_still_nothing():
    """`{"id": null}` is an empty wrapper; `{"id": "0"}` is a grade."""
    assert not inspection_form._worth_showing({'id': None})
    assert not inspection_form._worth_showing({'id': ''})
    assert inspection_form._worth_showing({'id': '0'})
    assert inspection_form._worth_showing({'id': 0})


def test_a_dimension_of_zero_is_still_treated_as_not_taken():
    """
    A bore of nought inches is not a measurement. Only grades get the
    benefit of the doubt, because only grades have a meaningful zero.
    """
    assert not inspection_form._worth_showing('0')
    assert not inspection_form._worth_showing('0.000')
    assert not inspection_form._worth_showing({'degree0': {'A': '0', 'B1': '0'}})


def test_the_repair_rule_still_drops_merits_block_of_nulls():
    """The fix must not resurrect the after-repair block on an unrepaired joint."""
    subject = part(
        repairPerformed=True,
        postRepairSurfaceFinish={'pitting': {'A': {'id': None}},
                                 'scoring': {'A': {'id': None}}},
        postRepairReading={'degree0': {'A': '0', 'B1': '0'}})
    assert inspection_form._shown_readings(subject) == {}


def test_the_three_lines_of_the_header_are_evenly_spaced():
    """
    The joint number sat 11px under the eyebrow and 18px above the overall
    condition -- the design's two separate numbers, 9px and 16px, rather than
    one rhythm. One variable, used twice, so they cannot drift apart again.
    """
    style = inspection_form._RECORD_STYLE
    assert '--rec-step:' in style
    title = style.split('.rec-title {')[1].split('}')[0]
    overall = style.split('.rec-overall {')[1].split('}')[0]
    assert 'var(--rec-step)' in title
    assert 'var(--rec-step)' in overall
    for hard in ('margin: 9px', 'margin-top: 16px'):
        assert hard not in style
