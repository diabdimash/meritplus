"""
The window for editing the two dictionaries a certificate is named from.
"""

from typing import List

from nicegui import ui

from features.cos import codes
from features.cos.merit_names import (_customer_names_in_merit,
                                      _known_and_merit, _merit_sites,
                                      _name_field, _rigs_in_merit)
from features.cos.state import ACCENT, CosState


def _edit_codes(state: CosState):
    """
    Edit the two dictionaries a certificate is named from.

    Every entry is editable where it sits. The first version could only add and
    delete, so correcting one character of a code meant removing the entry and
    typing it again from memory, and the name is the part that must not be
    retyped: it is what the site search runs on.
    """
    # Built fresh each time, so the last one goes. Without this, opening the
    # dictionary ten times leaves ten dialogs in the page, each holding its own
    # copy of the tables and its own handlers.
    previous, state.codes_dialog = state.codes_dialog, None
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    current = codes.all_codes()
    tables = {'customers': dict(current['customers']),
              'rigs': dict(current['rigs'])}
    redraw = {}

    with ui.dialog() as dialog, ui.card().classes('p-0') \
            .style('width: 720px; max-width: 94vw;') \
            .props('data-tour=cos-codes-window'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap') \
                    .style('padding: 16px 22px 14px;'
                           'border-bottom: 1px solid var(--border);'):
                ui.label('Certificate number codes') \
                    .style('font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close) \
                    .props('flat dense size=sm data-tour=cos-codes-close') \
                    .style('color: var(--text-faint);')

            with ui.column().classes('w-full gap-0') \
                    .style('padding: 4px 22px 8px; max-height: 62vh;'
                           'overflow-y: auto;'):
                _code_section(tables, 'customers', 'Customers',
                              'Customer', '1001', redraw,
                              _customer_names_in_merit())

                suggestions = ui.element('div').classes('w-full')
                _code_section(tables, 'rigs', 'Rigs',
                              'Site in Merit', 'DAQ', redraw,
                              _merit_sites(), extra=suggestions, fixed=True)

            with ui.row().classes('w-full items-center justify-end gap-2') \
                    .style('padding: 14px 22px 16px;'
                           'border-top: 1px solid var(--border);'):
                ui.button('Cancel', on_click=dialog.close) \
                    .props('flat no-caps dense').style('color: var(--text-muted);')

                def keep():
                    # Checked again here, not only as each is typed: a code
                    # edited in its row is held as typed, and nothing is
                    # written while any of them could not be a number.
                    try:
                        codes.save(tables['customers'], tables['rigs'])
                    except codes.InvalidCode as exc:
                        ui.notify(str(exc), type='warning', multi_line=True)
                        return
                    state.customer.options = _known_and_merit(
                        tables['customers'], _customer_names_in_merit())
                    state.customer.update()
                    state.rig.options = _known_and_merit(
                        tables['rigs'], _merit_sites())
                    state.rig.update()
                    if state.describe_number:
                        state.describe_number()
                    dialog.close()
                    ui.notify('Codes saved', type='positive')
                ui.button('Save codes', on_click=keep) \
                    .props('unelevated no-caps dense') \
                    .style(f'background: {ACCENT}; padding: 0 18px; height: 32px;')

    state.codes_dialog = dialog
    dialog.open()


def _code_section(tables: dict, kind: str, title: str, name_hint: str,
                  code_example: str, redraw: dict, choices: List[str],
                  extra=None, fixed: bool = False):
    """
    One dictionary: a heading that counts it, its entries, and a row to add to.

    The name comes from Merit where Merit has it, because that name is what the
    site search runs on and a code attached to anything else finds no joints.
    It is a plain field rather than a list, so a customer Merit has never heard
    of can still be named: an account is opened when somebody gets round to it,
    and a certificate is written for whoever the work was done for.
    """
    with ui.row().classes('w-full items-baseline gap-2 no-wrap') \
            .style('padding: 16px 0 4px;'):
        ui.label(title).classes('section-label').style('margin-bottom: 0;')
        count = ui.label().style('font-size: 0.72rem; color: var(--text-faint);')

    with ui.element('div').classes('code-head'):
        ui.label('Name')
        ui.label('Prints as')
        ui.label('Code')
        ui.label()

    listing = ui.column().classes('w-full gap-0')

    with ui.element('div').classes('code-add'):
        if fixed:
            # A rig has to be a site Merit holds, so this list is the whole of
            # what a code can be attached to.
            name_input = ui.select(options=sorted(choices), with_input=True,
                                   label=name_hint) \
                .props('outlined dense hide-bottom-space use-input '
                       'options-dense').classes('w-full')
        else:
            name_input = _name_field(choices, name_hint).classes('w-full')
        label_input = ui.input(placeholder='same') \
            .props('outlined dense hide-bottom-space').classes('w-full') \
            .tooltip('What the certificate prints, if not the name on the left')
        code_input = ui.input(placeholder=code_example) \
            .props('outlined dense hide-bottom-space').classes('w-full')

        def add():
            name = (name_input.value or '').strip()
            code = (code_input.value or '').strip()
            if not name:
                ui.notify('Give it a name', type='warning')
                return
            if not code:
                ui.notify(f'{name} needs a code', type='warning')
                return
            try:
                code = codes.check_code(code, name)
            except codes.InvalidCode as exc:
                ui.notify(str(exc), type='warning', multi_line=True)
                return
            tables[kind][name] = codes.Code(
                code=code, label=(label_input.value or '').strip() or name)
            name_input.value = None
            label_input.value = ''
            code_input.value = ''
            draw()
            if 'suggest' in redraw:
                redraw['suggest']()
        ui.button(icon='add', on_click=add).props('flat dense') \
            .style(f'color: {ACCENT};').tooltip('Add')

    if extra is not None:
        _merit_suggestions(tables, redraw, extra)

    def draw():
        listing.clear()
        count.text = f'{len(tables[kind])}'
        with listing:
            if not tables[kind]:
                ui.label('Nothing here yet.').classes('code-empty')
                return
            for name in sorted(tables[kind]):
                _code_row(tables, kind, name, draw, redraw)

    redraw[kind] = draw
    draw()


def _code_row(tables: dict, kind: str, name: str, draw, redraw):
    """
    One entry, editable where it sits.

    The name is not editable. It is the key, it is what the site search runs
    on, and changing it in place would silently orphan the entry rather than
    rename it; remove it and add it back under the name that is wanted.
    """
    entry = tables[kind][name]

    def revise(label=None, code=None):
        held = tables[kind][name]
        tables[kind][name] = codes.Code(
            code=(code if code is not None else held.code).strip() or held.code,
            label=(label if label is not None else held.label).strip() or name)

    with ui.element('div').classes('code-row'):
        ui.label(name).classes('code-name').tooltip(name)

        printed = ui.input(value='' if entry.label == name else entry.label,
                           placeholder='same') \
            .props('dense borderless hide-bottom-space debounce=300') \
            .classes('code-cell')
        printed.on_value_change(lambda event: revise(label=event.value or name))

        code_cell = ui.input(value=entry.code) \
            .props('dense borderless hide-bottom-space debounce=300') \
            .classes('code-cell code-strong')
        def recode(event):
            revise(code=event.value)
            # Said as it is typed, so the warning on Save is not the first
            # anyone hears of it.
            try:
                codes.check_code(tables[kind][name].code, name)
            except codes.InvalidCode as exc:
                ui.notify(str(exc), type='warning', multi_line=True)
        code_cell.on_value_change(recode)

        def drop():
            tables[kind].pop(name, None)
            draw()
            redraw.get('suggest', lambda: None)()
        ui.button(icon='close', on_click=drop).props('flat dense size=xs') \
            .style('color: var(--text-faint);').tooltip(f'Remove {name}')


def _merit_suggestions(tables: dict, redraw: dict, holder):
    """
    Rigs whose code Merit already publishes in its own site names.

    "Deepwater Luanda (DSL) - Onshore" says the code is DSL. Reading that is not
    a guess; offering it rather than applying it is, because the certificate
    number depends on it.
    """
    found = _rigs_in_merit()

    def offer():
        missing = {name: entry for name, entry in found.items()
                   if name not in tables['rigs']}
        holder.clear()
        if not missing:
            return
        with holder:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 8px 0 0;'):
                ui.icon('lightbulb_outline').classes('text-sm') \
                    .style('color: var(--text-faint);')
                ui.label('One more rig carries a code in Merit’s own site '
                         'names' if len(missing) == 1 else
                         f'{len(missing)} more rigs carry a code in '
                         f'Merit’s own site names') \
                    .style('font-size: 0.74rem; color: var(--text-muted);')

                def adopt():
                    tables['rigs'].update(missing)
                    redraw['rigs']()
                    offer()
                ui.button('Add them', on_click=adopt) \
                    .props('flat dense no-caps size=sm') \
                    .style(f'color: {ACCENT};')

    redraw['suggest'] = offer
    offer()
