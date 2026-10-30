"""
The COS page as somebody uses it, drawn in a NiceGUI client of its own.

The page is composed from a module per panel and holds its state in
features.cos.state.CosState. These draw the whole page, nothing served, and
check what is on it after the things a person does: choosing a mode, picking
a customer and rig, editing a cell, removing a joint, opening a dialog twice.
"""
import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from nicegui import ui
from nicegui.client import Client
from nicegui.page import page as a_page

from config.settings import settings
from core import session, sites
from features.cos import codes, codes_editor, fill, page, sheet, table
from features.cos.state import EXISTING, CosState, _after_change, _say

D = datetime

ROSTER = [
    {'id': '1', 'name': 'Deepwater Aquila', 'account': 'Transocean'},
    {'id': '6', 'name': 'Noble Voyager Offshore', 'account': 'Noble'},
]


def joint(**kw):
    base = dict(sheet.blank_row(), certNum='1001-DAQ-LGS045-2009148310450-26-1',
                SerialNum='20091483-10450', IssueDate=D(2026, 8, 10),
                NextInspectDate=D(2027, 8, 10), BuoyRating='5000')
    base.update(kw)
    return base


@pytest.fixture
def drawn(tmp_path, monkeypatch):
    """The page, drawn for a signed-in browser: (client, state)."""
    monkeypatch.setattr(settings, 'DATA_DIR', tmp_path / 'data')
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', tmp_path / 'outputs')
    monkeypatch.setattr(settings, 'TEMP_DIR', tmp_path / 'outputs' / 'temp')
    target = tmp_path / 'data' / 'cos_codes.json'
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({'customers': {'Transocean': '1001'},
                                  'rigs': {'Deepwater Aquila': 'DAQ',
                                           'Aquila': 'AQU'}}),
                      encoding='utf-8')
    monkeypatch.setattr(codes, 'CODES_FILE', target)
    monkeypatch.setattr(codes, 'LEGACY_CODES_FILE', tmp_path / 'legacy.json')
    codes.reload()
    monkeypatch.setattr(sites, 'roster', lambda: [dict(r) for r in ROSTER])
    monkeypatch.setattr(session, 'current',
                        lambda: SimpleNamespace(id='page-test-' + 'x' * 22))
    monkeypatch.setattr(page, 'require_sign_in', lambda: True)
    monkeypatch.setattr(page, 'app_shell', lambda *a, **k: None)

    held = {}
    real_build = page._build

    def build(state):
        held['state'] = state
        return real_build(state)

    monkeypatch.setattr(page, '_build', build)
    client = Client(a_page(''), request=None)
    with client:
        with ui.element('div'):
            page.create_cos_page()
            yield client, held['state']
    codes.reload()


def elements(client, kind=None, cls=None):
    return [e for e in client.elements.values()
            if (kind is None or isinstance(e, kind))
            and (cls is None or cls in list(e.classes))]


def texts(client):
    return [getattr(e, 'text', None) for e in client.elements.values()]


# -- the state ---------------------------------------------------------------

def test_a_misspelt_key_fails_where_it_is_written_and_where_it_is_read():
    state = CosState()
    with pytest.raises(AttributeError):
        state.selcted = {0}
    with pytest.raises(AttributeError):
        state.selcted


def test_each_state_starts_with_its_own_collections():
    one, other = CosState(), CosState()
    one.rows.append({})
    one.selected.add(0)
    assert other.rows == [] and other.selected == set()


def test_the_page_holds_its_state_as_the_dataclass(drawn):
    _client, state = drawn
    assert isinstance(state, CosState)
    assert state.owner.startswith('page-test-')
    assert state.panels and state.table and state.results and state.footer


# -- the two modes -------------------------------------------------------------

def test_only_the_mode_in_hand_is_on_screen(drawn):
    client, state = drawn
    panels = state.panels
    assert panels['setup'].visible and panels['table'].visible
    assert not panels['existing'].visible

    state.mode_cards.select(EXISTING)

    assert state.mode == EXISTING
    assert panels['existing'].visible
    assert not panels['setup'].visible and not panels['table'].visible
    assert 'File 0 in Merit' in texts(client)


# -- the footer ----------------------------------------------------------------

def test_the_generate_button_counts_what_is_ticked(drawn):
    client, state = drawn
    state.rows = [joint(), joint(), joint()]
    state.selected = {0, 2}
    _after_change(state)
    assert 'Generate 2 certificates' in texts(client)

    table._toggle_row(state, 2, False)
    assert 'Generate 1 certificate' in texts(client)


def test_what_the_footer_says_survives_its_redraw(drawn):
    client, state = drawn
    _say(state, 'Something to say', 'caution')
    _after_change(state)
    holder, = elements(client, cls='status-caution')
    assert 'Something to say' in texts(client)
    assert holder.id in {e.parent_slot.parent.id for e in elements(client)
                         if getattr(e, 'text', None) == 'Something to say'}


# -- the number preview --------------------------------------------------------

def test_the_number_preview_follows_the_customer_and_the_rig(drawn):
    client, state = drawn
    state.customer.value = 'Transocean'
    state.rig.value = 'Deepwater Aquila'
    previews = [e.content for e in elements(client, ui.html)
                if e.parent_slot.parent.parent_slot.parent is state.number_note]
    assert previews and '1001-DAQ-' in previews[-1]
    assert state.rig_note.text == ''

    state.rig.value = 'Noble Voyager Offshore'
    assert 'Noble Voyager Offshore' in ' '.join(
        str(t) for t in texts(client) if t), 'the missing code is named'


def test_a_code_keyed_on_a_rig_rather_than_a_site_says_so(drawn):
    _client, state = drawn
    state.rig.value = 'Aquila'
    assert state.rig_note.text.startswith('No Merit site is named Aquila.')
    state.rig.value = 'Deepwater Aquila'
    assert state.rig_note.text == ''


# -- the table -----------------------------------------------------------------

def _cells(client):
    return elements(client, ui.input, cls='sheet-cell')


def test_editing_the_buoyancy_rewrites_the_zones(drawn):
    client, state = drawn
    state.rows = [joint(Zones='')]
    state.selected = {0}
    _after_change(state)
    cells = _cells(client)
    buoyancy, zones = cells[4], cells[5]

    buoyancy.value = 'Slick'

    assert state.rows[0]['BuoyRating'] == 'Slick'
    assert state.rows[0]['Zones'] == fill.zones_for('Slick') == zones.value
    assert 'edited' in list(zones.classes) and 'edited' in list(buoyancy.classes)


def test_a_date_typed_into_the_table_is_kept_as_a_date(drawn):
    client, state = drawn
    state.rows = [joint()]
    _after_change(state)
    line, = elements(client, cls='sheet-row')
    assert 'short' not in list(line.classes)

    _cells(client)[6].value = 'TBC'
    assert state.rows[0]['IssueDate'] == 'TBC'
    assert 'short' in list(line.classes), 'it cannot be certified now'

    _cells(client)[6].value = '11-Aug-26'
    assert state.rows[0]['IssueDate'] == D(2026, 8, 11)
    assert 'short' not in list(line.classes)


def test_removing_a_joint_moves_its_neighbours_ticks_and_notes_up(drawn):
    client, state = drawn
    state.rows = [joint(SerialNum='a'), joint(SerialNum='b'),
                  joint(SerialNum='c')]
    state.selected = {0, 2}
    state.problems = {2: ['not on that site']}
    _after_change(state)

    table._remove_row(state, 0)

    assert [r['SerialNum'] for r in state.rows] == ['b', 'c']
    assert state.selected == {1}
    assert state.problems == {1: ['not on that site']}
    assert len(elements(client, cls='sheet-row')) == 2
    assert '1 of 2 selected, 1 need a look' == state.table.counts.text


# -- dialogs -------------------------------------------------------------------

def test_a_dialog_opened_again_replaces_the_one_before(drawn):
    client, state = drawn
    codes_editor._edit_codes(state)
    first = state.codes_dialog
    codes_editor._edit_codes(state)
    assert state.codes_dialog is not first
    assert elements(client, ui.dialog) == [state.codes_dialog]


# -- the tour ------------------------------------------------------------------

def test_the_tour_lights_what_the_page_draws(drawn):
    from features.cos import tour
    from tour_check import missing
    client, _state = drawn
    made = SimpleNamespace(all=lambda: list(client.elements.values()))
    assert missing(made, tour.STEPS) == []


def test_the_windows_the_tour_opens_draw_what_it_lights_and_save_nothing(
        drawn, monkeypatch):
    from core import api_client
    from features.cos import templates_dialog, tour
    from tour_check import found
    client, state = drawn

    def refused(*_a, **_k):
        raise AssertionError('opening a window must not save or reach Merit')
    monkeypatch.setattr(codes, 'save', refused)
    monkeypatch.setattr(api_client, 'MeritAPIClient', refused)

    made = SimpleNamespace(all=lambda: list(client.elements.values()))
    opens = {'[data-tour="cos-codes"]': codes_editor._edit_codes,
             '[data-tour="cos-templates"]': templates_dialog._manage_templates}
    windows = [s for s in tour.STEPS if s.show in opens]
    assert len(windows) == 2
    for step in windows:
        assert not found(made, step.target)
        opens[step.show](state)
        assert found(made, step.target) and found(made, step.hide), step.title


def test_switching_mode_for_the_tour_keeps_the_joints_and_the_fields(drawn):
    from features.cos.state import FROM_SHEET
    client, state = drawn
    state.rows = [joint(SerialNum='a'), joint(SerialNum='b')]
    state.selected = {1}
    _after_change(state)
    state.customer.value = 'Transocean'

    state.mode_cards.select(EXISTING)
    state.mode_cards.select(FROM_SHEET)

    assert [r['SerialNum'] for r in state.rows] == ['a', 'b']
    assert state.selected == {1} and state.customer.value == 'Transocean'
    assert len(elements(client, cls='sheet-row')) == 2


def test_the_tour_examples_are_drawn():
    from features.cos import tour
    samples = [s for s in tour.STEPS if s.sample]
    assert len(samples) == 2
    for step in samples:
        assert 'COS Letter_' in step.sample_html() or \
            'Filing' in step.sample_html()
        assert step.sample_html().strip()
    run, window = samples
    # The run is drawn in the Output panel itself, and nothing in it can be
    # reached from the keyboard; the window only opens as one, so its
    # example stays in the card.
    assert run.sample_at == tour.OUTPUT and not window.sample_at
    html = run.sample_html()
    assert 'Download all (4)' in html and 'File 2 in Merit' in html
    assert html.count('<button') == html.count('tabindex="-1"') - \
        html.count('q-checkbox ')
