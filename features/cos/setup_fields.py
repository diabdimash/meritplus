"""
The two bands every generated certificate shares: who for, and what document.

Customer and rig build the certificate number; template, numbering and output
say what is written. The number this run will produce is drawn under them as
they are chosen.
"""

from datetime import datetime
from html import escape

from nicegui import ui

from features.cos import codes, templates
from features.cos.codes_editor import _edit_codes
from features.cos.generator import COSGenerator
from features.cos.merit_names import (_customer_names_in_merit,
                                      _known_and_merit, _merit_sites,
                                      _name_field, _site_for)
from features.cos.state import CosState
from features.cos.templates_dialog import _manage_templates
from ui.controls import hint, row


def _common_fields(state: CosState):
    """
    What every certificate on this run shares.

    Customer and rig are the two the certificate number is built from, so they
    are pickers over the codes dictionary rather than free text: a certificate
    number is never built from a name this app has no code for, and typing one
    that is nearly right is the way to find that out too late.
    """
    with row('Customer'):
        with ui.row().classes('w-full items-center gap-1 no-wrap') \
                .props('data-tour=cos-customer'):
            # A customer need not be in Merit at all. Merit holds accounts,
            # and an account is opened when somebody gets round to it; a
            # certificate is written for whoever the work was done for. Any
            # name can be typed, and what it needs is a code, which the
            # preview underneath asks for by name when it has none.
            state.customer = _name_field(
                _known_and_merit(codes.customers(),
                                 _customer_names_in_merit())) \
                .classes('flex-1 min-w-0')
            ui.button(icon='tune', on_click=lambda: _edit_codes(state)) \
                .props('flat dense size=sm data-tour=cos-codes') \
                .tooltip('Edit the customer and rig codes')
        state.customer_note = hint()

    with row('Rig'):
        # No free text. A rig that is not a Merit site has no joints to fill
        # from and nothing to file a certificate against, so a name typed here
        # could only fail later and less clearly.
        state.rig = ui.select(
            options=_known_and_merit(codes.rigs(), _merit_sites()),
            with_input=True) \
            .props('outlined dense hide-bottom-space use-input options-dense '
                   'data-tour=cos-rig') \
            .classes('w-full')
        state.rig_note = hint()

        def describe_rig():
            chosen = state.rig.value or ''
            if chosen and not _site_for(chosen):
                # An entry left from when a code was keyed on a rig rather than
                # on one of its sites. It builds a certificate number and then
                # finds no joints, which is the worst of both.
                state.rig_note.text = (
                    f'No Merit site is named {chosen}. Point this code at one '
                    f'of Merit’s own sites, or joints cannot be filled or '
                    f'filed against it.')
            else:
                state.rig_note.text = ''
        state.rig.on_value_change(lambda _event: describe_rig())
        describe_rig()

    with row('Riser type'):
        state.riser_type = ui.input() \
            .props('outlined dense hide-bottom-space data-tour=cos-riser') \
            .classes('w-full')

    with row('Project no'):
        state.project = ui.input() \
            .props('outlined dense hide-bottom-space').classes('w-full')



def _document_fields(state: CosState):
    """
    The template, the numbering and what comes out.

    Numbering sits here rather than with the customer because it is part of the
    certificate's identity rather than part of the job: the year and revision on
    a reissue change while the customer and the rig do not.
    """
    with row('Template'):
        generator = COSGenerator()
        offered = templates.names()
        with ui.row().classes('w-full items-center no-wrap gap-2') \
                .props('data-tour=cos-template'):
            state.template = ui.select(
                options=offered or ['No template found'],
                value=offered[0] if offered else None) \
                .props('outlined dense hide-bottom-space options-dense') \
                .classes('w-full')
            ui.button(icon='folder_open',
                      on_click=lambda: _manage_templates(state)) \
                .props('flat dense data-tour=cos-templates') \
                .style('color: var(--text-faint);') \
                .tooltip('Add or remove certificate templates')

    with row('Numbering'):
        with ui.row().classes('items-center gap-2 no-wrap') \
                .props('data-tour=cos-numbering'):
            hint('Year')
            state.year = ui.number(value=datetime.now().year, format='%d') \
                .props('outlined dense hide-bottom-space').style('width: 76px;')
            hint('Revision')
            state.revision = ui.number(value=1, min=1, format='%d') \
                .props('outlined dense hide-bottom-space').style('width: 62px;')
        state.number_note = ui.element('div').style('margin-top: 6px;')

    with row('Output'):
        with ui.row().classes('items-center gap-4 no-wrap') \
                .props('data-tour=cos-formats'):
            state.pdf = ui.checkbox('PDF', value=True).props('dense') \
                .style('font-size: 0.82rem; margin-left: -7px;')
            state.word = ui.checkbox('Word', value=False).props('dense') \
                .style('font-size: 0.82rem;')

    def describe():
        _example_number(state, state.number_note)
    for source_control in (state.customer, state.rig,
                           state.year, state.revision):
        source_control.on_value_change(lambda _event: describe())
    describe()
    # Held so saving a code can ask for the preview again. Adding the code a
    # message asked for and then being shown the same message is the page
    # telling you it has not noticed.
    state.describe_number = describe


def _example_number(state: CosState, into):
    """
    The shape of the number this run will produce, drawn rather than described.

    Written as the number itself, with the parts that are fixed for the whole
    run in the accent and the two that come from each joint left as their own
    names. Read that way it is checkable at a glance: the customer code, the
    rig, and the year and revision at the end are exactly the four things that
    are wrong when a batch of certificates is wrong.
    """
    into.clear()
    with into:
        try:
            customer = codes.customer_code(state.customer.value or '')
            rig = codes.rig_code(state.rig.value or '')
            year = int(state.year.value or datetime.now().year)
            revision = int(state.revision.value or 1)
        except codes.UnknownCode as exc:
            ui.label(str(exc)).classes('form-hint') \
                .style('margin-top: 0; color: var(--caution);')
            return
        except (TypeError, ValueError):
            return

        with ui.element('div').classes('number-preview'):
            ui.html(_number_preview_html(customer, rig, year, revision))


def _number_preview_html(customer: str, rig: str, year: int,
                         revision: int) -> str:
    """
    The example number as markup, its fixed parts escaped.

    The codes come from the dictionary, which any signed-in user can edit and
    every user's page draws. codes.py checks they are letters and digits when
    they are saved and when they are read, and they are escaped here as well:
    markup that is safe only because another file checked its input stops being
    safe the day that check is loosened.
    """
    fixed = escape(f'{customer}-{rig}-', quote=True)
    tail = escape(f'-{year % 100:02d}-{revision}', quote=True)
    return (f'<span class="np-set">{fixed}</span>'
            f'<span class="np-var">joint</span>'
            f'<span class="np-set">-</span>'
            f'<span class="np-var">serial</span>'
            f'<span class="np-set">{tail}</span>')
