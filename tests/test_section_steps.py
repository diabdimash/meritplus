"""
The number beside a band heading, and whether it has been earned.

The circle is filled when its band has been answered and grey until then,
so a form read top to bottom shows how far somebody has got. It first went
on to these pages drawn filled regardless, which made every band on COS,
Databook and Disposition claim to be done from the moment the page opened.

The bands are checked through each page's own `_draw_steps`, against a
state made of stand-ins, because what is being tested is which question
each band asks rather than how it draws the answer.
"""
import pytest

from features.cos import steps as cos_steps
from features.cos.state import CosState
from features.databook import page as databook_page
from features.disposition import page as disposition_page
from ui import controls


class Held:
    """The element a page writes its number into."""

    def __init__(self):
        self.content = ''

    @property
    def done(self) -> bool:
        assert 'ndt-step' in self.content, 'nothing drawn'
        return 'todo' not in self.content


class Value:
    """A control that has a value and nothing else."""

    def __init__(self, value=None):
        self.value = value


# -- the marker itself ---------------------------------------------------

def test_the_circle_is_grey_until_the_band_has_been_answered():
    assert 'ndt-step todo' in controls.step_html(2, False)
    assert controls.step_html(2, True) == '<span class="ndt-step">2</span>'


def test_a_band_hands_back_the_element_its_number_lives_in():
    """So a page can fill the circle in later without redrawing the band."""
    from page_tree import drawn
    held = {}
    made = drawn(lambda: held.update(
        numbered=controls.section('Which rig', step=2),
        plain=controls.section('Notes')))
    spot = held['numbered']
    assert spot.content == controls.step_html(2, False), 'grey to begin with'
    assert spot in made.all(), 'and it is the circle on the page'
    spot.content = controls.step_html(2, True)
    assert 'todo' not in made.markup()
    assert held['plain'] is None, 'no number, nothing to hand back'
    assert 'Which rig' in made.words() and 'Notes' in made.words()


# -- Databook ------------------------------------------------------------

def _databook_state(rig=None, rows=()):
    return {'site': Value(rig), 'rows': list(rows),
            'steps': {'rig': Held(), 'files': Held()}}


def test_databook_wants_a_rig_and_then_some_files():
    state = _databook_state()
    databook_page._draw_steps(state)
    assert not state['steps']['rig'].done
    assert not state['steps']['files'].done

    state['site'].value = 'a-rig'
    databook_page._draw_steps(state)
    assert state['steps']['rig'].done
    assert not state['steps']['files'].done, 'no files yet'

    state['rows'].append({'status': 'new'})
    databook_page._draw_steps(state)
    assert state['steps']['files'].done


def test_databook_has_filed_when_every_file_is_in_merit():
    assert not databook_page._filed_everything({'rows': []}), 'nothing to file'
    part = {'rows': [{'status': 'filed'}, {'status': 'matched'}]}
    assert not databook_page._filed_everything(part)
    whole = {'rows': [{'status': 'filed'}, {'status': 'filed'}]}
    assert databook_page._filed_everything(whole)


# -- COS -----------------------------------------------------------------

def _cos_state(customer='', rig='', template=None, pdf=False, word=False,
               rows=(), files=()):
    return CosState(customer=Value(customer), rig=Value(rig),
                    template=Value(template), pdf=Value(pdf),
                    word=Value(word), rows=list(rows), files=list(files),
                    steps={key: Held() for key in
                           ('mode', 'common', 'document', 'certificates')})


def test_cos_mode_is_answered_on_arrival_and_says_so():
    """A choice card is always on, so that band is never outstanding."""
    state = _cos_state()
    cos_steps._draw_steps(state)
    assert state.steps['mode'].done


def test_cos_wants_a_customer_and_rig_it_has_codes_for(monkeypatch):
    seen = {'ACME': 'AC', 'RIG': 'RG'}

    def code(name):
        if name not in seen:
            raise cos_steps.codes.UnknownCode('no code for ' + str(name))
        return seen[name]

    monkeypatch.setattr(cos_steps.codes, 'customer_code', code)
    monkeypatch.setattr(cos_steps.codes, 'rig_code', code)

    assert not cos_steps._codes_known(_cos_state())
    assert not cos_steps._codes_known(_cos_state(customer='ACME'))
    # Both typed, but one of them is a name this app cannot number.
    assert not cos_steps._codes_known(_cos_state(customer='ACME', rig='OTHER'))
    assert cos_steps._codes_known(_cos_state(customer='ACME', rig='RIG'))


def test_cos_does_not_hold_the_band_open_for_the_optional_fields(monkeypatch):
    """
    Riser type and project number reach the document as whatever was typed,
    blank included, so waiting for them would be an invented requirement.
    """
    monkeypatch.setattr(cos_steps.codes, 'customer_code', lambda name: 'AC')
    monkeypatch.setattr(cos_steps.codes, 'rig_code', lambda name: 'RG')
    state = _cos_state(customer='ACME', rig='RIG')
    assert state.riser_type is None and state.project is None
    assert cos_steps._codes_known(state)


@pytest.mark.parametrize('template, pdf, word, rows, ready', [
    (None, True, False, [{}], False),
    ('No template found', True, False, [{}], False),
    ('Standard', False, False, [{}], False),
    ('Standard', True, False, [], False),
    ('Standard', True, False, [{}], True),
    ('Standard', False, True, [{}], True),
])
def test_cos_document_needs_a_template_an_output_and_a_list(
        template, pdf, word, rows, ready):
    state = _cos_state(template=template, pdf=pdf, word=word, rows=rows)
    assert cos_steps._document_ready(state) is ready


def test_cos_certificates_band_waits_for_one_that_can_be_filed():
    state = _cos_state(files=[Value()])
    state.files[0].ready = False
    cos_steps._draw_steps(state)
    assert not state.steps['certificates'].done

    state.files[0].ready = True
    cos_steps._draw_steps(state)
    assert state.steps['certificates'].done


# -- Disposition ---------------------------------------------------------

class _Types:
    def __init__(self, on=()):
        self.on = set(on)

    def is_on(self, name):
        return name in self.on


def _disposition_form(sites=None, start='2026-01-01', end='2026-09-22',
                      types=None):
    every = disposition_page.TYPES
    return {'sites': Value(sites), 'start': Value(start), 'end': Value(end),
            'types': _Types(every if types is None else types),
            'steps': {key: Held() for key in
                      ('format', 'inspections', 'detail')}}


def test_disposition_bands_one_and_three_are_answered_by_their_defaults():
    """
    Every choice in them has a default, so there is no moment at which
    either is outstanding -- which is a filled circle telling the truth,
    not the bug this replaced.
    """
    form = _disposition_form()
    disposition_page._draw_steps(form)
    assert form['steps']['format'].done
    assert form['steps']['detail'].done


def test_disposition_waits_for_a_rig_to_report_on():
    form = _disposition_form(sites=[])
    disposition_page._draw_steps(form)
    assert not form['steps']['inspections'].done

    form['sites'].value = ['a-site']
    disposition_page._draw_steps(form)
    assert form['steps']['inspections'].done


def test_disposition_counts_no_types_as_a_band_not_yet_answered():
    """A report over no inspection types is a report over nothing."""
    form = _disposition_form(sites=['a-site'], types=[])
    assert not disposition_page._inspections_chosen(form)


def test_disposition_wants_both_ends_of_the_range():
    for missing in ('start', 'end'):
        form = _disposition_form(sites=['a-site'])
        form[missing].value = ''
        assert not disposition_page._inspections_chosen(form), missing
