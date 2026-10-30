"""
What a run is filed in Merit as, asked before anything is sent.

Who issued it, what number it goes under, and whether it supersedes the one
before: the dialog that asks, what was answered last time, and each kind of
certificate put in the shape the filing run takes.
"""

from typing import Dict, Optional

from nicegui import app, ui

from features.cos import filing
from features.cos.gate import _as_date
from features.cos.state import ACCENT, CosState
from ui.controls import hint, row

#: What Merit records as the document number. Its own number is what a
#: certificate is looked up by and so the default, but a joint the customer
#: files under their own reference is looked for under that instead.
NUMBER_SOURCES = (
    ('certNum', 'Certificate number'),
    ('SerialNum', 'Serial number'),
    ('CustomerRefNum', 'Customer reference'),
)

#: Where the filing details are remembered. Per user, because the name filed
#: against a certificate is the name of whoever filed it.
FILING_KEYS = {'issued_by': 'cos_issued_by',
               'number_source': 'cos_number_source',
               'is_current': 'cos_is_current'}


def _filing_defaults() -> Dict:
    """What was filed with last time, so it is typed once and not every run."""
    try:
        store = app.storage.user
    except Exception:
        store = {}
    return {
        'issued_by': str(store.get(FILING_KEYS['issued_by']) or ''),
        'number_source': str(store.get(FILING_KEYS['number_source']) or 'certNum'),
        'is_current': bool(store.get(FILING_KEYS['is_current'], True)),
    }


def _remember_filing(choices: Dict):
    """Keep them for next time. Filing the same rig twice asks twice otherwise."""
    try:
        store = app.storage.user
    except Exception:
        return
    for name, key in FILING_KEYS.items():
        store[key] = choices[name]


#: Kept as a name here because the dialog's preview and the table both ask
#: it. The rule itself is in features/cos/filing.py, with the run that uses
#: it, so the preview cannot answer differently from the filing.
_document_number = filing.document_number


def _uploaded(certificate) -> filing.ToFile:
    """
    A certificate somebody uploaded, as the filing run needs it.

    The reference is read from Merit's riser record rather than carried on
    the item, because reader.Certificate reads the customer reference off
    the document and then does not keep it. That is the same number: the
    customer reference and the joint number are one field, written into the
    joint list by fill.py as CustomerRefNum and held by Merit as the
    riser's joint number. See the note on filing.ToFile.reference.
    """
    return filing.ToFile(
        name=certificate.name, document=certificate.path,
        serial=certificate.serial,
        certificate_number=certificate.certificate_number,
        reference_from_riser='joint_number',
        issue_date=certificate.issue_date,
        expiry_date=certificate.expiry_date)


def _generated(entry: Dict, document) -> filing.ToFile:
    """One this app has just written, with its row from the joint list."""
    return filing.ToFile(
        name=document.name, document=document,
        serial=str(entry.get('SerialNum') or ''),
        certificate_number=str(entry.get('certNum') or ''),
        reference=str(entry.get('CustomerRefNum') or ''),
        issue_date=_as_date(entry.get('IssueDate')),
        expiry_date=_as_date(entry.get('NextInspectDate')))


def _filing_details(state: CosState, count: int, on_confirm,
                    sample: Optional[Dict] = None):
    """
    Ask what these are being filed as, then file them.

    Filing writes to the customer's system and cannot be taken back. The three
    things Merit records that this app was deciding on its own -- who issued
    it, what number it goes under, and whether it supersedes the one before --
    were on no screen anywhere, and who issued it defaulted to a colleague.
    """
    previous, state.filing_dialog = state.filing_dialog, None
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    chosen = _filing_defaults()
    controls: Dict = {}
    many = '' if count == 1 else 's'

    with ui.dialog() as dialog, ui.card().classes('p-0').style(
            'width: 520px; max-width: 94vw;').props('data-tour=cos-filing'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap').style(
                    'padding: 16px 22px 14px; border-bottom: 1px solid var(--border);'):
                ui.label(f'Filing {count} certificate{many} in Merit').style(
                    'font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close).props(
                    'flat dense size=sm').style('color: var(--text-faint);')

            with ui.column().classes('w-full gap-0').style('padding: 6px 22px 10px;'):
                with row('Issued by'):
                    controls['issued_by'] = ui.input(
                        value=chosen['issued_by'],
                        placeholder='The name Merit records against these').props(
                        'outlined dense hide-bottom-space').classes('w-full')

                with row('Document number'):
                    controls['number_source'] = ui.select(
                        options=dict(NUMBER_SOURCES),
                        value=chosen['number_source']).props(
                        'outlined dense hide-bottom-space').classes('w-full')
                    preview = hint('')

                with row('Current certificate'):
                    controls['is_current'] = ui.switch(
                        'This is the certificate in force',
                        value=chosen['is_current'])
                    hint('Merit shows it against the joint and stands the '
                         'previous one down. Turn it off to file a copy for '
                         'the record.')

            with ui.row().classes('w-full items-center justify-end gap-2').style(
                    'padding: 14px 22px 16px; border-top: 1px solid var(--border);'):
                note = ui.label().style(
                    'font-size: 0.76rem; color: var(--danger); margin-right: auto;')
                ui.button('Cancel', on_click=dialog.close).props(
                    'flat no-caps dense').style('color: var(--text-muted);')

                def confirm():
                    picked = {
                        'issued_by': (controls['issued_by'].value or '').strip(),
                        'number_source': controls['number_source'].value or 'certNum',
                        'is_current': bool(controls['is_current'].value),
                    }
                    # Asked for rather than left blank. It used to be filled in
                    # with somebody else's name without anyone being asked,
                    # which is worse than either, and Merit keeps what it is sent.
                    if not picked['issued_by']:
                        note.text = 'Say who is issuing these'
                        return
                    _remember_filing(picked)
                    dialog.close()
                    on_confirm(picked)

                ui.button(f'File {count} in Merit', icon='cloud_upload',
                          on_click=confirm).props('unelevated no-caps dense').style(
                    f'background: {ACCENT}; padding: 0 18px; height: 32px;')

    def show_preview():
        if not sample:
            preview.text = ''
            return
        number = _document_number(
            {'number_source': controls['number_source'].value},
            certificate_number=str(sample.get('certNum') or ''),
            serial=str(sample.get('SerialNum') or ''),
            reference=str(sample.get('CustomerRefNum') or ''))
        preview.text = (f'The first of these goes in as {number}' if number
                        else 'The first of these has nothing in that column')

    controls['number_source'].on_value_change(lambda _: show_preview())
    show_preview()

    state.filing_dialog = dialog
    dialog.open()
