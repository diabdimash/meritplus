"""
The window for adding and removing the Word templates certificates come from.
"""

from nicegui import events, ui

from config.settings import settings
from core import files
from core.logger import logger
from features.cos import templates
from features.cos.downloads import _size_of
from features.cos.state import ACCENT, CosState, _say
from ui.controls import hint


def _refresh_templates(state: CosState):
    """Put the picker back in step with what is on disk."""
    offered = templates.names()
    picker = state.template
    if not picker:
        return
    picker.options = offered or ['No template found']
    if picker.value not in offered:
        picker.value = offered[0] if offered else None
    picker.update()


def _manage_templates(state: CosState):
    """
    Add and remove the Word templates a certificate is generated from.

    Two kinds, and the difference is not cosmetic. One that ships with the
    application comes back with every deploy, so removing it hides it rather
    than deleting it. One added here is written to the data directory, which a
    deployment points at a volume, and removing it deletes it.
    """
    previous, state.templates_dialog = state.templates_dialog, None
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    body = {}

    with ui.dialog() as dialog, ui.card().classes('p-0').style(
            'width: 660px; max-width: 94vw;') \
            .props('data-tour=cos-templates-window'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap').style(
                    'padding: 16px 22px 14px; border-bottom: 1px solid var(--border);'):
                ui.label('Certificate templates').style(
                    'font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close).props(
                    'flat dense size=sm data-tour=cos-templates-close') \
                    .style('color: var(--text-faint);')

            listing = ui.column().classes('w-full gap-0').style(
                'padding: 4px 22px 8px; max-height: 50vh; overflow-y: auto;')
            body['listing'] = listing

            with ui.column().classes('w-full gap-0').style(
                    'padding: 6px 22px 16px; border-top: 1px solid var(--border);'):
                note = ui.label().style('font-size: 0.78rem; margin: 8px 0 6px;')
                body['note'] = note

                async def receive(event: events.UploadEventArguments):
                    try:
                        added = templates.add(event.name, event.content.read())
                    except templates.TemplateProblem as problem:
                        note.text = str(problem)
                        note.style('color: var(--danger);')
                        return
                    except Exception as exc:
                        logger.error(f"Could not add template: {exc}")
                        note.text = f'Could not add that: {exc}'
                        note.style('color: var(--danger);')
                        return

                    short = templates.missing_from(
                        templates.placeholders_in(added.path))
                    note.text = (
                        f'{added.name} added. It has no '
                        f'{", no ".join(short)}, so those stay blank on the '
                        f'certificate.' if short else f'{added.name} added.')
                    note.style(f'color: {"var(--caution)" if short else "var(--positive)"};')
                    _draw_templates(state, body)
                    _refresh_templates(state)

                with ui.element('div').classes('drop-zone w-full'):
                    ui.upload(on_upload=receive, auto_upload=True, multiple=True,
                              label='Drop a Word template here, or browse').props(
                        'accept=".docx" flat bordered hide-upload-btn').classes('w-full')
                hint('A template is a Word document with the fields written in, '
                     'like #certNum# and #SerialNum#. Download one below to start '
                     'from what is already working.')

    _draw_templates(state, body)
    state.templates_dialog = dialog
    dialog.open()


def _draw_templates(state: CosState, body: dict):
    """The list, rebuilt whenever it changes."""
    listing = body['listing']
    listing.clear()
    with listing:
        for template in templates.available():
            _template_row(state, body, template)

        gone = templates.hidden_built_ins()
        if gone:
            ui.label('REMOVED').style(
                'font-size: 0.68rem; letter-spacing: 0.08em; font-weight: 600;'
                'color: var(--text-faint); padding: 14px 0 4px;')
            hint('These come with the application, so they are hidden rather '
                 'than deleted and can be put back.')
            for template in gone:
                _template_row(state, body, template, restorable=True)


def _template_row(state: CosState, body: dict, template, restorable: bool = False):
    with ui.row().classes('w-full items-center no-wrap gap-3').style(
            'padding: 9px 0; border-bottom: 1px solid var(--border);'):
        ui.icon('description').classes('text-base').style(
            'color: var(--text-faint);')
        with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
            ui.label(template.name).style(
                'font-size: 0.83rem; overflow: hidden; text-overflow: ellipsis;'
                'white-space: nowrap;'
                + ('color: var(--text-faint);' if restorable else ''))
            ui.label(f'{template.origin} · {_size_of(template.path)}').style(
                'font-size: 0.72rem; color: var(--text-muted);')

        if restorable:
            ui.button('Put back', icon='undo',
                      on_click=lambda name=template.name:
                          _change_template(state, body, templates.restore, name)) \
                .props('flat dense no-caps size=sm').style(f'color: {ACCENT};')
            return

        ui.button(icon='download',
                  on_click=lambda name=template.name: _download_one_template(state, name)) \
            .props('flat dense size=sm').style('color: var(--text-faint);') \
            .tooltip('A copy to edit and upload again')
        ui.button(icon='delete_outline',
                  on_click=lambda name=template.name:
                      _change_template(state, body, templates.remove, name)) \
            .props('flat dense size=sm').style('color: var(--text-faint);') \
            .tooltip('Hide this one; it comes back with the application'
                     if template.built_in else 'Delete this one')


def _change_template(state: CosState, body: dict, action, name: str):
    try:
        action(name)
        body['note'].text = ''
    except templates.TemplateProblem as problem:
        body['note'].text = str(problem)
        body['note'].style('color: var(--danger);')
    except Exception as exc:
        logger.error(f"Could not change templates: {exc}")
        body['note'].text = f'Could not do that: {exc}'
        body['note'].style('color: var(--danger);')
    _draw_templates(state, body)
    _refresh_templates(state)


def _download_one_template(state: CosState, name: str):
    """A copy of a template, to edit and bring back."""
    try:
        folder = settings.COS_OUTPUTS_DIR
        out = files.reserve_unique_path(folder, name)
        templates.copy_out(name, out)
        ui.download.file(out, name)
    except Exception as exc:
        logger.error(f"Could not copy out {name}: {exc}")
        _say(state, f'Could not download that template: {exc}', 'critical')
