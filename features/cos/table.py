"""
The joints panel: the sheet as a table, every cell editable, every row tickable.
"""

from datetime import datetime
from typing import Dict, List, Optional

from nicegui import ui

from config.settings import settings
from features.cos import fill, reader, sheet
from features.cos.gate import DATE_COLUMNS, _missing_for
from features.cos.state import ACCENT, CosState, TablePanel, _redraw_actions

#: The sheet columns, in sheet order, with the share of the width each takes.
#: Proportional rather than fixed, so the table fills the panel instead of
#: ending in a band of nothing, and widened by how much each actually holds: a
#: certificate number is thirty characters and a buoyancy rating is five.
#: Each carries a floor as well as a share. Without one, a narrow window
#: squeezed the certificate number to 200px and cut it off, which is the one
#: column nobody can afford to read half of; with one the table scrolls instead.
SHOWN = [('certNum', 'Certificate number', 'minmax(250px, 2.5fr)'),
         ('SerialNum', 'Serial', 'minmax(120px, 1.5fr)'),
         ('RFID', 'RFID', 'minmax(56px, 0.7fr)'),
         ('CustomerRefNum', 'Reference', 'minmax(84px, 1fr)'),
         ('BuoyRating', 'Buoyancy', 'minmax(70px, 0.85fr)'),
         ('Zones', 'Zones', 'minmax(104px, 1.2fr)'),
         ('IssueDate', 'Inspected', 'minmax(84px, 1fr)'),
         ('NextInspectDate', 'Next by', 'minmax(84px, 1fr)')]

#: A checkbox at the front and a flag at the end. The flag is at the end
#: because a column of ticks down the left says only that most rows are fine,
#: which is the default; the checkbox is at the front because it is the one
#: thing in the row that is pressed rather than read.
SHEET_COLS = ('26px ' + ' '.join(width for _, _, width in SHOWN)
              + ' 22px 24px 26px')


def _table_panel(state: CosState) -> TablePanel:
    with ui.element('div').classes('panel w-full') \
            .props('data-tour=cos-joints'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            heading = ui.label('Joints').classes('panel-header') \
                .style('padding: 0; border: none;')
            counts = ui.label().style('font-size: 0.76rem; color: var(--text-muted);')
        body = ui.column().classes('w-full gap-0 sheet-body') \
            .style(f'--sheet-cols: {SHEET_COLS};')
    return TablePanel(heading=heading, counts=counts, body=body)


def _counts_text(state: CosState) -> str:
    rows, problems = state.rows, state.problems
    chosen = _chosen(state)
    joints = 'joint' if len(rows) == 1 else 'joints'
    text = (f'{len(rows)} {joints}' if len(chosen) == len(rows)
            else f'{len(chosen)} of {len(rows)} selected')
    short = sum(1 for entry in rows if _missing_for(entry))
    if short:
        text += f', {short} cannot be certified yet'
    elif problems:
        text += f', {len(problems)} need a look'
    return text


def _render_table(state: CosState):
    table = state.table
    if not table:
        return
    body = table.body
    body.clear()

    rows = state.rows
    problems = state.problems
    table.counts.text = _counts_text(state)

    if not rows:
        with body:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('table_rows').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('No joints yet. Add one, or upload a spreadsheet.') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
        return

    with body:
        with ui.element('div').classes('sheet-head'):
            everything = ui.checkbox(
                value=len(state.selected) == len(rows)).props('dense') \
                .tooltip('Select every joint')
            everything.on_value_change(
                lambda event: _select_all(state, event.value))
            for _, title, _ in SHOWN:
                ui.label(title)
            ui.label()
            ui.label()
            ui.label()

        for index, entry in enumerate(rows):
            _table_row(state, index, entry, problems.get(index))


def _add_row(state: CosState):
    """
    One more joint, typed rather than uploaded.

    Selected as it is added: a row added by hand is a row somebody is about to
    work on, and leaving it unticked would leave it out of the very next thing
    they press.
    """
    state.rows.append(sheet.blank_row())
    state.selected.add(len(state.rows) - 1)
    _render_table(state)
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _remove_row(state: CosState, index: int):
    """
    Drop a joint.

    The selection and the notes about what could not be filled are both held by
    position, so both are rebuilt around the gap rather than left pointing at
    whatever moved up into it.
    """
    if not 0 <= index < len(state.rows):
        return
    state.rows.pop(index)
    state.selected = {position - (1 if position > index else 0)
                         for position in state.selected if position != index}
    state.problems = {position - (1 if position > index else 0): value
                         for position, value in state.problems.items()
                         if position != index}
    _render_table(state)
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _select_all(state: CosState, wanted: bool):
    state.selected = set(range(len(state.rows))) if wanted else set()
    _render_table(state)
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _toggle_row(state: CosState, index: int, wanted: bool):
    if wanted:
        state.selected.add(index)
    else:
        state.selected.discard(index)
    counts = state.table.counts if state.table else None
    if counts:
        counts.text = _counts_text(state)
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _chosen(state: CosState) -> List[int]:
    """
    The rows the buttons act on, in sheet order.

    Every joint is ticked when a sheet loads, so this is normally all of them.
    Indices past the end are dropped rather than trusted: the selection is held
    by position, and a shorter sheet loaded over a longer one would otherwise
    carry selections for rows that no longer exist.
    """
    return sorted(index for index in state.selected
                  if index < len(state.rows))


def _table_row(state: CosState, index: int, entry: Dict,
               problems: Optional[List[str]]):
    """
    One joint, every cell editable.

    Merit is right about most joints and wrong about some, and the person
    generating the certificates knows which. Editing a cell here is the only
    alternative to going back to Excel, fixing it, and uploading again.

    Cells are borderless until pointed at, so a sheet that is usually read
    rather than typed into does not look like a wall of boxes.
    """
    missing = _missing_for(entry)
    classes = 'sheet-row'
    if problems:
        classes += ' flagged'
    elif missing:
        classes += ' short'
    cells = {}
    with ui.element('div').classes(classes) as line:
        ticked = ui.checkbox(value=index in state.selected).props('dense')
        ticked.on_value_change(
            lambda event, i=index: _toggle_row(state, i, event.value))

        for name, _, _ in SHOWN:
            value = entry.get(name)
            if isinstance(value, datetime):
                value = fill.format_date(value)
            # on_change rather than a blur handler. A blur handler reads the
            # Python side value, which only holds what was typed once the
            # client has sent the model update, so an edit followed quickly by
            # a button press could be written back stale. The debounce keeps
            # this from being one round trip per keystroke across 350 cells.
            cell = ui.input(value=str(value or '')) \
                .props('dense borderless hide-bottom-space debounce=400') \
                .classes('sheet-cell w-full')
            cells[name] = cell
            cell.on_value_change(
                lambda event, i=index, n=name, c=cell:
                _write_cell(state, i, n, event.value, c, cells, line))

        # Straight to the joint in Merit, once a fill has found which one it is.
        with ui.element('div'):
            riser_id = entry.get('_riser_id')
            if riser_id:
                with ui.link(target=settings.MERIT_RISER_URL.format(id=riser_id),
                             new_tab=True).classes('no-underline') \
                        .style('line-height: 0;') \
                        .tooltip('Open this joint in Merit'):
                    ui.icon('open_in_new').classes('text-sm') \
                        .style(f'color: {ACCENT};')

        with ui.element('div'):
            if problems:
                ui.icon('error_outline').classes('text-sm') \
                    .style('color: var(--caution);').tooltip('\n'.join(problems))
            elif missing:
                ui.icon('block').classes('text-sm') \
                    .style('color: var(--critical);') \
                    .tooltip('No certificate can be written: this joint has no '
                             + ', no '.join(missing))

        with ui.element('div'):
            ui.button(icon='close',
                      on_click=lambda i=index: _remove_row(state, i)) \
                .props('flat dense size=xs') \
                .style('color: var(--text-faint);') \
                .tooltip('Remove this joint')


def _write_cell(state: CosState, index: int, name: str, value, cell,
                cells=None, line=None):
    """
    Put an edited cell back into the row it came from.

    A date goes back as a date, so it reaches the workbook as one and the Word
    template formats it the same way it formats every other date. Text that is
    not a date the template recognises is left as typed rather than guessed at,
    and shows as typed, which is the signal that it will not be read as a date.
    """
    raw = str(value or '').strip()
    if index >= len(state.rows):
        return

    if name in DATE_COLUMNS and raw:
        parsed = reader.parse_date(raw)
        state.rows[index][name] = parsed if parsed else raw
    else:
        state.rows[index][name] = raw

    # Zones follow the buoyancy rating, in the table as much as in a fill.
    # Editing a joint from slick to ten thousand feet and leaving it certified
    # for every zone would licence exactly what the rule exists to prevent.
    if name == 'BuoyRating':
        zones = fill.zones_for(raw)
        state.rows[index]['Zones'] = zones
        if cells and 'Zones' in cells:
            cells['Zones'].value = zones
            cells['Zones'].classes(add='edited')

    cell.classes(add='edited')

    # Whether the row can be certified changes as it is typed into, so the mark
    # that says it cannot has to change with it. Only this row is redrawn: a
    # full redraw on every keystroke would take the focus out of the cell being
    # typed in.
    if line is not None and index not in state.problems:
        line.classes(remove='short')
        if _missing_for(state.rows[index]):
            line.classes(add='short')

    counts = state.table.counts if state.table else None
    if counts:
        counts.text = _counts_text(state)
