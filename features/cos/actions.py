"""
The footer: what the page says, and the buttons for the mode in hand.
"""

from nicegui import ui

from features.cos.downloads import _download_sheet, _download_template
from features.cos.existing import _picked_certificates, _upload
from features.cos.fill_from_merit import _fill
from features.cos.generating import _generate
from features.cos.state import ACCENT, FROM_SHEET, CosState
from features.cos.table import _add_row, _chosen


def _render_actions(state: CosState, panels: dict):
    """
    The buttons that apply to the mode in hand, and only those.

    While something is running they are replaced by what is running. Reading
    Merit for a rig takes a call per joint, which is long enough that a page
    that says nothing gets reloaded, and reloading it throws away the sheet.
    """
    footer = state.footer
    footer.clear()

    if state.busy:
        with footer:
            with ui.element('div').classes('busy'):
                ui.element('div').classes('busy-dot')
                ui.spinner(size='22px').style(f'color: {ACCENT};')
                ui.label(state.busy).classes('busy-text')
                ui.label('Leave the page open').classes('busy-since')
        return

    with footer:
        with ui.row().classes('w-full items-center justify-between '
                              'gap-x-4 gap-y-3 flex-wrap'):
            tone = state.tone
            holder = ui.element('div').classes(f'status status-{tone}') \
                .style('flex: 1 1 260px;')
            if state.message:
                icons = {'neutral': '', 'positive': 'check_circle',
                         'caution': 'error_outline', 'critical': 'cancel'}
                with holder:
                    if icons.get(tone):
                        ui.icon(icons[tone]).classes('text-base')
                    ui.label(state.message)
            state.actions = ui.row() \
                .classes('items-center gap-2 flex-wrap justify-end')

    with state.actions:
        if state.mode == FROM_SHEET:
            has_rows = bool(state.rows)
            chosen = _chosen(state)
            some = len(chosen) if has_rows else 0
            _action('Fill the gaps', 'auto_fix_normal',
                    lambda: _fill(state, panels, overwrite=False), has_rows,
                    'Leave every cell that has something in it') \
                .props('data-tour=cos-fill')
            _action('Fill everything', 'auto_fix_high',
                    lambda: _fill(state, panels, overwrite=True), has_rows,
                    'Recompute every column except the one naming the joint') \
                .props('data-tour=cos-fill-all')
            _action('Add joint', 'add', lambda: _add_row(state), True,
                    'A row to type into, with no spreadsheet') \
                .props('data-tour=cos-add')
            _action('Blank sheet', 'file_download',
                    lambda: _download_template(state), True,
                    'An empty workbook laid out the way this one reads them') \
                .props('data-tour=cos-blank')
            _action('Download sheet', 'download',
                    lambda: _download_sheet(state), has_rows,
                    'The whole workbook, with the gaps closed') \
                .props('data-tour=cos-download-sheet')
            _primary(f'Generate {some} certificates' if some != 1
                     else 'Generate 1 certificate',
                     'play_arrow', lambda: _generate(state, panels), has_rows) \
                .props('data-tour=cos-generate')
        else:
            picked = _picked_certificates(state)
            _primary(f'File {len(picked)} in Merit' if len(picked) != 1
                     else 'File 1 in Merit', 'cloud_upload',
                     lambda: _upload(state, panels), bool(picked)) \
                .props('data-tour=cos-file-certificates')


def _action(label, icon, on_click, enabled: bool, tip: str = ''):
    """
    A secondary action: quiet text, no outline, no icon.

    Four outlined buttons with icons beside a fifth solid one read as five
    equally important things to do. Only one of them is what the page is for.
    """
    button = ui.button(label, on_click=on_click) \
        .props('flat no-caps dense') \
        .style(f'color: {ACCENT}; height: 34px; padding: 0 10px;')
    button.set_enabled(enabled)
    if tip:
        button.tooltip(tip)
    return button


def _primary(label, icon, on_click, enabled: bool):
    button = ui.button(label, icon=icon, on_click=on_click) \
        .props('unelevated no-caps') \
        .style(f'background: {ACCENT}; height: 34px; padding: 0 18px;'
               'margin-left: 6px;')
    button.set_enabled(enabled)
    return button
